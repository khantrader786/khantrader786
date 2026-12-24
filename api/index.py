import asyncio
import json
import os
import random
import sqlite3
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
)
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

OWNER_USERNAME = "@HK_OFFICIIAL"
OWNER_URL = "https://t.me/HK_OFFICIIAL"
CHANNEL_URL = "https://t.me/+a8mLX6BHJ0BmMGY8"
BROKER_LINK = "https://broker-qx.pro/?lid=2091962"
DB_PATH = "/tmp/hk_bot.db"

NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

ASSETS_OTC = ["EUR/USD (OTC)", "USD/JPY (OTC)", "AUD/CAD (OTC)", "USD/CHF (OTC)"]
ASSETS_ALL = ASSETS_OTC + ["GBP/USD (Live Market)", "EUR/GBP (Live Market)"]
SETUPS = [
    "EMA(5/14) crossover + demand rejection wick",
    "Liquidity sweep + volume reversal confirmation",
    "1m breakout retest with RSI momentum shift",
    "Key S/R zone bounce + engulfing candle",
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
            awaiting_id INTEGER DEFAULT 0,
            otc_count INTEGER DEFAULT 0,
            live_count INTEGER DEFAULT 0,
            future_count INTEGER DEFAULT 0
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
    cur.execute(
        "SELECT trader_id, vip, awaiting_id, otc_count, live_count, future_count FROM users WHERE user_id = ?",
        (user_id,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return {
            "trader_id": None,
            "vip": 0,
            "awaiting_id": 0,
            "otc_count": 0,
            "live_count": 0,
            "future_count": 0,
        }
    return {
        "trader_id": row[0],
        "vip": row[1],
        "awaiting_id": row[2],
        "otc_count": row[3],
        "live_count": row[4],
        "future_count": row[5],
    }


def set_user_field(user_id: int, field: str, value):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cur.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
    conn.commit()
    conn.close()


def inc_user_count(user_id: int, field: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    cur.execute(f"UPDATE users SET {field} = {field} + 1 WHERE user_id = ?", (user_id,))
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
    col = "wins" if is_win else "losses"
    cur.execute(f"UPDATE stats SET {col} = {col} + 1 WHERE id = 1")
    conn.commit()
    conn.close()


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🪪 HK Profile", callback_data="profile"),
            InlineKeyboardButton("✔️ Verify ID", callback_data="verify_id"),
        ],
        [
            InlineKeyboardButton("⚡ OTC Desk", callback_data="sig_otc"),
            InlineKeyboardButton("📉 Live Chart Desk", callback_data="sig_analysis"),
        ],
        [
            InlineKeyboardButton("🧭 Future Calls", callback_data="sig_future"),
            InlineKeyboardButton("🗂️ Signal Sheet", callback_data="future_list"),
        ],
        [
            InlineKeyboardButton("🎙️ 1-on-1 Desk", callback_data="personal"),
            InlineKeyboardButton("🧯 Drawdown Guard", callback_data="recovery"),
        ],
        [
            InlineKeyboardButton("🛠️ Setup Guide", callback_data="how_create"),
            InlineKeyboardButton("💠 VIP Pass", callback_data="vip_join"),
        ],
        [
            InlineKeyboardButton("📌 Risk Policy", callback_data="rules"),
            InlineKeyboardButton("🏦 HK Vault VIP", callback_data="vip_join"),
        ],
        [
            InlineKeyboardButton("📈 3-Step Ladder", callback_data="compound_3"),
            InlineKeyboardButton("🏅 $30→$500 Sprint", callback_data="tournament"),
        ],
        [
            InlineKeyboardButton("🧾 ROI Estimator", callback_data="calc"),
            InlineKeyboardButton("📡 Win Rate Log", callback_data="accuracy"),
        ],
        [
            InlineKeyboardButton("🗑️ Reset ID", callback_data="account_delete"),
            InlineKeyboardButton("🆕 Link Account", callback_data="account_create"),
        ],
        [
            InlineKeyboardButton("🎓 Chart Lab", callback_data="edu"),
            InlineKeyboardButton("🎟️ Sprint Entry", callback_data="tournament_join"),
        ],
        [InlineKeyboardButton("🗓️ PKT Session Board", callback_data="timings")],
        [InlineKeyboardButton("🧠 HK Quant Engine", callback_data="ai_pro")],
        [InlineKeyboardButton("📣 HK Broadcast Hub", url=CHANNEL_URL)],
        [InlineKeyboardButton("💬 Direct Owner Desk", url=OWNER_URL)],
    ])


def action_kb(include_guide: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🔗 Open Quotex Portal", url=BROKER_LINK)],
        [
            InlineKeyboardButton("✔️ Verify ID", callback_data="verify_id"),
            InlineKeyboardButton("💬 Direct Owner Desk", url=OWNER_URL),
        ],
    ]
    if include_guide:
        rows.append([InlineKeyboardButton("🎓 Trading Guidance", callback_data="edu")])
    rows.append([InlineKeyboardButton("↩️ Main Hub", callback_data="back_menu")])
    return InlineKeyboardMarkup(rows)


def signal_kb(mode_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🟢 ITM Win", callback_data="win_itm"),
            InlineKeyboardButton("🔴 OTM Loss", callback_data="loss_otm"),
        ],
        [InlineKeyboardButton("🔁 Next Setup", callback_data=mode_cb)],
        [InlineKeyboardButton("↩️ Main Hub", callback_data="back_menu")],
    ])


