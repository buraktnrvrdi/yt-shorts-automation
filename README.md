# YouTube Shorts & Long-Form Automation (Turkish)

> 🇹🇷 Türkçe dokümantasyon: [README.tr.md](README.tr.md)

A fully automated pipeline that produces and uploads Turkish YouTube videos on a schedule — vertical **Shorts** and 6–9 minute **long-form** videos. It runs unattended on a Windows PC via Task Scheduler.

## Pipeline

```
 trends ──► script ──► voice ──► visuals ──► render ──► upload
```

```
trends.py      YouTube mostPopular + fast-rising videos (last 48h) + Google Trends (TR)
script_gen.py  Claude (Claude Code CLI or Anthropic API): picks a topic, fact-checks via web search,
               writes title / description / tags / scenes
voice.py       Edge TTS (free) or ElevenLabs (optional), sentence-by-sentence, word-level timings
visuals.py     Pexels / Pixabay stock video  |  neon.py: code-drawn neon stick figure  |  mascot.py: penguin mascot
render.py      ffmpeg: 1080x1920 (Shorts) / 1920x1080 (long), karaoke subtitles, camera drift, background music
longform.py    6–9 min horizontal videos with chapters, thumbnail and timestamps in the description
upload.py      YouTube Data API v3
main.py        runs everything in order
run.bat, run_long.bat, install_tasks.ps1   Windows Task Scheduler setup
```

## Features

- **Two modes:** daily Shorts (`python main.py`) and long-form videos (`python main.py --long`).
- **Sentence-by-sentence Edge TTS** with natural pauses, slight per-sentence pitch/rate variation, and optional voice FX (EQ + compressor + loudness balancing). ElevenLabs is supported with automatic fallback to Edge TTS.
- **Karaoke subtitles:** the word being spoken is highlighted.
- **Three visual styles** (`CHANNEL_STYLE`): `stock` (Pexels/Pixabay footage), `neon` (code-drawn neon stick figure, "What if…?" / true-story topics), `mascot` (animated penguin with props, psychology / everyday-life topics). `neon` and `mascot` need no stock footage.
- **Topic de-duplication** through a local history file.
- **Windows Task Scheduler** installer for daily Shorts and weekly long-form runs.

## Requirements

- Windows (macOS/Linux work for manual runs), Python 3.12, FFmpeg
- [Claude Code](https://claude.ai/code) logged in with a subscription (default), **or** an Anthropic API key (`LLM_BACKEND=api`)
- A Google Cloud project with the YouTube Data API v3 enabled, and an OAuth client (Desktop app)
- Optional: Pixabay/Pexels API key, ElevenLabs API key

## Installation

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
irm https://claude.ai/install.ps1 | iex      # Claude Code

python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Then:

1. Run `claude` once and sign in.
2. In Google Cloud, enable **YouTube Data API v3**, create an API key and an OAuth client ID (**Desktop app**), and save the client file as `client_secret.json` in the project folder.
3. Set the OAuth consent screen to **In production** — in *Testing* mode refresh tokens expire after 7 days.
4. Run `.\.venv\Scripts\python auth_youtube.py`, pick your channel in the browser, and copy the printed values into `.env`.

## Configuration (`.env`)

Copy `.env.example` to `.env` and fill in your own values. **Never commit `.env`** (it is git-ignored). Keys used:

| Variable | Purpose |
|---|---|
| `LLM_BACKEND` | `claude_cli` (default) or `api` (then also `ANTHROPIC_API_KEY`) |
| `YOUTUBE_API_KEY` | reading trends |
| `PEXELS_API_KEY`, `PIXABAY_API_KEY` | stock footage (optional) |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | YouTube upload (from `auth_youtube.py`) |
| `TTS_PROVIDER` | `edge` or `elevenlabs` |
| `ELEVEN_API_KEY`, `ELEVEN_VOICE_ID` | ElevenLabs (optional) |
| `CHANNEL_STYLE`, `NEON_MODE`, `CHANNEL_NICHE` | visual style and topic niche |
| `TTS_VOICE`, `TTS_RATE`, `TTS_PITCH`, `TTS_SENTENCES`, `TTS_VARY`, `VOICE_FX`, `MUSIC_VOLUME` | voice tuning |
| `LONG_TARGET_WORDS`, `LONG_TTS_RATE`, `LONG_TTS_PROVIDER` | long-form mode |
| `PRIVACY`, `SAVE_QUOTA`, `CLAUDE_MODEL` | upload privacy / quota / model |

See `.env.example` for descriptions and defaults.

## Usage

```powershell
.\.venv\Scripts\python main.py --no-upload     # generate only; output in output\<date_time>\video.mp4
.\.venv\Scripts\python main.py                 # generate and upload a Short
.\.venv\Scripts\python main.py --long          # long-form video
.\.venv\Scripts\python main.py --long --no-upload
```

Start with `PRIVACY=private` and review the output before going public.

### Scheduling (Windows Task Scheduler)

```powershell
.\install_tasks.ps1                                   # Shorts at 09:30, 14:30, 20:00
.\install_tasks.ps1 -Times "10:00","19:00"            # custom times
.\install_tasks.ps1 -LongDays "Monday","Wednesday","Saturday" -LongTime "18:00"   # weekly long-form
```

Logs go to `logs\run.log`. The PC must stay logged in; missed runs are made up after wake.

## Notes

- Each upload costs ~1600 API quota units (10,000/day default) → roughly 5 uploads/day.
- Unverified API projects created after July 28, 2020 upload as **private** until they pass YouTube's API compliance audit.
- A fully automated pipeline can publish incorrect information — review output, especially early on.

## Disclaimer

This project is provided as-is for educational purposes. **You are solely responsible for complying with YouTube's policies** — including those on automated, repetitive, mass-produced, or inauthentic content, monetization eligibility, and the YouTube API Services Terms. Stock footage is subject to the license terms of [Pexels](https://www.pexels.com/license/) and [Pixabay](https://pixabay.com/service/license-summary/). Check the terms of every third-party service you use (Anthropic, ElevenLabs, Microsoft Edge TTS, Google). The bundled ambient music files in `assets/music/` are included for convenience; verify their license suits your use before redistributing.

## License

See [LICENSE](LICENSE).
