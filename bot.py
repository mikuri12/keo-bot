"""
KeoBot - Discord assistant for Keo's Minecraft community.
Uses Gemini for AI responses, with native Google Search grounding
and url_context for reading pages. Single provider, no external tools.
"""

import asyncio
import os
import logging
from collections import defaultdict
import time

import discord
import requests
from discord.ext import commands, tasks
from dotenv import load_dotenv
from google import genai
from google.genai import types

from system_prompt import get_system_prompt

# ── Logging ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
log = logging.getLogger("keobot")

# ── Environment ──────────────────────────────────────────────
load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

# Único proveedor de IA: Gemini. Hace la conversación, la búsqueda
# (google_search) y la lectura de páginas (url_context).
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
if not GEMINI_API_KEY or GEMINI_API_KEY.startswith("your_"):
    raise RuntimeError("GEMINI_API_KEY is not set. Check your .env file.")

ALLOWED_CHANNELS_RAW = os.getenv("ALLOWED_CHANNELS", "")
ADMIN_ROLE = os.getenv("ADMIN_ROLE", "Admin")
ALLOWED_BOT_IDS_RAW = os.getenv("ALLOWED_BOT_IDS", "")

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is not set. Check your .env file.")

# Parse allowed channels (empty = respond everywhere when mentioned)
ALLOWED_CHANNELS: set[int] = set()
if ALLOWED_CHANNELS_RAW.strip():
    for ch_id in ALLOWED_CHANNELS_RAW.split(","):
        ch_id = ch_id.strip()
        if ch_id.isdigit():
            ALLOWED_CHANNELS.add(int(ch_id))

# Parse allowed bot IDs
ALLOWED_BOT_IDS: set[int] = set()
if ALLOWED_BOT_IDS_RAW.strip():
    for bot_id in ALLOWED_BOT_IDS_RAW.split(","):
        bot_id = bot_id.strip()
        if bot_id.isdigit():
            ALLOWED_BOT_IDS.add(int(bot_id))

# ── Estado del modelo ────────────────────────────────────────
last_used_model = "Ninguno"

# google_search tiene cuota aparte de la del modelo y en el tier free de la
# Gemini API suele responder 429. Si pasa, se apaga para no gastar un
# round-trip en cada mensaje; url_context sí funciona en free.
_search_available = True

# ── Usage Statistics ─────────────────────────────────────────
total_prompt_tokens = 0
total_completion_tokens = 0
total_requests = 0
request_history: list[float] = []  # Timestamps of requests in the last 60s
token_history: list[tuple[float, int]] = []  # (timestamp, tokens) in the last 60s


def record_api_usage(prompt_tok: int, comp_tok: int):
    global total_prompt_tokens, total_completion_tokens, total_requests
    now = time.time()
    total_requests += 1
    total_prompt_tokens += prompt_tok
    total_completion_tokens += comp_tok
    request_history.append(now)
    token_history.append((now, prompt_tok + comp_tok))


# ── Conversation Memory ─────────────────────────────────────
# Stores recent messages per channel for context (max N turns)
MAX_HISTORY = 10

# Dict[channel_id, list of dicts]
channel_history: dict[int, list[dict]] = defaultdict(list)


def build_contents(channel_id: int, user_message: str | list) -> list[dict]:
    """Build the conversation contents list including history.

    user_message puede ser un string (texto plano) o una lista de partes
    content al estilo OpenAI (para mensajes con imágenes).
    """
    history = channel_history[channel_id]

    # Add user message to history
    user_content = {
        "role": "user",
        "content": user_message,
    }
    history.append(user_content)

    # Trim history if too long
    if len(history) > MAX_HISTORY * 2:  # *2 because user+model pairs
        channel_history[channel_id] = history[-(MAX_HISTORY * 2) :]
        history = channel_history[channel_id]

    return list(history)


def save_assistant_response(channel_id: int, response_text: str):
    """Save assistant response to history."""
    model_content = {
        "role": "assistant",
        "content": response_text,
    }
    channel_history[channel_id].append(model_content)