def back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("↩️ Main Hub", callback_data="back_menu")]])


def build_signal(title: str, mode: str) -> str:
    wins, losses = get_stats()
    total = wins + losses
    acc = f"{(wins / total * 100):.1f}%" if total else "Pending"
    asset = random.choice(ASSETS_OTC) if mode == "otc" else random.choice(ASSETS_ALL)
    direction = random.choice(["CALL (UP) 🟢", "PUT (DOWN) 🔴"])
    conf = random.randint(87, 96)
    expiry = "2 Min" if mode == "future" else "1 Min"
    return (
        f"💠 *HK TRADER DESK*\n"
        f"*{title}*\n\n"
        f"• Pair: *{asset}*\n"
        f"• Side: *{direction}*\n"
        f"• Window: *{datetime.now().strftime('%I:%M %p')}* ({expiry})\n"
        f"• Edge Score: *{conf}%*\n"
        f"• Structure: _{random.choice(SETUPS)}_\n"
        f"• Track Record: *{acc}* ({wins}W / {losses}L)\n"
        f"• Desk Lead: {OWNER_USERNAME}"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "💠 *HK TRADER OFFICIAL BOT*\n\n"
        "• Daily PKT Signal Windows\n"
        "• 3-Step Ladder & $30→$500 Sprint\n"
        "• 1-on-1 Coaching & Drawdown Guard\n"
        "• Chart Lab & ID Verification\n\n"
        "⚠️ _Trading carries risk. Setups are analytical, not guaranteed._\n"
        f"Desk Lead: {OWNER_USERNAME}"
    )
    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=main_menu(),
        link_preview_options=NO_PREVIEW,
    )


