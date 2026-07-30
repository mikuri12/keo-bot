# 🤖 KeoBot - Asistente de Discord para la comunidad de Keo

Bot de Discord que funciona como asistente para el servidor de Minecraft de **Keo** (@elkeomc). Usa **NVIDIA NIM** con el modelo **Kimi K2.5** (moonshotai/kimi-k2.5) para responder preguntas sobre Minecraft, mods, PrismLauncher, y el contenido de Keo. También puede **analizar imágenes** que le envíes mencionándolo o por DM.

## ✨ Características

- 🎮 Responde preguntas sobre Minecraft (mods, launchers, optimización, etc.)
- 🖼️ **Analiza imágenes** que le envíes (mencionándolo o por DM)
- 📺 Base de conocimiento editable con info de los videos de Keo
- 🧠 Memoria de conversación por canal
- 🛡️ Filtro de contenido (solo responde temas de Minecraft/server)
- ⚡ Respuestas rápidas con Kimi K2.5 vía NVIDIA NIM
- 🚀 Listo para deploy en cualquier host con Python

## 🛠️ Setup Local

### 1. Requisitos previos
- Python 3.11+
- Una cuenta de Discord con acceso al [Developer Portal](https://discord.com/developers/applications)
- Una API key de NVIDIA NIM desde [build.nvidia.com](https://build.nvidia.com)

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
- `GEMINI_API_KEY` — solo para el analizador de videos (video_analyzer.py)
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

### Wispbyte o cualquier host para workers de Python
1. Sube el repo a GitHub
2. Importa o sube los archivos del repositorio
3. Agrega las variables de entorno en el dashboard del proyecto:
   - `DISCORD_TOKEN` = tu token del bot
   - `NVIDIA_API_KEY` = tu API key de NVIDIA NIM
   - `NVIDIA_BASE_URL` = `https://integrate.api.nvidia.com/v1` (o tu gateway custom)
   - `NVIDIA_MODEL` = `moonshotai/kimi-k2.5`
   - `ALLOWED_CHANNELS` = (opcional) IDs de canales separados por coma
   - `ADMIN_ROLE` = (opcional) nombre del rol de admin
4. Configura el comando de inicio como `python bot.py`

El host debe permitir procesos permanentes. Los servicios web que se suspenden por
inactividad no son adecuados para la conexión persistente de Discord.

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

## 📺 Agregar info de videos de Keo

Edita la variable `KEO_KNOWLEDGE` en `system_prompt.py`:

```python
KEO_KNOWLEDGE = """
- El server de Keo es survival vanilla 1.21.x
- La IP del server es: play.keomc.com
- En su video del 10 de junio, Keo hizo una granja de hierro automática
- Keo recomienda usar Sodium + Fabric para mejor rendimiento
- Las reglas del server: no grief, no hack, ser respetuoso
"""
```

## 📄 Licencia

Proyecto personal para la comunidad de Keo.