# ── Gemini ───────────────────────────────────────────────────
# Un solo proveedor. Gemini hace la búsqueda (google_search) y la lectura de
# páginas (url_context) de forma nativa, así que ya no hay herramientas propias
# ni dispatcher de tool calls: eso vivía aquí cuando el cerebro era NVIDIA NIM.
_gemini_client = None


def _get_gemini() -> genai.Client:
    """Cliente de Gemini reutilizado entre peticiones (lazy)."""
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    return _gemini_client


def _fetch_image_part(url: str) -> types.Part:
    """Descarga una imagen de Discord y la vuelve un Part inline.

    Gemini no acepta URLs remotas de imagen dentro de contents (a diferencia
    del formato de OpenAI que usaba NVIDIA), así que hay que mandar los bytes.
    """
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    mime = resp.headers.get("Content-Type", "image/png").split(";")[0].strip()
    return types.Part.from_bytes(data=resp.content, mime_type=mime)


def _to_gemini_contents(history: list[dict]) -> list[types.Content]:
    """Convierte el historial (formato estilo OpenAI) a contents de Gemini.

    El historial se sigue guardando en el formato viejo para no tocar
    build_contents/save_assistant_response; la traducción se hace aquí.
    """
    out: list[types.Content] = []
    for entry in history:
        role = "model" if entry.get("role") == "assistant" else "user"
        raw = entry.get("content")
        parts: list[types.Part] = []

        if isinstance(raw, str):
            if raw.strip():
                parts.append(types.Part.from_text(text=raw))
        elif isinstance(raw, list):
            for piece in raw:
                if not isinstance(piece, dict):
                    continue
                if piece.get("type") == "text" and piece.get("text", "").strip():
                    parts.append(types.Part.from_text(text=piece["text"]))
                elif piece.get("type") == "image_url":
                    img_url = (piece.get("image_url") or {}).get("url", "")
                    if not img_url:
                        continue
                    try:
                        parts.append(_fetch_image_part(img_url))
                    except Exception as e:
                        log.warning("No se pudo descargar la imagen: %s", e)

        if parts:
            out.append(types.Content(role=role, parts=parts))
    return out


def _grounding_sources(response, limit: int = 3) -> list[str]:
    """Extrae las URLs citadas por el grounding de una respuesta de Gemini.

    El esquema no se hardcodea a propósito: se recorre la estructura buscando
    claves url/uri para no romperse si Google la cambia.
    """
    urls: list[str] = []

    def walk(node):
        if len(urls) >= limit:
            return
        if isinstance(node, dict):
            for key, val in node.items():
                if (
                    key in ("url", "uri")
                    and isinstance(val, str)
                    and val.startswith("http")
                ):
                    if val not in urls:
                        urls.append(val)
                else:
                    walk(val)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    try:
        for cand in getattr(response, "candidates", None) or []:
            meta = getattr(cand, "grounding_metadata", None)
            if meta is None:
                continue
            walk(meta.model_dump() if hasattr(meta, "model_dump") else meta)
    except Exception as e:
        log.warning("No se pudieron extraer fuentes del grounding: %s", e)
    return urls[:limit]


