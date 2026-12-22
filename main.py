import asyncio
import logging
import os
import shutil
import tempfile
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler,
    ContextTypes, MessageHandler, filters
)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("mg-aung-enhancer")

BOT_TOKEN = os.environ.get("BOT_TOKEN")
MAX_INPUT_BYTES = 20 * 1024 * 1024  # Standard Telegram Bot API getFile limit
MAX_OUTPUT_BYTES = 50 * 1024 * 1024  # Standard Bot API upload limit

CHOICES = InlineKeyboardMarkup([
    [
        InlineKeyboardButton("1080p · 60 FPS", callback_data="enhance:1080"),
        InlineKeyboardButton("720p · 60 FPS", callback_data="enhance:720"),
    ]
])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "မင်္ဂလာပါ။ Mg Aung Video Enhancer Bot v1.0 ပါ။\n\n"
        "Video တစ်ခု ပို့ပေးပါ။ မူရင်း Resolution/FPS ကို စစ်ပြီး "
        "1080p 60FPS သို့မဟုတ် 720p 60FPS ရွေးချယ်ခွင့် ပေးပါမယ်။\n\n"
        "လက်ရှိ စမ်းသပ်ဗားရှင်းမှာ Video အရွယ်အစား 20MB အထိသာ လက်ခံနိုင်ပါတယ်။"
    )

async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    video = msg.video or (msg.document if msg.document and
                          (msg.document.mime_type or "").startswith("video/") else None)
    if not video:
        return

    size = getattr(video, "file_size", None) or 0
    if size > MAX_INPUT_BYTES:
        await msg.reply_text(
            "ဒီစမ်းသပ်ဗားရှင်းမှာ 20MB ထက်ကြီးတဲ့ Video ကို မဒေါင်းလုဒ်လုပ်နိုင်သေးပါဘူး။ "
            "နောက်ဗားရှင်းမှာ Large File Server ထည့်သွင်းရပါမယ်။"
        )
        return

    context.user_data["pending_video"] = {
        "file_id": video.file_id,
        "file_name": getattr(video, "file_name", None) or "input.mp4",
        "file_size": size,
    }
    await msg.reply_text(
        f"Video လက်ခံရရှိပါပြီ။\n"
        f"File size: {size / (1024 * 1024):.1f} MB\n\n"
        "ဘယ် Resolution နဲ့ ပြုပြင်ချင်ပါသလဲ?",
        reply_markup=CHOICES,
    )

async def run_ffprobe(path: Path):
    proc = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate",
        "-of", "default=noprint_wrappers=1", str(path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(err.decode(errors="replace")[:500])
    data = {}
    for line in out.decode().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k] = v
    return data

async def process_video(source: Path, output: Path, target: int):
    # Fit within a landscape or portrait canvas without cropping or stretching.
    # The source aspect ratio is preserved. 60fps output may duplicate frames
    # when the source is below 60fps; it cannot recreate missing motion detail.
    long_side = 1920 if target == 1080 else 1280
    short_side = 1080 if target == 1080 else 720
    vf = (
        f"scale=w='if(gte(iw,ih),{long_side},{short_side})':"
        f"h='if(gte(iw,ih),{short_side},{long_side})':"
        "force_original_aspect_ratio=decrease:force_divisible_by=2,"
        "fps=60"
    )
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-y", "-i", str(source),
        "-map", "0:v:0", "-map", "0:a?",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-fps_mode", "cfr",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(err.decode(errors="replace")[-1500:])

async def choose_resolution(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    pending = context.user_data.get("pending_video")
    if not pending:
        await query.edit_message_text("Video မတွေ့တော့ပါဘူး။ Video ကို ပြန်ပို့ပေးပါ။")
        return

    target = int(query.data.split(":")[1])
    if target not in (720, 1080):
        await query.edit_message_text("Resolution မမှန်ကန်ပါ။")
        return

    await query.edit_message_text(
        f"{target}p 60FPS အဖြစ် ပြုပြင်နေပါတယ်။ ခဏစောင့်ပေးပါ..."
    )
    chat_id = query.message.chat_id
    workdir = Path(tempfile.mkdtemp(prefix="mgaung_"))
    source = workdir / "input_video"
    output = workdir / f"MgAung_{target}p_60fps.mp4"

    try:
        tg_file = await context.bot.get_file(pending["file_id"])
        await tg_file.download_to_drive(custom_path=str(source))

        info = await run_ffprobe(source)
        width = info.get("width", "?")
        height = info.get("height", "?")
        fps = info.get("r_frame_rate", "?")

        await context.bot.send_chat_action(chat_id, ChatAction.UPLOAD_DOCUMENT)
        await process_video(source, output, target)

        out_size = output.stat().st_size
        if out_size > MAX_OUTPUT_BYTES:
            await context.bot.send_message(
                chat_id,
                "ပြုပြင်မှု ပြီးပါပြီ၊ ဒါပေမဲ့ Output က 50MB ကျော်နေပါတယ်။ "
                "ပုံမှန် Telegram Bot API နဲ့ ပြန်ပို့လို့မရသေးပါဘူး။ "
                "နောက်ဗားရှင်းမှာ Local Bot API Server ထည့်နိုင်ပါတယ်။"
            )
            return

        caption = (
            f"✅ Mg Aung Video Enhancer v1.0\n"
            f"မူရင်း: {width}×{height} · FPS: {fps}\n"
            f"Output: {target}p · 60 FPS\n"
            f"File size: {out_size / (1024 * 1024):.1f} MB"
        )
        with output.open("rb") as f:
            await context.bot.send_document(
                chat_id=chat_id, document=f,
                filename=output.name, caption=caption
            )
    except Exception as exc:
        log.exception("Video processing failed")
        await context.bot.send_message(
            chat_id,
            "Video ပြုပြင်ရာမှာ အမှားတစ်ခု ဖြစ်သွားပါတယ်။ "
            "နောက်တစ်ကြိမ် စမ်းကြည့်ပါ။"
        )
    finally:
        context.user_data.pop("pending_video", None)
        shutil.rmtree(workdir, ignore_errors=True)

def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(choose_resolution, pattern=r"^enhance:(720|1080)$"))
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video))
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
