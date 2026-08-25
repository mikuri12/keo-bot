# 🤖 KeoBot - Asistente de Discord para la comunidad de Keo

Bot de Discord que funciona como asistente para el servidor de Minecraft de **Keo** (@elkeomc). Usa **Gemini** (`gemini-3.6-flash`) para responder preguntas sobre Minecraft, mods, PrismLauncher, y el contenido de Keo, con búsqueda de Google y lectura de páginas nativas. También puede **analizar imágenes** que le envíes mencionándolo o por DM.

## ✨ Características

- 🎮 Responde preguntas sobre Minecraft (mods, launchers, optimización, etc.)
- 🖼️ **Analiza imágenes** que le envíes (mencionándolo o por DM)
- 📺 Base de conocimiento editable con info de los videos de Keo
- 🧠 Memoria de conversación por canal
- 🛡️ Filtro de contenido (solo responde temas de Minecraft/server)
- ⚡ Respuestas con Gemini (`gemini-3.6-flash`), un solo proveedor
- 🚀 Listo para deploy en cualquier host con Python

## 🛠️ Setup Local

### 1. Requisitos previos
- Python 3.11+
- Una cuenta de Discord con acceso al [Developer Portal](https://discord.com/developers/applications)
- Una API key de Gemini desde [aistudio.google.com/apikey](https://aistudio.google.com/apikey)

### 2. Crear el Bot en Discord
1. Ve a https://discord.com/developers/applications
2. Click "New Application" → nombra tu bot "KeoBot"
3. Ve a la pestaña "Bot"
4. Click "Reset Token" y copia el token (lo necesitarás)
5. Activa estos **Privileged Gateway Intents**:
   - ✅ MESSAGE CONTENT INTENT
   - ✅ SERVER MEMBERS INTENT
6. Ve a "OAuth2" → "URL Generator"
7. Selecciona scopes: `bot`, `applications.commands`
8. Selecciona permisos: `Send Messages`, `Read Message History`, `Embed Links`, `Use Slash Commands`
9. Copia la URL generada y ábrela para invitar el bot a tu server

### 3. Instalar dependencias
```bash
cd keo-discord-bot
python -m venv venv
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

### 4. Configurar variables de entorno
```bash
cp .env.example .env
# Edita .env con tus tokens y API keys
```

Variables requeridas:
- `DISCORD_TOKEN` — token del bot de Discord (único secreto de Discord)
- `NVIDIA_API_KEY` — API key de NVIDIA NIM (obligatoria)
- `NVIDIA_BASE_URL` — URL base del gateway (por defecto: `https://integrate.api.nvidia.com/v1`)
- `NVIDIA_MODEL` — modelo a usar (por defecto: `moonshotai/kimi-k2.5`)

Variables opcionales:
- `GEMINI_API_KEY` — para la tool `search_keo_video` (Google Search grounding)
- `FIRECRAWL_API_KEY` — para búsquedas web en tiempo real
- `ALLOWED_CHANNELS` — IDs de canales donde responder (vacío = todos)
- `ADMIN_ROLE` — nombre del rol de admin
- `ALLOWED_BOT_IDS` — IDs públicos de bots permitidos (obtenidos con Developer Mode > Copy User ID)

### 5. Personalizar el bot
Edita `system_prompt.py` para agregar:
- Información de los videos de Keo en `KEO_KNOWLEDGE`
- Tips y trucos en `EXTRA_KNOWLEDGE`
- Personalizar la personalidad del bot

### 6. Ejecutar
```bash
python bot.py
```

## 🚀 Deploy

### Host con Python (VPS, servidor propio, etc.)
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
# Configurar variables de entorno en el sistema o .env
python bot.py
```

### Wispbyte (host actual)

Wispbyte no usa archivos de config tipo `Procfile`: todo se configura desde el
panel del cliente. No hace falta `railway.toml` ni nada equivalente.

**1. Traer el código** — sidebar del server → **General → GitHub**:
- *Repository*: URL del repo y branch
- *Authentication*: usuario + token (solo si el repo es privado)
- *Options*: activa **Auto-update on startup** para que haga pull al arrancar
- Pulsa **Clone** la primera vez, **Pull** para actualizar

**2. Runtime y arranque** — sidebar → **Startup**:
- *Docker Image*: elige la imagen de **Python**
- *Startup Command*: `python bot.py`
- *Additional Python Packages*: las deps de `requirements.txt`

**3. Secretos** — misma página, sección **Server Configuration**. Ponlos aquí
como variables de entorno, **no** subas el `.env` al file manager:
- `DISCORD_TOKEN` = token del bot
- `NVIDIA_API_KEY` = API key de NVIDIA NIM
- `GEMINI_API_KEY` = API key de Google AI Studio (tool `search_keo_video`)
- `FIRECRAWL_API_KEY` = API key de Firecrawl (búsqueda web)
- `NVIDIA_BASE_URL` = `https://integrate.api.nvidia.com/v1` (o gateway custom)
- `NVIDIA_MODEL` = `moonshotai/kimi-k2.5`
- `GEMINI_MODEL` = `gemini-3.7-flash`
- `ALLOWED_CHANNELS` = (opcional) IDs de canales separados por coma
- `ADMIN_ROLE` = (opcional) nombre del rol de admin

**Límites del plan free a tener en cuenta:**
- **Un solo bot de Discord por server.** Si necesitas otro, crea otro server.
- **IP compartida** en los nodos free: puedes chocar con los rate limits de
  Discord. La KB de Wispbyte tiene una guía dedicada a esto; el mitigado es
  IPv4 dedicada en premium.
- **SFTP solo en premium.** En free se usa el file manager del panel.

El bot no necesita binarios externos (ni `yt-dlp` ni `ffmpeg`) ni abre
subprocesos, así que la imagen de Python pelada es suficiente.

## 📝 Uso

| Acción | Ejemplo |
|--------|---------|
| Mencionar | `@KeoBot cómo pongo mods en PrismLauncher?` |
| **Analizar imagen** | `@KeoBot` + adjuntar imagen (o enviar imagen por DM) |
| Comando | `!keo help` |
| DM | Enviar mensaje directo al bot (con o sin imágenes) |
| Limpiar historial | `!keo clear` |
| Ver estado (admin) | `!keo status` |
| Ver modelo activo | `!keo model` |

### Análisis de imágenes

KeoBot puede analizar imágenes que le envíes de dos formas:
1. **Mencionándolo** en un canal y adjuntando la imagen
2. **Enviando la imagen por DM** (mensaje directo)

Soporta PNG, JPG, JPEG, WebP y GIF (máximo 4 imágenes por mensaje). Solo tienes que mencionarlo o escribirle por DM con la imagen adjunta, y Kimi K2.5 la analizará y responderá.

## 📺 Info de videos de Keo

Hay dos capas y conviene no confundirlas:

**1. Búsqueda en vivo (automática).** La tool `search_keo_video` consulta Google
Search vía grounding de Gemini y devuelve el enlace del video más relevante con
sus fuentes. El modelo la llama solo cuando alguien pregunta algo de Keo
("¿cuál es la última versión de Keo RPG?"). No hay que mantener nada.

> Ojo: el grounding lee lo que Google tiene **indexado** (título, descripción,
> artículos de terceros). **No ve ni escucha el video.** Tampoco garantiza que
> la fuente sea de Keo, por eso la tool pide explícitamente avisar cuando la
> fuente no es suya — revisa el enlace antes de darlo por bueno.

**2. Base de conocimiento manual (curada).** Para datos que quieras fijos y
fiables, edita `KEO_KNOWLEDGE` en `system_prompt.py`:

```python
KEO_KNOWLEDGE = """
- El server de Keo es survival vanilla 1.21.x
- La IP del server es: play.keomc.com
- En su video del 10 de junio, Keo hizo una granja de hierro automática
- Keo recomienda usar Sodium + Fabric para mejor rendimiento
- Las reglas del server: no grief, no modify, ser respetuoso
"""
```


## 📄 Licencia

Proyecto personal para la comunidad de Keo.
