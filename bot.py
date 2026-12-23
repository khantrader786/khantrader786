import os
import random
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL_ID = os.getenv("CHANNEL_ID", "")  # Private channel ke liye -100... numeric ID

OWNER_USERNAME = "@HK_OFFICIIAL"
CHANNEL_URL = "https://t.me/+a8mLX6BHJ0BmMGY8"
BROKER_LINK = "https://broker-qx.pro/?lid=2091962"
BOT_URL = os.getenv("BOT_URL", "https://t.me/YourHKBotUsername")

USERS = {}
STATS = {"wins": 0, "losses": 0}

ASSETS = ["EUR/USD (OTC)", "GBP/USD (Live)", "USD/JPY (OTC)", "AUD/CAD (OTC)"]
SETUPS = [
    "EMA(5/14) cross + rejection wick at support",
    "Liquidity sweep + bullish engulfing",
    "Range breakout retest on 1m chart",
]


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👤 MY PROFILE", callback_data="profile"),
            InlineKeyboardButton("✅ VERIFY TRADER ID", callback_data="verify_id"),
        ],
        [
            InlineKeyboardButton("📈 Analysis Signals", callback_data="signals"),
            InlineKeyboardButton("💎 HK PREMIUM VIP", callback_data="vip"),
        ],
        [
            InlineKeyboardButton("🏆 $30 TO $500 TOURNAMENT", callback_data="tournament"),
            InlineKeyboardButton("🕒 SESSION TIMINGS", callback_data="timings"),
        ],
        [
            InlineKeyboardButton("📣 JOIN CHANNEL", url=CHANNEL_URL),
            InlineKeyboardButton("☎️ CONTACT OWNER", url=f"https://t.me/{OWNER_USERNAME.lstrip('@')}"),
        ],
    ])


def signal_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ WIN (ITM)", callback_data="win"),
            InlineKeyboardButton("❌ LOSS (OTM)", callback_data="loss"),
        ],
        [InlineKeyboardButton("🔄 NEW SIGNAL", callback_data="signals")],
        [InlineKeyboardButton("⬅️ BACK MENU", callback_data="back")],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "💎 *HK TRADER OFFICIAL BOT* 💎\n"
        "⚠️ _Trading carries risk. Signals are educational/analytical._\n\n"
        "Choose an option below:",
        parse_mode="Markdown",
        reply_markup=main_menu(),
    )


async def post_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if not CHANNEL_ID:
        await update.message.reply_text("❌ CHANNEL_ID set nahi hai.")
        return

    caption = (
        "🟨 *JOIN HK PREMIUM VIP SIGNALS GROUP NOW* 🟨\n\n"
        "1️⃣ CREATE QUOTEX ACCOUNT WITH BELOW LINK 👇 👇\n"
        f"{BROKER_LINK}\n\n"
        f"2️⃣ SEND YOUR TRADER ID TO {OWNER_USERNAME} OR USE VIP BOT\n"
        "3️⃣ GET VIP ACCESS & DAILY SESSIONS"
    )
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("VIP BOT", url=BOT_URL),
        InlineKeyboardButton("QUOTEX", url=BROKER_LINK),
        InlineKeyboardButton("DM ME", url=f"https://t.me/{OWNER_USERNAME.lstrip('@')}"),
    ]])

    if update.message.reply_to_message and update.message.reply_to_message.photo:
        photo_id = update.message.reply_to_message.photo[-1].file_id
        await context.bot.send_photo(
            chat_id=CHANNEL_ID,
            photo=photo_id,
            caption=caption,
            parse_mode="Markdown",
            reply_markup=keyboard,
        )
    else:
        await context.bot.send_message(
            chat_id=CHANNEL_ID,
            text=caption,
            parse_mode="Markdown",
            reply_markup=keyboard,
        )
    await update.message.reply_text("✅ Promo post channel mein send ho gayi.")


