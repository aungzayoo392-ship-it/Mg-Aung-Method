# Mg Aung Video Enhancer Bot v1.0

A starter Telegram bot that accepts a video, asks the user to choose 1080p/60fps
or 720p/60fps, processes it with FFmpeg, and sends it back as a document.

## Current limits
- Standard Telegram Bot API download limit: 20 MB.
- Standard Telegram Bot API upload limit: 50 MB.
- This is a starter version, not a guarantee that TikTok will preserve the
  exact uploaded quality. TikTok may re-encode uploaded videos.
- 60fps output from a lower-frame-rate source duplicates frames; it cannot
  recreate original missing motion detail.
- CRF 18 aims for high visual quality but output size can grow.

## Run locally
1. Install Python 3.11+ and FFmpeg.
2. Install dependencies: `pip install -r requirements.txt`
3. Set `BOT_TOKEN` as an environment variable (never paste it into source code).
4. Run: `python main.py`

## Deploy on Render
1. Push these files to a private GitHub repository.
2. In Render, create a **Background Worker** and connect the repository.
3. Choose Docker as the runtime if prompted.
4. Add environment variable `BOT_TOKEN` with your BotFather token.
5. Deploy and check the worker logs.

Video processing consumes CPU and memory. A paid worker may be needed for
continuous operation and useful performance. Review current pricing before
enabling paid services; ask a parent/guardian to review billing if needed.

## Security
- Keep the Telegram bot token private.
- If it is exposed, revoke/regenerate it with BotFather.
- Do not commit `.env` files or tokens to GitHub.
