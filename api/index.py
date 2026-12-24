import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
ADMIN_ID = str(os.environ.get("ADMIN_ID", "")).strip()
CHANNEL_ID = os.environ.get("CHANNEL_ID", "").strip()
AFFILIATE_URL = os.environ.get("AFFILIATE_URL", "https://t.me/+a8mLX6BHJ0BmMGY8").strip()
CHANNEL_INVITE = os.environ.get("CHANNEL_INVITE", "https://t.me/+a8mLX6BHJ0BmMGY8").strip()
BRAND_NAME = os.environ.get("BRAND_NAME", "HK TRADER OFFICIAL").strip()

API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"

# Runtime state (serverless memory; persists across warm invocations)
STATE = {
    "users": {},          # uid -> {"username": ..., "name": ..., "trader_id": ..., "status": "none|pending|verified|rejected", "joined_at": ...}
    "awaiting_id": set(), # uids currently typing their trading ID
    "awaiting_broadcast": set(),
    "awaiting_custom_post": set(),
    "stats": {
        "starts": 0,
        "callbacks": 0,
        "verifications_submitted": 0,
        "verifications_approved": 0,
        "channel_posts": 0,
        "broadcasts": 0,
    },
    "recent_logs": [],
}


def log_event(text: str):
    ts = time.strftime("%H:%M:%S", time.gmtime())
    STATE["recent_logs"].append(f"[{ts} UTC] {text}")
    STATE["recent_logs"] = STATE["recent_logs"][-25:]


def tg_call(method: str, payload: dict):
    if not BOT_TOKEN:
        return {"ok": False, "error": "BOT_TOKEN missing in environment"}
    raw = json.dumps(payload).encode("utf-8")
    req = Request(
        f"{API_BASE}/{method}",
        data=raw,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, Exception) as exc:
        return {"ok": False, "error": str(exc)}


def is_admin(uid) -> bool:
    return bool(ADMIN_ID) and str(uid) == ADMIN_ID


def ensure_user(from_obj: dict):
    uid = str(from_obj.get("id", ""))
    if not uid:
        return ""
    if uid not in STATE["users"]:
        STATE["users"][uid] = {
            "username": from_obj.get("username", ""),
            "name": (from_obj.get("first_name", "") + " " + from_obj.get("last_name", "")).strip(),
            "trader_id": None,
            "status": "none",
            "joined_at": int(time.time()),
        }
    else:
        if from_obj.get("username"):
            STATE["users"][uid]["username"] = from_obj.get("username")
    return uid


def main_menu_keyboard(uid):
    rows = [
        [
            {"text": "📊 Session Desk", "callback_data": "desk_signals"},
            {"text": "🔗 Partner Link", "callback_data": "desk_affiliate"},
        ],
        [
            {"text": "✅ Verify ID", "callback_data": "desk_verify"},
            {"text": "🪪 My Status", "callback_data": "desk_status"},
        ],
        [
            {"text": "📜 Desk Rules", "callback_data": "desk_rules"},
            {"text": "📣 Channel Hub", "url": CHANNEL_INVITE},
        ],
        [
            {"text": "📈 Telemetry", "callback_data": "desk_stats"},
            {"text": "❓ Help", "callback_data": "desk_help"},
        ],
    ]
    if is_admin(uid):
        rows.append([{"text": "🛠️ Admin Control Room", "callback_data": "admin_home"}])
    return {"inline_keyboard": rows}


def admin_keyboard():
    return {
        "inline_keyboard": [
            [
                {"text": "🔥 Post Live Emoji Alert", "callback_data": "admin_post_emoji"},
                {"text": "✍️ Custom Channel Post", "callback_data": "admin_custom_post"},
            ],
            [
                {"text": "📢 Broadcast Users", "callback_data": "admin_broadcast"},
                {"text": "⏳ Pending Queue", "callback_data": "admin_pending"},
            ],
            [
                {"text": "🔎 Test Channel Access", "callback_data": "admin_check_channel"},
                {"text": "📋 Recent Logs", "callback_data": "admin_logs"},
            ],
            [{"text": "⬅️ Main Menu", "callback_data": "desk_home"}],
        ]
    }