async def ask_llm(channel_id: int, user_message: str | list) -> str:
    """Manda el mensaje a Gemini. Un solo proveedor, sin cadena de fallback.

    Gemini resuelve la búsqueda (google_search) y la lectura de páginas
    (url_context) de forma nativa, así que no hay bucle de tool calls: la
    respuesta que vuelve ya viene fundamentada y con sus fuentes.
    """
    global last_used_model

    if not GEMINI_API_KEY:
        return "No tengo GEMINI_API_KEY configurada, no puedo responder ⚠️"

    history = build_contents(channel_id, user_message)

    def _discard_expiring_images():
        # Los enlaces del CDN de Discord caducan: en el historial guardamos solo
        # el texto para que los turnos siguientes no fallen al descargarlos.
        last = history[-1]
        content = last.get("content")
        if isinstance(content, list):
            last["content"] = "\n".join(
                p.get("text", "") for p in content if p.get("type") == "text"
            )

    global _search_available

    def _make_config(use_search: bool) -> types.GenerateContentConfig:
        tools = [types.Tool(url_context=types.UrlContext())]
        if use_search:
            tools.insert(0, types.Tool(google_search=types.GoogleSearch()))
        return types.GenerateContentConfig(
            system_instruction=get_system_prompt(),
            tools=tools,
            temperature=0.7,
            max_output_tokens=4096,
        )

    def _generate(contents, use_search: bool):
        return _get_gemini().models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=_make_config(use_search),
        )

    try:
        contents = await asyncio.to_thread(_to_gemini_contents, history)
        log.info(
            "Enviando petición a Gemini (modelo: %s, búsqueda: %s)...",
            GEMINI_MODEL,
            _search_available,
        )
        try:
            response = await asyncio.to_thread(_generate, contents, _search_available)
        except Exception as e:
            # google_search tiene cuota propia; en el tier free da 429 aunque
            # el modelo responda bien sin él. Degradamos en vez de quedarnos
            # mudos, y lo apagamos para no repetir el round-trip fallido.
            if _search_available and "RESOURCE_EXHAUSTED" in str(e):
                log.warning(
                    "google_search sin cuota (429). Sigo solo con url_context; "
                    "activa facturación en AI Studio para tener búsqueda."
                )
                _search_available = False
                response = await asyncio.to_thread(_generate, contents, False)
            else:
                raise
    except Exception as e:
        log.error("Gemini falló: %s", e)
        _discard_expiring_images()
        return "Uf, la IA no está disponible ahorita. Intenta en un ratito ⚠️"

    usage = getattr(response, "usage_metadata", None)
    if usage:
        record_api_usage(
            getattr(usage, "prompt_token_count", 0) or 0,
            getattr(usage, "candidates_token_count", 0) or 0,
        )

    reply = (getattr(response, "text", "") or "").strip()
    if not reply:
        _discard_expiring_images()
        return "No supe qué responder a eso 😅"

    urls = _grounding_sources(response)
    if urls:
        reply += "\n\nFuentes:\n" + "\n".join(f"- {u}" for u in urls)

    log.info("Respuesta recibida de Gemini (%s)", GEMINI_MODEL)
    last_used_model = GEMINI_MODEL
    save_assistant_response(channel_id, reply)
    _discard_expiring_images()
    return reply


# ── Discord Bot ──────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    command_prefix="!keo ",
    intents=intents,
    help_command=None,
)


@bot.event
async def on_ready():
    log.info("Bot connected as %s (ID: %s)", bot.user, bot.user.id)
    log.info("Serving %d guild(s)", len(bot.guilds))
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.playing,
            name="Minecraft ⛏️ | @me para preguntar",
        )
    )
    # Arrancar el reset periódico (solo una vez)
    if not periodic_reset.is_running():
        periodic_reset.start()


@tasks.loop(hours=2)
async def periodic_reset():
    """Cada 2h: limpia el historial de conversación.

    El historial en memoria acumula contexto viejo mezclado entre temas y
    usuarios, lo que degrada la coherencia con el tiempo. Reiniciarlo mantiene
    las respuestas frescas. La info de videos ya no se precalcula: se busca en
    vivo con search_keo_video (grounding de Google Search).
    """
    channel_history.clear()
    log.info("Historial de conversación reseteado (ciclo de 2h)")


@periodic_reset.before_loop
async def _before_periodic_reset():
    await bot.wait_until_ready()


def _is_image_attachment(attachment: discord.Attachment) -> bool:
    """Detecta si un attachment es una imagen por content_type o extensión."""
    if attachment.content_type and attachment.content_type.startswith("image/"):
        return True
    ext = (
        attachment.filename.lower().rsplit(".", 1)[-1]
        if "." in attachment.filename
        else ""
    )
    return ext in ("png", "jpg", "jpeg", "webp", "gif")


