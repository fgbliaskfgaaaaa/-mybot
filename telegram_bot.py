import asyncio
import logging
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatMemberUpdated
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)
from telegram.error import TelegramError

# ===================== تنظیمات =====================
BOT_TOKEN = "8916488303:AAG6mhzJLT8lgIluhuKocwE19T_X_4AVT8o"          # توکن ربات از BotFather
ADMIN_IDS = [8064410305]                     # آیدی عددی ادمین‌ها

# 4 کانال اجباری (username بدون @)
REQUIRED_CHANNELS = [
    {"id": "@nabzzkhabar", "نبض خبر": "کانال اول",  "url": "https://t.me/nabzzkhabar"},
    {"id": "@vatannihot", "وطنی هات": "کانال دوم",  "url": "https://t.me/vatannihot"},
    {"id": "@nabzv2ray", "نبض کانفیگ": "کانال سوم",  "url": "https://t.me/nabzv2ray"},
    {"id": "@zapasvatanihot", "زاپاس": "کانال چهارم","url": "https://t.me/zapasvatanihot"},
]

VIDEO_DELETE_DELAY = 10   # ثانیه تا حذف ویدیو
# ====================================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ذخیره‌سازی ساده در حافظه  {file_id: {"file_id": ..., "caption": ...}}
video_store: dict[str, dict] = {}


# ─────────────────── helpers ───────────────────

async def is_member(bot, user_id: int, channel_id: str) -> bool:
    """بررسی عضویت کاربر در یک کانال"""
    try:
        member = await bot.get_chat_member(channel_id, user_id)
        return member.status in ("member", "administrator", "creator")
    except TelegramError:
        return False


async def get_not_joined(bot, user_id: int) -> list[dict]:
    """لیست کانال‌هایی که کاربر عضو نیست"""
    not_joined = []
    for ch in REQUIRED_CHANNELS:
        if not await is_member(bot, user_id, ch["id"]):
            not_joined.append(ch)
    return not_joined


def join_keyboard(not_joined: list[dict], video_key: str) -> InlineKeyboardMarkup:
    """کیبورد دکمه‌های عضویت در کانال‌ها"""
    buttons = [
        [InlineKeyboardButton(f"📢 {ch['name']}", url=ch["url"])]
        for ch in not_joined
    ]
    buttons.append([
        InlineKeyboardButton("✅ عضو شدم، بررسی کن", callback_data=f"check_{video_key}")
    ])
    return InlineKeyboardMarkup(buttons)


# ─────────────────── handlers ───────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    args = context.args  # /start VIDEO_KEY

    if args:
        video_key = args[0]
        await handle_video_request(update, context, video_key)
        return

    await update.message.reply_text(
        f"سلام {user.first_name} 👋\n\n"
        "این ربات برای دریافت ویدیوهای اختصاصی طراحی شده.\n"
        "لینک ویدیو رو از فرستنده بگیر و کلیک کن."
    )


async def handle_video_request(update: Update, context: ContextTypes.DEFAULT_TYPE, video_key: str):
    """مدیریت درخواست ویدیو با بررسی عضویت"""
    user_id = update.effective_user.id
    bot = context.bot

    if video_key not in video_store:
        await update.message.reply_text("❌ این لینک معتبر نیست یا ویدیو حذف شده.")
        return

    not_joined = await get_not_joined(bot, user_id)

    if not_joined:
        channel_list = "".join(["• " + ch["name"] + "\n" for ch in not_joined])
        await update.message.reply_text(
            "🔒 برای دریافت ویدیو، ابتدا در تمام کانال‌های زیر عضو شو:\n\n" + channel_list,
            reply_markup=join_keyboard(not_joined, video_key),
        )
        return

    await send_video_to_user(update.message, context, video_key)