def send_msg(chat_id, text: str, reply_markup=None, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_call("sendMessage", payload)


def edit_msg(chat_id, message_id, text: str, reply_markup=None, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_call("editMessageText", payload)


def answer_cb(cb_id: str, text: str = "", show_alert: bool = False):
    return tg_call(
        "answerCallbackQuery",
        {"callback_query_id": cb_id, "text": text, "show_alert": show_alert},
    )


def build_live_emoji_caption(custom_note: str = ""):
    base = (
        f"🔥 <b>{BRAND_NAME} — LIVE RADAR</b> 🔥\n"
        "⚡ <i>Fresh Desk Broadcast • Discipline First</i>\n\n"
        "🧭 Structure: <b>Clean Price Action &amp; Session Flow</b>\n"
        "🛡️ Risk Guard: <b>Max 2% Per Entry • Hard Stop</b>\n"
        "🕒 Timing: <b>PKT Active Window</b>\n\n"
    )
    if custom_note:
        base += f"📝 <b>Note:</b> {custom_note}\n\n"
    base += "👇 <b>Register &amp; Verify Inside Bot</b>"
    return base


def get_channel_chat_target():
    if not CHANNEL_ID:
        return None
    if CHANNEL_ID.startswith("http://") or CHANNEL_ID.startswith("https://"):
        return None
    return CHANNEL_ID


def send_channel_post(text: str):
    target = get_channel_chat_target()
    if not target:
        return (
            False,
            "<code>CHANNEL_ID</code> mein invite link nahi, numeric <code>-100...</code> ID ya <code>@channelusername</code> hona chahiye.",
        )
    markup = {
        "inline_keyboard": [
            [{"text": "🌐 Open Partner Access", "url": AFFILIATE_URL}],
            [{"text": "📣 Channel Invite", "url": CHANNEL_INVITE}],
        ]
    }
    res = tg_call(
        "sendMessage",
        {
            "chat_id": target,
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": markup,
        },
    )
    if res.get("ok"):
        STATE["stats"]["channel_posts"] += 1
        log_event(f"Channel post sent to {target}")
        return True, f"Channel (<code>{target}</code>) par live post publish ho gayi."
    err = res.get("description") or res.get("error") or "Unknown Telegram error"
    log_event(f"Channel post failed: {err}")
    return False, f"Channel post fail: <code>{err}</code>"


def check_channel_access():
    target = get_channel_chat_target()
    if not target:
        return False, "Invite link detected. Bot ko channel admin banao aur Vercel <code>CHANNEL_ID</code> mein <code>-100...</code> ID set karo."
    chat_res = tg_call("getChat", {"chat_id": target})
    if not chat_res.get("ok"):
        return False, f"getChat failed: <code>{chat_res.get('description') or chat_res.get('error')}</code>"
    title = chat_res.get("result", {}).get("title", "Channel")
    me_res = tg_call("getMe", {})
    bot_id = me_res.get("result", {}).get("id")
    if bot_id:
        mem = tg_call("getChatMember", {"chat_id": target, "user_id": bot_id})
        status = mem.get("result", {}).get("status", "unknown")
        return True, f"Connected to <b>{title}</b> (<code>{target}</code>) • Bot role: <b>{status}</b>"
    return True, f"Connected to <b>{title}</b> (<code>{target}</code>)"


def send_partner_card(chat_id):
    text = (
        "🔗 <b>Official Partner Access</b>\n"
        "Naya trading account neeche wale button se create karo, phir <b>Verify ID</b> dabao:\n\n"
        f"<code>{AFFILIATE_URL}</code>"
    )
    markup = {
        "inline_keyboard": [
            [{"text": "🚀 Register Via Partner Link", "url": AFFILIATE_URL}],
            [{"text": "✅ Submit Trader ID", "callback_data": "desk_verify"}],
            [{"text": "⬅️ Back to Menu", "callback_data": "desk_home"}],
        ]
    }
    return send_msg(chat_id, text, reply_markup=markup)


def handle_callback(cb: dict):
    STATE["stats"]["callbacks"] += 1
    cb_id = cb["id"]
    data = cb.get("data", "")
    msg = cb.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    msg_id = msg.get("message_id")
    from_obj = cb.get("from", {})
    uid = ensure_user(from_obj)

    if data == "desk_home":
        answer_cb(cb_id)
        edit_msg(
            chat_id,
            msg_id,
            f"⚡ <b>{BRAND_NAME} — CONTROL DESK</b>\nApna action select karo:",
            reply_markup=main_menu_keyboard(uid),
        )
        return

    if data == "desk_signals":
        answer_cb(cb_id, "Session brief loaded")
        text = (
            "📊 <b>Session Brief</b>\n"
            "• Focus: Clean liquidity &amp; candle confirmation\n"
            "• Risk Rule: 1–2% max per position\n"
            "• Discipline: 2 losses = session pause\n"
            "• Access: Verified partner ID required for VIP alerts"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_affiliate":
        answer_cb(cb_id, "Partner link ready")
        send_partner_card(chat_id)
        return

    if data == "desk_verify":
        STATE["awaiting_id"].add(uid)
        answer_cb(cb_id, "Enter numeric ID")
        send_msg(
            chat_id,
            "✅ <b>Trader ID Verification</b>\n"
            "Apna numeric Trading ID is chat mein bhej do (sirf digits, kam az kam 5 numbers).",
        )
        return

    if data == "desk_status":
        u = STATE["users"].get(uid, {})
        answer_cb(cb_id)
        text = (
            "🪪 <b>Your Desk Status</b>\n"
            f"• Telegram ID: <code>{uid}</code>\n"
            f"• Trader ID: <code>{u.get('trader_id') or 'Not submitted'}</code>\n"
            f"• Status: <b>{u.get('status', 'none').upper()}</b>"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_rules":
        answer_cb(cb_id)
        text = (
            "📜 <b>Desk Rules</b>\n"
            "1. Partner link se account register karo\n"
            "2. Apna numeric ID verify karwao\n"
            "3. Over-trading aur revenge entries se bachein"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_stats":
        st = STATE["stats"]
        verified_count = sum(1 for v in STATE["users"].values() if v.get("status") == "verified")
        pending_count = sum(1 for v in STATE["users"].values() if v.get("status") == "pending")
        answer_cb(cb_id)
        text = (
            "📈 <b>Live Telemetry</b>\n"
            f"• Total Users: <b>{len(STATE['users'])}</b>\n"
            f"• Verified: <b>{verified_count}</b>\n"
            f"• Pending: <b>{pending_count}</b>\n"
            f"• Starts: <b>{st['starts']}</b>\n"
            f"• Channel Posts: <b>{st['channel_posts']}</b>"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_help":
        answer_cb(cb_id)
        text = (
            "❓ <b>How It Works</b>\n"
            "1. <b>Partner Link</b> se join karo\n"
            "2. <b>Verify ID</b> mein apna numeric ID bhejo\n"
            "3. Admin approval ke baad <b>My Status</b> mein VERIFIED show hoga"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    # Admin callbacks
    if data.startswith("admin_"):
        if not is_admin(uid):
            answer_cb(cb_id, "Admin only", show_alert=True)
            return

        if data == "admin_home":
            answer_cb(cb_id)
            edit_msg(
                chat_id,
                msg_id,
                "🛠️ <b>Admin Control Room</b>\nChannel, broadcasts aur verifications manage karo:",
                reply_markup=admin_keyboard(),
            )
            return

        if data == "admin_post_emoji":
            ok, info = send_channel_post(build_live_emoji_caption())
            answer_cb(cb_id, "Published!" if ok else "Failed", show_alert=not ok)
            send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
            return

        if data == "admin_custom_post":
            STATE["awaiting_custom_post"].add(uid)
            answer_cb(cb_id)
            send_msg(chat_id, "✍️ Channel ke liye custom text bhejo (HTML supported):")
            return

        if data == "admin_broadcast":
            STATE["awaiting_broadcast"].add(uid)
            answer_cb(cb_id)
            send_msg(chat_id, "📢 Sab users ko bhejne wala message likho:")
            return

        if data == "admin_pending":
            answer_cb(cb_id)
            pending = [(k, v) for k, v in STATE["users"].items() if v.get("status") == "pending"]
            if not pending:
                send_msg(chat_id, "📭 Koi pending verification nahi hai.", reply_markup=admin_keyboard())
                return
            for target_uid, info in pending[:10]:
                kb = {
                    "inline_keyboard": [
                        [
                            {"text": "✅ Approve", "callback_data": f"approve_{target_uid}"},
                            {"text": "❌ Reject", "callback_data": f"reject_{target_uid}"},
                        ]
                    ]
                }
                send_msg(
                    chat_id,
                    f"⏳ User <code>{target_uid}</code> (@{info.get('username') or 'none'})\nTrader ID: <code>{info.get('trader_id')}</code>",
                    reply_markup=kb,
                )
            return

        if data == "admin_check_channel":
            ok, info = check_channel_access()
            answer_cb(cb_id, "OK" if ok else "Check", show_alert=not ok)
            send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
            return

        if data == "admin_logs":
            answer_cb(cb_id)
            logs = "\n".join(STATE["recent_logs"]) if STATE["recent_logs"] else "No logs yet."
            send_msg(chat_id, f"📋 <b>Recent Logs</b>\n<pre>{logs}</pre>", reply_markup=admin_keyboard())
            return

    if data.startswith("approve_") or data.startswith("reject_"):
        if not is_admin(uid):
            answer_cb(cb_id, "Admin only", show_alert=True)
            return
        action, target_uid = data.split("_", 1)
        user_rec = STATE["users"].get(target_uid)
        if not user_rec:
            answer_cb(cb_id, "User not found", show_alert=True)
            return
        if action == "approve":
            user_rec["status"] = "verified"
            STATE["stats"]["verifications_approved"] += 1
            send_msg(target_uid, f"🎉 Mubarak! Tumhari Trader ID <code>{user_rec.get('trader_id')}</code> verify ho gayi hai.")
            answer_cb(cb_id, "Approved")
            edit_msg(chat_id, msg_id, f"✅ Approved <code>{target_uid}</code> (ID: <code>{user_rec.get('trader_id')}</code>)")
        else:
            user_rec["status"] = "rejected"
            send_msg(target_uid, "⚠️ Tumhari Trader ID verification reject hui. Dobara partner link check kar ke /verify bhejo.")
            answer_cb(cb_id, "Rejected")
            edit_msg(chat_id, msg_id, f"❌ Rejected <code>{target_uid}</code>")
        return


def handle_message(msg: dict):
    chat_id = msg["chat"]["id"]
    from_obj = msg.get("from", {})
    uid = ensure_user(from_obj)
    text = (msg.get("text") or "").strip()

    # Admin states
    if is_admin(uid) and uid in STATE["awaiting_custom_post"]:
        STATE["awaiting_custom_post"].discard(uid)
        ok, info = send_channel_post(build_live_emoji_caption(text))
        send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
        return

    if is_admin(uid) and uid in STATE["awaiting_broadcast"]:
        STATE["awaiting_broadcast"].discard(uid)
        sent = 0
        for target_uid in list(STATE["users"].keys()):
            res = send_msg(target_uid, f"📢 <b>Desk Announcement</b>\n\n{text}")
            if res.get("ok"):
                sent += 1
        STATE["stats"]["broadcasts"] += 1
        log_event(f"Broadcast sent to {sent} users")
        send_msg(chat_id, f"✅ Broadcast complete: <b>{sent}</b> users ko deliver hua.", reply_markup=admin_keyboard())
        return

    # Commands
    if text in ("/start", "/menu"):
        STATE["stats"]["starts"] += 1
        log_event(f"/start by {uid}")
        greeting = (
            f"⚡ <b>{BRAND_NAME}</b>\n"
            "Welcome bhai — clean desk workflow active hai.\n\n"
            "• Partner link se account banao\n"
            "• Trader ID verify karwao\n"
            "• Approval ke baad session alerts lo"
        )
        send_msg(chat_id, greeting, reply_markup=main_menu_keyboard(uid))
        return

    if text == "/verify":
        STATE["awaiting_id"].add(uid)
        send_msg(chat_id, "✅ Apna numeric Trading ID bhejo (sirf numbers).")
        return

    if text == "/status":
        u = STATE["users"].get(uid, {})
        send_msg(
            chat_id,
            f"🪪 Status: <b>{u.get('status', 'none').upper()}</b> | ID: <code>{u.get('trader_id') or 'none'}</code>",
            reply_markup=main_menu_keyboard(uid),
        )
        return

    if text.startswith("/post"):
        if not is_admin(uid):
            send_msg(chat_id, "⛔ Sirf Admin yeh command chala sakta hai.")
            return
        custom = text[5:].strip()
        ok, info = send_channel_post(build_live_emoji_caption(custom))
        send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
        return

    # User awaiting Trader ID
    if uid in STATE["awaiting_id"]:
        if text.isdigit() and len(text) >= 5:
            STATE["awaiting_id"].discard(uid)
            STATE["users"][uid]["trader_id"] = text
            STATE["users"][uid]["status"] = "pending"
            STATE["stats"]["verifications_submitted"] += 1
            log_event(f"User {uid} submitted ID {text}")
            send_msg(
                chat_id,
                f"⏳ ID <code>{text}</code> pending review mein chali gayi. Admin approve karte hi notify milega.",
                reply_markup=main_menu_keyboard(uid),
            )
            if ADMIN_ID:
                kb = {
                    "inline_keyboard": [
                        [
                            {"text": "✅ Approve", "callback_data": f"approve_{uid}"},
                            {"text": "❌ Reject", "callback_data": f"reject_{uid}"},
                        ]
                    ]
                }
                send_msg(
                    ADMIN_ID,
                    f"🆕 <b>Verification Request</b>\nUser: <code>{uid}</code> (@{from_obj.get('username') or 'none'})\nTrader ID: <code>{text}</code>",
                    reply_markup=kb,
                )
        else:
            send_msg(chat_id, "⚠️ Sirf numbers mein Trader ID bhejo (kam az kam 5 digits).")
        return

    send_msg(
        chat_id,
        "Neeche diye gaye buttons use karo ya /start dabao.",
        reply_markup=main_menu_keyboard(uid),
    )


def process_update(update: dict):
    if "callback_query" in update:
        handle_callback(update["callback_query"])
    elif "message" in update:
        handle_message(update["message"])


try:
    from http.server import BaseHTTPRequestHandler

    class handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            body = {
                "ok": True,
                "brand": BRAND_NAME,
                "has_token": bool(BOT_TOKEN),
                "has_admin": bool(ADMIN_ID),
                "channel_configured": bool(CHANNEL_ID),
                "stats": STATE["stats"],
            }
            self.wfile.write(json.dumps(body).encode("utf-8"))

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                update = json.loads(raw.decode("utf-8"))
                process_update(update)
            except Exception as exc:
                log_event(f"POST error: {exc}")
                self.send_response(500)
                self.end_headers()
                self.wfile.write(json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"))
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true}')
except ImportError:
    pass