@bot.event
async def on_message(message: discord.Message):
    # Ignore self
    if message.author == bot.user:
        return

    # Log command-like messages from bots or users to help debug integrations
    if message.content.startswith("!keo "):
        log.info(
            "Command detected: author=%s (bot=%s, ID=%s) content=%r",
            message.author,
            message.author.bot,
            message.author.id,
            message.content,
        )

    # Ignore other bots unless their ID is specifically allowed
    if message.author.bot and message.author.id not in ALLOWED_BOT_IDS:
        return

    # Process commands first (e.g., !keo ping, !keo help)
    if message.content.startswith("!keo "):
        await bot.process_commands(message)
        return

    # Check if the bot should respond to AI queries
    should_respond = False

    # Respond when mentioned
    if bot.user in message.mentions:
        should_respond = True

    # Respond to DMs
    if isinstance(message.channel, discord.DMChannel):
        should_respond = True

    if not should_respond:
        return

    # Check allowed channels (skip check for DMs)
    if ALLOWED_CHANNELS and not isinstance(message.channel, discord.DMChannel):
        if message.channel.id not in ALLOWED_CHANNELS:
            return

    # Clean the message (remove bot mention)
    clean_content = message.content
    if bot.user:
        clean_content = clean_content.replace(f"<@{bot.user.id}>", "").strip()
    clean_content = clean_content.removeprefix("!keo ").strip()

    # Detectar imágenes en los attachments (máximo 4)
    image_attachments = [a for a in message.attachments if _is_image_attachment(a)][:4]

    if not clean_content and not image_attachments:
        await message.reply(
            "¡Hola! Soy **KeoBot** 🤖⛏️\n"
            "Pregúntame lo que quieras sobre Minecraft o el server de Keo.\n"
            "Ejemplo: `@KeoBot cómo instalo mods en PrismLauncher?`"
        )
        return

    # Construir el contenido del usuario
    if image_attachments:
        # Mensaje multimodal: texto + imágenes como lista de partes OpenAI
        contents = []
        text_part = (
            f"[Mensaje de {message.author.display_name}]: {clean_content}"
            if clean_content
            else f"[Mensaje de {message.author.display_name}]: Analiza las imágenes adjuntas."
        )
        contents.append({"type": "text", "text": text_part})
        for att in image_attachments:
            contents.append({"type": "image_url", "image_url": {"url": att.url}})
        user_context = contents
    else:
        user_context = f"[Mensaje de {message.author.display_name}]: {clean_content}"

    # Show typing indicator while processing
    async with message.channel.typing():
        response = await ask_llm(message.channel.id, user_context)

    # Split long responses (Discord limit is 2000 chars)
    if len(response) <= 2000:
        await message.reply(response, mention_author=True)
    else:
        # Split into chunks at line breaks
        chunks = split_response(response)
        for i, chunk in enumerate(chunks):
            if i == 0:
                await message.reply(chunk, mention_author=True)
            else:
                await message.channel.send(chunk)


@bot.event
async def on_command_error(ctx: commands.Context, error: Exception):
    """Handle command errors and notify users."""
    if isinstance(error, commands.MissingRole):
        await ctx.send(
            f"❌ No tienes permiso para usar este comando. Se requiere el rol: **{error.missing_role}**"
        )
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"⚠️ Falta un argumento obligatorio: {error.param.name}")
    else:
        log.error("Command error: %s", error)
        await ctx.send(f"❌ Ocurrió un error al ejecutar el comando: {error}")


def split_response(text: str, max_len: int = 1900) -> list[str]:
    """Split a long response into Discord-friendly chunks."""
    if len(text) <= max_len:
        return [text]

    chunks = []
    current = ""

    for line in text.split("\n"):
        if len(current) + len(line) + 1 > max_len:
            if current:
                chunks.append(current.strip())
            current = line + "\n"
        else:
            current += line + "\n"

    if current.strip():
        chunks.append(current.strip())

    return chunks


# ── Slash Commands / Prefix Commands ────────────────────────