async def callback_check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بررسی عضویت بعد از کلیک دکمه تأیید"""
    query = update.callback_query
    await query.answer()

    video_key = query.data.replace("check_", "")
    user_id = query.from_user.id
    bot = context.bot

    if video_key not in video_store:
        await query.edit_message_text("❌ این لینک معتبر نیست یا ویدیو حذف شده.")
        return

    not_joined = await get_not_joined(bot, user_id)

    if not_joined:
        channel_list = "".join(["• " + ch["name"] + "\n" for ch in not_joined])
        await query.edit_message_text(
            "⛔️ هنوز در همه کانال‌ها عضو نشدی!\n\n" + channel_list,
            reply_markup=join_keyboard(not_joined, video_key),
        )
        return

    await query.edit_message_text("✅ عضویت تأیید شد! ویدیو در حال ارسال...")
    await send_video_to_user(query.message, context, video_key, chat_id=query.message.chat_id)


async def send_video_to_user(
    message, context: ContextTypes.DEFAULT_TYPE, video_key: str, chat_id: int = None
):
    """ارسال ویدیو و حذف بعد از 10 ثانیه"""
    bot = context.bot
    target_chat = chat_id or message.chat_id
    video_data = video_store[video_key]

    warning_msg = await bot.send_message(
        chat_id=target_chat,
        text="⚠️ ویدیو بعد از 10 ثانیه حذف می‌شه، همین الان ذخیرش کن! 💾",
    )

    video_msg = await bot.send_video(
        chat_id=target_chat,
        video=video_data["file_id"],
        caption=video_data.get("caption", ""),
        supports_streaming=True,
    )

    # زمان‌بندی حذف
    async def delete_later():
        await asyncio.sleep(VIDEO_DELETE_DELAY)
        try:
            await bot.delete_message(chat_id=target_chat, message_id=video_msg.message_id)
            await bot.delete_message(chat_id=target_chat, message_id=warning_msg.message_id)
            await bot.send_message(
                chat_id=target_chat,
                text=(
                    "🗑 ویدیو حذف شد.\n"
                    "برای مشاهده دوباره، روی لینک اصلی کلیک کن."
                ),
            )
        except TelegramError as e:
            logger.warning("خطا در حذف: %s", e)

    asyncio.create_task(delete_later())


# ─────────── آپلود ویدیو توسط ادمین ───────────

async def admin_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ادمین ویدیو ارسال می‌کند و ربات لینک می‌دهد"""
    user_id = update.effective_user.id
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("⛔️ فقط ادمین‌ها می‌توانند ویدیو آپلود کنند.")
        return

    video = update.message.video
    if not video:
        await update.message.reply_text("❌ لطفاً یک ویدیو بفرست.")
        return

    file_id = video.file_id
    # کلید منحصربه‌فرد از file_unique_id
    video_key = video.file_unique_id
    caption = update.message.caption or ""

    video_store[video_key] = {"file_id": file_id, "caption": caption}

    bot_username = (await context.bot.get_me()).username
    link = f"https://t.me/{bot_username}?start={video_key}"

    await update.message.reply_text(
        f"✅ ویدیو ذخیره شد!\n\n"
        f"🔗 لینک اشتراک‌گذاری:\n`{link}`\n\n"
        "این لینک رو برای کاربران بفرست.",
        parse_mode="Markdown",
    )


async def list_videos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ادمین لیست ویدیوهای ذخیره‌شده رو ببینه"""
    if update.effective_user.id not in ADMIN_IDS:
        return

    if not video_store:
        await update.message.reply_text("هیچ ویدیویی ذخیره نشده.")
        return

    bot_username = (await context.bot.get_me()).username
    lines = []
    for key, data in video_store.items():
        link = f"https://t.me/{bot_username}?start={key}"
        cap = data.get("caption", "(بدون توضیح)")[:30]
        lines.append(f"• {cap}\n  `{link}`")

    await update.message.reply_text(
        "📋 ویدیوهای ذخیره‌شده:\n\n" + "\n\n".join(lines),
        parse_mode="Markdown",
    )


async def help_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        return
    await update.message.reply_text(
        "📖 راهنمای ادمین:\n\n"
        "• ویدیو بفرست ← لینک می‌گیری\n"
        "• /list ← لیست همه ویدیوها\n"
        "• /help ← این راهنما\n\n"
        "کاربران با لینک وارد بات می‌شن،\n"
        "اگه عضو 4 کانال نباشن اول باید عضو بشن."
    )


# ─────────────────── main ───────────────────

def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("list", list_videos))
    app.add_handler(CommandHandler("help", help_admin))
    app.add_handler(MessageHandler(filters.VIDEO, admin_upload))
    app.add_handler(CallbackQueryHandler(callback_check, pattern=r"^check_"))

    logger.info("ربات در حال اجراست...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
