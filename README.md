# 🎵 Discord Music Bot

A Discord bot that plays music from YouTube directly in voice channels using slash commands.

## Features

- `/play <url or search>` — Play a YouTube link or search for a song
- `/skip` — Skip the current song
- `/queue` — Show the current queue
- `/nowplaying` — Show what's currently playing
- `/pause` — Pause playback
- `/resume` — Resume playback
- `/loop` — Toggle loop for the current song
- `/stop` — Stop playback and clear the queue
- `/leave` — Disconnect the bot from voice
- `/clear` — Clear the queue without stopping

## Requirements

- Python 3.12+
- [FFmpeg](https://ffmpeg.org/download.html) (place `ffmpeg.exe` in the bot folder or add to PATH)

## Setup

1. **Clone the repo**
   ```bash
   git clone https://github.com/Goncalo2002/Discord-Bot-Music.git
   cd Discord-Bot-Music
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Create a `.env` file** with your bot token:
   ```
   DISCORD_TOKEN=your_token_here
   ```

4. **Run the bot**
   ```bash
   python bot.py
   ```

## Discord Developer Portal Setup

1. Create an application at [Discord Developer Portal](https://discord.com/developers/applications)
2. Go to **Bot** → enable **Message Content Intent**
3. Go to **OAuth2 → URL Generator** → select scopes `bot` + `applications.commands`
4. Under Bot Permissions, select: `Send Messages`, `Read Messages`, `Connect`, `Speak`
5. Use the generated URL to invite the bot to your server