@bot.command(name="help")
async def help_command(ctx: commands.Context):
    """Show help information."""
    embed = discord.Embed(
        title="🤖 KeoBot - Ayuda",
        description="Soy el asistente de la comunidad de Keo. ¡Pregúntame lo que quieras sobre Minecraft!",
        color=0x55FF55,
    )
    embed.add_field(
        name="💬 Cómo usarme",
        value=(
            "• **Mencióname**: @KeoBot tu pregunta\n"
            "• **Comando**: `!keo help`\n"
            "• **DM**: Envíame un mensaje directo"
        ),
        inline=False,
    )
    embed.add_field(
        name="📋 Cosas que puedo hacer",
        value=(
            "• Responder dudas sobre Minecraft\n"
            "• Ayudarte con mods y launchers\n"
            "• Buscar soluciones en internet y Reddit\n"
            "• Leer páginas web y enlaces de videos\n"
            "• Analizar imágenes que me envíes\n"
            "• Buscar videos de Keo y darte el enlace\n"
            "• Resolver problemas técnicos"
        ),
        inline=False,
    )
    embed.add_field(
        name="⚙️ Comandos",
        value=(
            "`!keo help` - Este mensaje\n"
            "`!keo clear` - Limpiar historial de conversación\n"
            "`!keo ping` - Verificar que estoy vivo\n"
            "`!keo model` - Ver el modelo de IA activo"
        ),
        inline=False,
    )
    embed.set_footer(text="Hecho con ❤️ para la comunidad de Keo")
    await ctx.send(embed=embed)


@bot.command(name="ping")
async def ping_command(ctx: commands.Context):
    """Check bot latency."""
    latency = round(bot.latency * 1000)
    await ctx.send(f"🏓 Pong! Latencia: **{latency}ms**")


@bot.command(name="model")
async def model_command(ctx: commands.Context):
    """Show the currently active AI model."""
    await ctx.send(
        f"🤖 El modelo de IA configurado es: **{GEMINI_MODEL}**\n"
        f"(Último modelo usado con éxito: **{last_used_model}**)"
    )


@bot.command(name="clear")
async def clear_command(ctx: commands.Context):
    """Clear conversation history for this channel."""
    channel_history[ctx.channel.id] = []
    await ctx.send("🧹 Historial de conversación limpiado para este canal.")


@bot.command(name="status")
async def status_command(ctx: commands.Context):
    """Show bot status including API usage statistics."""
    total_history = sum(len(h) for h in channel_history.values())

    # Calculate current RPM / TPM
    global request_history, token_history
    now = time.time()
    request_history = [t for t in request_history if now - t < 60]
    token_history = [(t, tok) for t, tok in token_history if now - t < 60]

    rpm = len(request_history)
    tpm = sum(tok for _, tok in token_history)
    total_tokens = total_prompt_tokens + total_completion_tokens

    embed = discord.Embed(
        title="📊 Estado de KeoBot",
        color=0x5555FF,
    )
    embed.add_field(name="Servidores", value=str(len(bot.guilds)), inline=True)
    embed.add_field(
        name="Latencia", value=f"{round(bot.latency * 1000)}ms", inline=True
    )
    embed.add_field(
        name="Canales activos", value=str(len(channel_history)), inline=True
    )
    embed.add_field(name="Modelo IA (Último)", value=last_used_model, inline=True)
    embed.add_field(name="Peticiones Totales", value=str(total_requests), inline=True)

    embed.add_field(name="RPM actual (1m)", value=f"{rpm} req/min", inline=True)
    embed.add_field(name="TPM actual (1m)", value=f"{tpm} tok/min", inline=True)
    embed.add_field(name="Tokens Totales", value=f"{total_tokens:,}", inline=True)

    embed.add_field(
        name="Distribución de Tokens",
        value=f"• Prompt: `{total_prompt_tokens:,}`\n• Completado: `{total_completion_tokens:,}`",
        inline=False,
    )
    await ctx.send(embed=embed)


# ── Entry Point ──────────────────────────────────────────────
if __name__ == "__main__":
    log.info("Starting KeoBot...")
    bot.run(DISCORD_TOKEN, log_handler=None)