async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if not context.args:
        await update.message.reply_text("Usage: /approve <user_id>")
        return

    uid = int(context.args[0])
    USERS.setdefault(uid, {})["vip"] = True
    await update.message.reply_text(f"✅ User `{uid}` approved for HK PREMIUM BOT.", parse_mode="Markdown")
    try:
        await context.bot.send_message(
            chat_id=uid,
            text="🎉 Mubarak ho! Aapki Trader ID approve ho gayi hai. Ab aap *HK PREMIUM BOT* VIP member hain.",
            parse_mode="Markdown",
        )
    except Exception:
        pass


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    user = q.from_user
    data = q.data
    info = USERS.get(user.id, {})

    if data == "back":
        await q.edit_message_text("💎 *HK TRADER OFFICIAL BOT* 💎", parse_mode="Markdown", reply_markup=main_menu())
    elif data == "profile":
        status = "VIP Active 💎" if info.get("vip") else "Pending / Standard"
        await q.edit_message_text(
            f"👤 *MY PROFILE*\n• Name: {user.full_name}\n• User ID: `{user.id}`\n"
            f"• Trader ID: `{info.get('trader_id', 'Not Verified')}`\n• Status: *{status}*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK MENU", callback_data="back")]]),
        )
    elif data == "verify_id":
        USERS.setdefault(user.id, {})["awaiting_id"] = True
        await q.edit_message_text(
            f"✅ *VERIFY TRADER ID*\n1. Register: {BROKER_LINK}\n2. Apni 8-digit Trader ID yahan type karein.",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK MENU", callback_data="back")]]),
        )
    elif data == "vip":
        await q.edit_message_text(
            f"💎 *HK PREMIUM BOT*\n• Link: {BROKER_LINK}\n• Support: {OWNER_USERNAME}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ VERIFY TRADER ID", callback_data="verify_id")],
                [InlineKeyboardButton("⬅️ BACK MENU", callback_data="back")],
            ]),
        )
    elif data == "tournament":
        await q.edit_message_text(
            "🏆 *$30 TO $500 TOURNAMENT*\n• Risk management follow karein\n• Verify ID first.",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK MENU", callback_data="back")]]),
        )
    elif data == "timings":
        await q.edit_message_text(
            "🕒 *SESSION TIMINGS (PKT)*\n• 01:00 PM\n• 04:00 PM\n• 07:00 PM\n• 09:00 PM",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK MENU", callback_data="back")]]),
        )
    elif data == "signals":
        total = STATS["wins"] + STATS["losses"]
        acc = f"{(STATS['wins']/total*100):.1f}%" if total else "N/A"
        await q.edit_message_text(
            "📊 *ANALYSIS HUB*\n"
            f"• Asset: *{random.choice(ASSETS)}*\n"
            f"• Direction: *{random.choice(['CALL (BUY)', 'PUT (SELL)'])}*\n"
            f"• Entry: *{datetime.now().strftime('%I:%M %p')} / 1m*\n"
            f"• Setup: _{random.choice(SETUPS)}_\n"
            f"• Accuracy: *{acc} ({STATS['wins']}W / {STATS['losses']}L)*",
            parse_mode="Markdown",
            reply_markup=signal_menu(),
        )
    elif data == "win":
        STATS["wins"] += 1
        await q.answer("WIN (ITM) saved ✅")
    elif data == "loss":
        STATS["losses"] += 1
        await q.answer("LOSS (OTM) saved ❌")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.message.text.strip()
    state = USERS.setdefault(user.id, {})

    if state.get("awaiting_id"):
        state["trader_id"] = msg
        state["awaiting_id"] = False
        await update.message.reply_text("✅ Trader ID submit ho gayi. Approval ka wait karein.", reply_markup=main_menu())
        if ADMIN_ID:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=(
                    "🔔 *New Trader ID*\n"
                    f"User: {user.full_name} (@{user.username or 'N/A'})\n"
                    f"ID: `{user.id}` | Trader ID: `{msg}`\n"
                    f"Approve: `/approve {user.id}`"
                ),
                parse_mode="Markdown",
            )


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable set karein.")
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("post", post_promo))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.run_polling()


if __name__ == "__main__":
    main()
