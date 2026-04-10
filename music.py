import discord
from discord.ext import commands
from discord import app_commands
import yt_dlp
import asyncio
import shutil
import os
from collections import deque

YTDLP_OPTIONS = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
    "noprogress": True,
    "no_color": True,
}

FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}


class Song:
    def __init__(self, url: str, title: str, webpage_url: str, requester: discord.Member):
        self.url = url
        self.title = title
        self.webpage_url = webpage_url
        self.requester = requester

    def create_embed(self) -> discord.Embed:
        embed = discord.Embed(
            title="🎵 Now Playing",
            description=f"[{self.title}]({self.webpage_url})",
            color=discord.Color.blurple(),
        )
        embed.set_footer(
            text=f"Requested by {self.requester.display_name}",
            icon_url=self.requester.display_avatar.url,
        )
        return embed


class GuildMusicState:
    def __init__(self):
        self.queue: deque[Song] = deque()
        self.current: Song | None = None
        self.voice_client: discord.VoiceClient | None = None
        self.loop: bool = False

    def is_playing(self) -> bool:
        return self.voice_client is not None and self.voice_client.is_playing()

    def skip(self):
        if self.is_playing():
            self.voice_client.stop()


class Music(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.states: dict[int, GuildMusicState] = {}

    def clear_cache(self):
        """Clear yt-dlp cache folder."""
        cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "yt-dlp")
        if os.path.exists(cache_dir):
            shutil.rmtree(cache_dir, ignore_errors=True)
            print("🗑️ yt-dlp cache cleared.")

    async def cog_unload(self):
        """Clean up when the bot shuts down."""
        self.clear_cache()
        for state in self.states.values():
            if state.voice_client:
                await state.voice_client.disconnect()

    def get_state(self, guild_id: int) -> GuildMusicState:
        if guild_id not in self.states:
            self.states[guild_id] = GuildMusicState()
        return self.states[guild_id]

    async def fetch_song(self, query: str, requester: discord.Member) -> Song | None:
        loop = asyncio.get_event_loop()

        def extract():
            with yt_dlp.YoutubeDL(YTDLP_OPTIONS) as ydl:
                if not query.startswith("http"):
                    data = ydl.extract_info(f"ytsearch:{query}", download=False)
                else:
                    data = ydl.extract_info(query, download=False)

                if data and "entries" in data:
                    data = data["entries"][0]
                return data

        try:
            data = await loop.run_in_executor(None, extract)
        except Exception as e:
            print(f"[yt-dlp error] {e}")
            return None

        if data is None:
            return None

        return Song(
            url=data["url"],
            title=data.get("title", "Unknown Title"),
            webpage_url=data.get("webpage_url", query),
            requester=requester,
        )

    async def play_next(self, interaction_or_channel, guild_id: int):
        state = self.get_state(guild_id)

        # Determine where to send messages
        if isinstance(interaction_or_channel, discord.TextChannel):
            send = interaction_or_channel.send
        else:
            send = interaction_or_channel.channel.send

        if state.loop and state.current:
            next_song = state.current
        elif state.queue:
            next_song = state.queue.popleft()
        else:
            state.current = None
            await send("✅ Queue finished. Leaving voice channel.")
            if state.voice_client:
                await state.voice_client.disconnect()
            state.voice_client = None
            return

        state.current = next_song
        source = discord.FFmpegPCMAudio(next_song.url, **FFMPEG_OPTIONS)

        def after_playing(error):
            if error:
                print(f"[playback error] {error}")
            asyncio.run_coroutine_threadsafe(
                self.play_next(interaction_or_channel, guild_id), self.bot.loop
            )

        state.voice_client.play(source, after=after_playing)
        await send(embed=next_song.create_embed())

    # ─────────────────────────────────────────────
    # Slash Commands
    # ─────────────────────────────────────────────

    @app_commands.command(name="play", description="Play a YouTube link or search for a song")
    @app_commands.describe(query="YouTube URL or search term")
    async def play(self, interaction: discord.Interaction, query: str):
        if not interaction.user.voice:
            return await interaction.response.send_message("❌ You must be in a voice channel first!", ephemeral=True)

        state = self.get_state(interaction.guild.id)

        if state.voice_client is None or not state.voice_client.is_connected():
            state.voice_client = await interaction.user.voice.channel.connect()
        elif interaction.user.voice.channel != state.voice_client.channel:
            await state.voice_client.move_to(interaction.user.voice.channel)

        await interaction.response.send_message(f"🔍 Searching for `{query}`...")
        song = await self.fetch_song(query, interaction.user)

        if song is None:
            return await interaction.edit_original_response(content="❌ Could not find or play that song.")

        await interaction.delete_original_response()

        if state.is_playing() or state.current:
            state.queue.append(song)
            embed = discord.Embed(
                title="➕ Added to Queue",
                description=f"[{song.title}]({song.webpage_url})",
                color=discord.Color.green(),
            )
            embed.set_footer(text=f"Position: {len(state.queue)} | Requested by {interaction.user.display_name}")
            await interaction.channel.send(embed=embed)
        else:
            state.queue.appendleft(song)
            await self.play_next(interaction, interaction.guild.id)

    @app_commands.command(name="skip", description="Skip the current song")
    async def skip(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        if not state.is_playing():
            return await interaction.response.send_message("❌ Nothing is playing right now.", ephemeral=True)
        state.skip()
        await interaction.response.send_message("⏭️ Skipped!")

    @app_commands.command(name="queue", description="Show the current queue")
    async def queue(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        if not state.current and not state.queue:
            return await interaction.response.send_message("📭 The queue is empty.", ephemeral=True)

        embed = discord.Embed(title="🎶 Music Queue", color=discord.Color.blurple())

        if state.current:
            embed.add_field(
                name="Now Playing",
                value=f"[{state.current.title}]({state.current.webpage_url})",
                inline=False,
            )

        if state.queue:
            lines = [f"`{i+1}.` [{s.title}]({s.webpage_url})" for i, s in enumerate(state.queue)]
            embed.add_field(name="Up Next", value="\n".join(lines[:10]) or "Empty", inline=False)
            if len(state.queue) > 10:
                embed.set_footer(text=f"... and {len(state.queue) - 10} more songs")

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="pause", description="Pause playback")
    async def pause(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        if state.voice_client and state.voice_client.is_playing():
            state.voice_client.pause()
            await interaction.response.send_message("⏸️ Paused.")
        else:
            await interaction.response.send_message("❌ Nothing is playing.", ephemeral=True)

    @app_commands.command(name="resume", description="Resume playback")
    async def resume(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        if state.voice_client and state.voice_client.is_paused():
            state.voice_client.resume()
            await interaction.response.send_message("▶️ Resumed.")
        else:
            await interaction.response.send_message("❌ Playback is not paused.", ephemeral=True)

    @app_commands.command(name="stop", description="Stop playback and clear the queue")
    async def stop(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        state.queue.clear()
        state.loop = False
        if state.voice_client:
            state.voice_client.stop()
            await state.voice_client.disconnect()
            state.voice_client = None
        state.current = None
        self.clear_cache()
        await interaction.response.send_message("⏹️ Stopped and cleared the queue.")

    @app_commands.command(name="loop", description="Toggle loop for the current song")
    async def loop(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        state.loop = not state.loop
        status = "🔁 Loop **enabled**." if state.loop else "➡️ Loop **disabled**."
        await interaction.response.send_message(status)

    @app_commands.command(name="leave", description="Disconnect the bot from voice")
    async def leave(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        if state.voice_client:
            state.queue.clear()
            state.loop = False
            state.current = None
            await state.voice_client.disconnect()
            state.voice_client = None
            self.clear_cache()
            await interaction.response.send_message("👋 Disconnected.")
        else:
            await interaction.response.send_message("❌ I'm not in a voice channel.", ephemeral=True)

    @app_commands.command(name="nowplaying", description="Show what is currently playing")
    async def nowplaying(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        if not state.current:
            return await interaction.response.send_message("❌ Nothing is playing right now.", ephemeral=True)
        await interaction.response.send_message(embed=state.current.create_embed())

    @app_commands.command(name="clear", description="Clear the queue without stopping current song")
    async def clear(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild.id)
        state.queue.clear()
        await interaction.response.send_message("🗑️ Queue cleared.")


async def setup(bot: commands.Bot):
    await bot.add_cog(Music(bot))