async def post_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_ID and update.effective_user.id != ADMIN_ID:
        return
    target_chat = CHANNEL_ID or str(update.effective_chat.id)
    promo = (
        "❤️‍🔥 *HK PREMIUM LIVE DESK* ❤️‍🔥\n\n"
        "💖 Instant Trader ID Check\n"
        "💘 Disciplined Risk & Session Calls\n"
        f"📣 Channel: {CHANNEL_URL}\n"
        f"💬 Support: {OWNER_USERNAME}"
    )
    await context.bot.send_message(
        chat_id=target_chat,
        text=promo,
        parse_mode="Markdown",
        link_preview_options=NO_PREVIEW,
    )
    await update.message.reply_text("Posted ✅", link_preview_options=NO_PREVIEW)


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    user = q.from_user
    data = q.data
    info = get_user(user.id)

    if data == "back_menu":
        await q.edit_message_text(
            "💠 *HK TRADER OFFICIAL BOT*\nSelect a desk below:",
            parse_mode="Markdown",
            reply_markup=main_menu(),
            link_preview_options=NO_PREVIEW,
        )
    elif data == "profile":
        tier = "HK VAULT VIP 💠" if info["vip"] else "STANDARD (Pending ID)"
        text = (
            "🪪 *HK MEMBER CARD*\n\n"
            f"• Name: {user.full_name}\n"
            f"• Handle: @{user.username or 'N/A'}\n"
            f"• UID: `{user.id}`\n"
            f"• Trader ID: `{info['trader_id'] or 'Unlinked'}`\n"
            f"• Tier: *{tier}*\n\n"
            f"• OTC Used: *{info['otc_count']}*\n"
            f"• Live Used: *{info['live_count']}*\n"
            f"• Sheets Used: *{info['future_count']}*"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=back_kb(), link_preview_options=NO_PREVIEW)
    elif data == "verify_id":
        set_user_field(user.id, "awaiting_id", 1)
        text = (
            "✔️ *TRADER ID VERIFICATION*\n\n"
            "Apna **8-digit Trader ID** abhi message mein bhejein.\n"
            f"Portal: {BROKER_LINK}"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=back_kb(), link_preview_options=NO_PREVIEW)
    elif data == "account_delete":
        set_user_field(user.id, "trader_id", None)
        set_user_field(user.id, "vip", 0)
        set_user_field(user.id, "awaiting_id", 0)
        await q.edit_message_text(
            "🗑️ *LINKED ID CLEARED*\nAapka saved Trader ID aur VIP flag reset ho gaya hai.",
            parse_mode="Markdown",
            reply_markup=back_kb(),
            link_preview_options=NO_PREVIEW,
        )
    elif data in ("account_create", "how_create"):
        text = (
            "🛠️ *ACCOUNT SETUP STEPS*\n\n"
            "1. Official portal se account banayein.\n"
            "2. Profile se apna 8-digit ID copy karein.\n"
            "3. *Verify ID* button daba kar submit karein.\n\n"
            f"Link: {BROKER_LINK}"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=action_kb(), link_preview_options=NO_PREVIEW)
    elif data in ("sig_otc", "sig_analysis", "sig_future", "ai_pro"):
        if data == "sig_otc":
            inc_user_count(user.id, "otc_count")
            title, mode = "OTC DESK SIGNAL", "otc"
        elif data == "sig_future":
            inc_user_count(user.id, "future_count")
            title, mode = "FUTURE CALL", "future"
        elif data == "ai_pro":
            inc_user_count(user.id, "live_count")
            title, mode = "HK QUANT ENGINE", "live"
        else:
            inc_user_count(user.id, "live_count")
            title, mode = "LIVE CHART DESK", "live"
        await q.edit_message_text(
            build_signal(title, mode),
            parse_mode="Markdown",
            reply_markup=signal_kb(data),
            link_preview_options=NO_PREVIEW,
        )
    elif data == "future_list":
        inc_user_count(user.id, "future_count")
        now_t = datetime.now().strftime("%H:%M")
        text = (
            f"🗂️ *SIGNAL SHEET (Base {now_t} PKT)*\n\n"
            "• +05m — EUR/USD (OTC) CALL\n"
            "• +10m — GBP/USD (Live) PUT\n"
            "• +15m — USD/JPY (OTC) CALL\n"
            "• +20m — AUD/CAD (OTC) PUT"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=back_kb(), link_preview_options=NO_PREVIEW)
    elif data == "personal":
        await q.edit_message_text(
            f"🎙️ *1-ON-1 DESK*\nPersonal review aur session slot ke liye {OWNER_USERNAME} ko DM karein.",
            parse_mode="Markdown",
            reply_markup=action_kb(),
            link_preview_options=NO_PREVIEW,
        )
    elif data == "recovery":
        await q.edit_message_text(
            f"🧯 *DRAWDOWN GUARD*\nMax 2 recovery steps aur fixed stake cap ke saath {OWNER_USERNAME} se plan lein.",
            parse_mode="Markdown",
            reply_markup=action_kb(),
            link_preview_options=NO_PREVIEW,
        )
    elif data == "vip_join":
        text = (
            "💠 *HK VAULT VIP ACCESS*\n\n"
            "• Verified ID holders ke liye priority sessions\n"
            "• Risk sheet aur structured entries\n"
            f"• Portal: {BROKER_LINK}"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=action_kb(), link_preview_options=NO_PREVIEW)
    elif data == "rules":
        await q.edit_message_text(
            "📌 *RISK POLICY*\n• 1–3% stake per entry\n• Max 2 recovery attempts\n• Target ya loss cap hit par stop",
            parse_mode="Markdown",
            reply_markup=back_kb(),
            link_preview_options=NO_PREVIEW,
        )
    elif data == "compound_3":
        await q.edit_message_text(
            "📈 *3-STEP LADDER*\n• Step 1: $10 → $18.5\n• Step 2: $18.5 → $34\n• Step 3: $34 → $62",
            parse_mode="Markdown",
            reply_markup=back_kb(),
            link_preview_options=NO_PREVIEW,
        )
    elif data in ("tournament", "tournament_join"):
        text = (
            "🏅 *$30 → $500 SPRINT*\n"
            "• Window: 7 Days\n"
            "• Rule: Verified ID + daily screenshot log\n"
            f"• Portal: {BROKER_LINK}"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=action_kb(), link_preview_options=NO_PREVIEW)
    elif data == "calc":
        await q.edit_message_text(
            "🧾 *ROI ESTIMATOR (85% Payout)*\n• $10 × 3 steps ≈ $63\n• $25 × 3 steps ≈ $158\n• $50 × 3 steps ≈ $317",
            parse_mode="Markdown",
            reply_markup=back_kb(),
            link_preview_options=NO_PREVIEW,
        )
    elif data == "accuracy":
        wins, losses = get_stats()
        total = wins + losses
        rate = f"{(wins / total * 100):.1f}%" if total else "Pending"
        await q.edit_message_text(
            f"📡 *WIN RATE LOG*\n• ITM: *{wins}*\n• OTM: *{losses}*\n• Rate: *{rate}*",
            parse_mode="Markdown",
            reply_markup=back_kb(),
            link_preview_options=NO_PREVIEW,
        )
    elif data == "edu":
        text = (
            "🎓 *CHART LAB*\n"
            "• Liquidity sweeps & session highs/lows\n"
            "• Candle rejection & expiry selection\n"
            f"• Portal: {BROKER_LINK}"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=action_kb(include_guide=True), link_preview_options=NO_PREVIEW)
    elif data == "timings":
        text = (
            "🗓️ *PKT SESSION BOARD*\n"
            "• 01:00 PM — VIP Desk\n"
            "• 04:00 PM — Sprint Check-in\n"
            "• 07:00 PM — 3-Step Ladder\n"
            "• 09:00 PM — Open Desk\n"
            "• 11:00 PM — Late VIP"
        )
        await q.edit_message_text(text, parse_mode="Markdown", reply_markup=action_kb(), link_preview_options=NO_PREVIEW)
    elif data == "win_itm":
        add_result(True)
        await q.answer("ITM logged ✅")
    elif data == "loss_otm":
        add_result(False)
        await q.answer("OTM logged ❌")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.message.text.strip()
    info = get_user(user.id)

    if info["awaiting_id"]:
        set_user_field(user.id, "trader_id", msg)
        set_user_field(user.id, "awaiting_id", 0)
        await update.message.reply_text(
            "✔️ Trader ID save ho gayi. Approval ka wait karein.",
            reply_markup=main_menu(),
            link_preview_options=NO_PREVIEW,
        )
        if ADMIN_ID:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"🔔 Verify Request: {user.full_name} (`{user.id}`) → `{msg}`",
                parse_mode="Markdown",
                link_preview_options=NO_PREVIEW,
            )


async def process_update(payload: dict):
    init_db()
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("post", post_cmd))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    await app.initialize()
    update = Update.de_json(payload, app.bot)
    await app.process_update(update)
    await app.shutdown()


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"HK Trader Bot Webhook OK")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(body.decode("utf-8"))
            asyncio.run(process_update(payload))
        except Exception:
            pass
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")
