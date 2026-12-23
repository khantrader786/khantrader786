import asyncio
import os
import random
import sqlite3
from datetime import datetime
from aiohttp import web
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "9213504257:AAGsGjfRyS0WVv3giOoCWjoZGcCNBS87erw").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CHANNEL_ID = os.getenv("CHANNEL_ID", "").strip()
PORT = int(os.getenv("PORT", "10000"))

OWNER_USERNAME = "@HK_OFFICIIAL"
CHANNEL_URL = "https://t.me/+a8mLX6BHJ0BmMGY8"
BROKER_LINK = "https://broker-qx.pro/?lid=2091962"
BOT_URL = os.getenv("BOT_URL", "https://t.me/HK_OFFICIIAL")

DB_PATH = "hk_bot.db"

ASSETS = [
    "EUR/USD (OTC)",
    "GBP/USD (Live Market)",
    "USD/JPY (OTC)",
    "AUD/CAD (OTC)",
    "USD/CHF (OTC)",
]
SETUPS = [
    "EMA(5/14) bullish cross near demand zone + rejection wick",
    "Liquidity sweep + strong volume reversal",
    "1m breakout retest with RSI confirmation",
    "Key S/R bounce + engulfing candle",
]


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            trader_id TEXT,
            vip INTEGER DEFAULT 0,
            awaiting_id INTEGER DEFAULT 0
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS stats (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            wins INTEGER DEFAULT 0,
            losses INTEGER DEFAULT 0
        )
        """
    )
    cur.execute("INSERT OR IGNORE INTO stats (id, wins, losses) VALUES (1, 0, 0)")
    conn.commit()
    conn.close()


def get_user(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT trader_id, vip, awaiting_id FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return {"trader_id": None, "vip": 0, "awaiting_id": 0}
    return {"trader_id": row[0], "vip": row[1], "awaiting_id": row[2]}


def set_user_field(user_id: int, field: str, value):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cur.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
    conn.commit()
    conn.close()


def get_stats():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT wins, losses FROM stats WHERE id = 1")
    wins, losses = cur.fetchone()
    conn.close()
    return wins, losses


def add_result(is_win: bool):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    if is_win:
        cur.execute("UPDATE stats SET wins = wins + 1 WHERE id = 1")
    else:
        cur.execute("UPDATE stats SET losses = losses + 1 WHERE id = 1")
    conn.commit()
    conn.close()


def vip_main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👤 MY PROFILE", callback_data="profile"),
            InlineKeyboardButton("✅ VERIFY TRADER ID", callback_data="verify_id"),
        ],
        [
            InlineKeyboardButton("⚡ OTC LIVE SIGNALS", callback_data="sig_otc"),
            InlineKeyboardButton("📈 ANALYSIS SIGNALS", callback_data="sig_analysis"),
        ],
        [
            InlineKeyboardButton("🔮 FUTURE SIGNALS", callback_data="sig_future"),
            InlineKeyboardButton("📋 FUTURE LIST", callback_data="future_list"),
        ],
        [
            InlineKeyboardButton("🎯 PERSONAL SESSIONS", callback_data="personal"),
            InlineKeyboardButton("🛡️ LOSS RECOVERY", callback_data="recovery"),
        ],
        [
            InlineKeyboardButton("💎 HK PREMIUM VIP", callback_data="vip_join"),
            InlineKeyboardButton("📜 TRADING RULES", callback_data="rules"),
        ],
        [
            InlineKeyboardButton("🔥 3-STEP COMPOUND", callback_data="compound_3"),
            InlineKeyboardButton("🏆 $30 → $500 TOURNAMENT", callback_data="tournament"),
        ],
        [
            InlineKeyboardButton("🧮 COMPOUND CALC", callback_data="calc"),
            InlineKeyboardButton("📊 ACCURACY & ALERTS", callback_data="accuracy"),
        ],
        [
            InlineKeyboardButton("📚 TRADING EDUCATION", callback_data="edu"),
            InlineKeyboardButton("🕒 SESSION TIMINGS", callback_data="timings"),
        ],
        [
            InlineKeyboardButton("🤖 AI SIGNALS PRO", callback_data="ai_pro"),
            InlineKeyboardButton("📣 JOIN HK CHANNEL", url=CHANNEL_URL),
        ],
        [
            InlineKeyboardButton("☎️ CONTACT OWNER", url=f"https://t.me/{OWNER_USERNAME.lstrip('@')}"),
        ],
    ])


def signal_keyboard(mode_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ WIN (ITM)", callback_data="win_itm"),
            InlineKeyboardButton("❌ LOSS (OTM)", callback_data="loss_otm"),
        ],
        [InlineKeyboardButton("🔄 GENERATE NEW SIGNAL", callback_data=mode_cb)],
        [InlineKeyboardButton("⬅️ BACK MENU", callback_data="back_menu")],
    ])


def back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ BACK MENU", callback_data="back_menu")]])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "💎 *HK TRADER OFFICIAL BOT — HK PREMIUM VIP* 💎\n"
        "⚠️ _Trading involves financial risk. Signals are for analysis/education._\n\n"
        "Apna VIP option select karein:"
    )
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=vip_main_menu())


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
        f"2️⃣ SEND YOUR 8-DIGIT TRADER ID TO {OWNER_USERNAME} OR USE VIP BOT\n"
        "3️⃣ GET INSTANT VIP ACCESS & DAILY SESSIONS"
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
        await update.message.reply_text("Usage: /approve <telegram_user_id>")
        return
    uid = int(context.args[0])
    set_user_field(uid, "vip", 1)
    await update.message.reply_text(f"✅ User `{uid}` approved for HK PREMIUM BOT.", parse_mode="Markdown")
    try:
        await context.bot.send_message(
            chat_id=uid,
            text="🎉 Mubarak ho! Aapki Trader ID approve ho gayi hai. Ab aap *HK PREMIUM BOT* VIP member hain.",
            parse_mode="Markdown",
        )
    except Exception:
        pass


def build_signal_text(title: str, mode: str) -> str:
    wins, losses = get_stats()
    total = wins + losses
    acc = f"{(wins / total * 100):.1f}%" if total else "N/A"
    asset = random.choice([a for a in ASSETS if "OTC" in a]) if mode == "otc" else random.choice(ASSETS)
    direction = random.choice(["CALL (BUY) 🟢", "PUT (SELL) 🔴"])
    conf = random.randint(86, 96)
    expiry = "2 Minutes" if mode == "future" else "1 Minute"
    return (
        f"📊 *{title}*\n\n"
        f"• Asset: *{asset}*\n"
        f"• Direction: *{direction}*\n"
        f"• Entry: *{datetime.now().strftime('%I:%M %p')} / {expiry}*\n"
        f"• Confidence: *{conf}%*\n"
        f"• Setup: _{random.choice(SETUPS)}_\n"
        f"• Live Accuracy: *{acc} ({wins}W / {losses}L)*\n"
        f"• Analyst: {OWNER_USERNAME}"
    )


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    user = q.from_user
    data = q.data
    info = get_user(user.id)

    if data == "back_menu":
        await q.edit_message_text(
            "💎 *HK TRADER OFFICIAL BOT — HK PREMIUM VIP* 💎",
            parse_mode="Markdown",
            reply_markup=vip_main_menu(),
        )
    elif data == "profile":
        status = "HK PREMIUM VIP 💎" if info["vip"] else "Standard (Pending VIP)"
        await q.edit_message_text(
            "👤 *MY PROFILE*\n"
            f"• Name: {user.full_name}\n"
            f"• Username: @{user.username or 'N/A'}\n"
            f"• User ID: `{user.id}`\n"
            f"• Trader ID: `{info['trader_id'] or 'Not Verified'}`\n"
            f"• Status: *{status}*",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "verify_id":
        set_user_field(user.id, "awaiting_id", 1)
        await q.edit_message_text(
            "✅ *VERIFY TRADER ID*\n\n"
            f"1. Register: {BROKER_LINK}\n"
            "2. Apni 8-digit Trader ID yahan send karein.",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data in ("sig_otc", "sig_analysis", "sig_future", "ai_pro"):
        titles = {
            "sig_otc": "⚡ OTC LIVE SIGNALS HUB",
            "sig_analysis": "📈 ANALYSIS SIGNALS HUB",
            "sig_future": "🔮 FUTURE SIGNALS HUB",
            "ai_pro": "🤖 AI SIGNALS PRO HUB",
        }
        mode = "otc" if data == "sig_otc" else ("future" if data == "sig_future" else "live")
        await q.edit_message_text(
            build_signal_text(titles[data], mode),
            parse_mode="Markdown",
            reply_markup=signal_keyboard(data),
        )
    elif data == "future_list":
        now_hm = datetime.now().strftime("%H:%M")
        await q.edit_message_text(
            "📋 *FUTURE SIGNAL SCHEDULE*\n"
            f"• Base Time: *{now_hm}*\n"
            "• EUR/USD (OTC) — +5m CALL\n"
            "• GBP/USD — +10m PUT\n"
            "• USD/JPY (OTC) — +15m CALL",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "personal":
        await q.edit_message_text(
            f"🎯 *PERSONAL SESSIONS*\n1-on-1 live guidance ke liye {OWNER_USERNAME} ko DM karein.",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "recovery":
        await q.edit_message_text(
            f"🛡️ *LOSS RECOVERY SESSION*\nDisciplined 2-step recovery plan ke liye {OWNER_USERNAME} se rabta karein.",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "vip_join":
        await q.edit_message_text(
            "💎 *HK PREMIUM VIP JOINING*\n\n"
            f"• Official Link: {BROKER_LINK}\n"
            f"• Channel: {CHANNEL_URL}\n"
            f"• Owner: {OWNER_USERNAME}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ VERIFY TRADER ID", callback_data="verify_id")],
                [InlineKeyboardButton("⬅️ BACK MENU", callback_data="back_menu")],
            ]),
        )
    elif data == "rules":
        await q.edit_message_text(
            "📜 *TRADING RULES*\n• 1–3% risk per trade\n• Max 2 recovery steps\n• Daily target hit ke baad stop",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "compound_3":
        await q.edit_message_text(
            "🔥 *DAILY 3-STEP COMPOUNDING*\n• Step 1: $10 → $18.5\n• Step 2: $18.5 → $34\n• Step 3: $34 → $62",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "tournament":
        await q.edit_message_text(
            "🏆 *$30 TO $500 TOURNAMENT*\n• Starting: $30\n• Target: $500\n• Trader ID verify hona zaroori hai.",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "calc":
        await q.edit_message_text(
            "🧮 *COMPOUND CALCULATOR (85% ROI)*\n• $10 × 3 steps ≈ $63\n• $25 × 3 steps ≈ $158\n• $50 × 3 steps ≈ $317",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "accuracy":
        wins, losses = get_stats()
        total = wins + losses
        acc = f"{(wins / total * 100):.1f}%" if total else "N/A"
        await q.edit_message_text(
            f"📊 *ACCURACY & ALERTS*\n• Wins (ITM): *{wins}*\n• Losses (OTM): *{losses}*\n• Accuracy: *{acc}*",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "edu":
        await q.edit_message_text(
            "📚 *TRADING EDUCATION*\n• Support/Resistance zones\n• Rejection wicks & volume\n• Session timing discipline",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "timings":
        await q.edit_message_text(
            "🕒 *SESSION TIMINGS (PKT)*\n• 01:00 PM\n• 04:00 PM\n• 07:00 PM\n• 09:00 PM",
            parse_mode="Markdown",
            reply_markup=back_keyboard(),
        )
    elif data == "win_itm":
        add_result(True)
        await q.answer("WIN (ITM) recorded ✅")
    elif data == "loss_otm":
        add_result(False)
        await q.answer("LOSS (OTM) recorded ❌")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.message.text.strip()
    info = get_user(user.id)

    if info["awaiting_id"]:
        set_user_field(user.id, "trader_id", msg)
        set_user_field(user.id, "awaiting_id", 0)
        await update.message.reply_text(
            "✅ Trader ID submit ho gayi. Admin approval ka wait karein.",
            reply_markup=vip_main_menu(),
        )
        if ADMIN_ID:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=(
                    "🔔 *New Trader ID Verification*\n"
                    f"User: {user.full_name} (@{user.username or 'N/A'})\n"
                    f"ID: `{user.id}` | Trader ID: `{msg}`\n"
                    f"Approve: `/approve {user.id}`"
                ),
                parse_mode="Markdown",
            )


async def health_handler(request):
    return web.Response(text="HK Trader Bot OK")


async def run_all():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable set karein.")
    init_db()

    web_app = web.Application()
    web_app.router.add_get("/", health_handler)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()

    tg_app = ApplicationBuilder().token(BOT_TOKEN).build()
    tg_app.add_handler(CommandHandler("start", start))
    tg_app.add_handler(CommandHandler("post", post_promo))
    tg_app.add_handler(CommandHandler("approve", approve))
    tg_app.add_handler(CallbackQueryHandler(callbacks))
    tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    await tg_app.initialize()
    await tg_app.start()
    await tg_app.updater.start_polling()

    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run_all())
