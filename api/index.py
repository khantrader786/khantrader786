import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

# =====================================================================
# 1. CONFIGURATION (Env first, verified defaults as fallback)
# =====================================================================
DEFAULT_BOT_TOKEN = "9213504257:AAFVVseTWRMcw9z_LVuHczP93PMm2bpxLL4"
DEFAULT_ADMIN_ID = "8585845907"
DEFAULT_CHANNEL_ID = "-1002731802095"
DEFAULT_INVITE_URL = "https://t.me/+a8mLX6BHJ0BmMGY8"

BOT_TOKEN = (os.environ.get("BOT_TOKEN") or DEFAULT_BOT_TOKEN).strip()
ADMIN_ID = str(os.environ.get("ADMIN_ID") or DEFAULT_ADMIN_ID).strip()
CHANNEL_ID = str(os.environ.get("CHANNEL_ID") or DEFAULT_CHANNEL_ID).strip()
AFFILIATE_URL = (os.environ.get("AFFILIATE_URL") or DEFAULT_INVITE_URL).strip()
CHANNEL_INVITE = (os.environ.get("CHANNEL_INVITE") or DEFAULT_INVITE_URL).strip()
BRAND_NAME = (os.environ.get("BRAND_NAME") or "HK TRADER OFFICIAL").strip()
BROKER_NAME = (os.environ.get("BROKER_NAME") or "Partner Desk").strip()
SUPPORT_HANDLE = (os.environ.get("SUPPORT_HANDLE") or "@PPRO_PROMOTER").strip()

API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"

# Optional Telegram custom animated emoji IDs (set via env JSON if your channel/bot has them)
# Example env: CUSTOM_EMOJI_MAP='{"fire":"5368324170671202286","bolt":"5368324170671202286"}'
try:
    CUSTOM_EMOJI_MAP = json.loads(os.environ.get("CUSTOM_EMOJI_MAP") or "{}")
    if not isinstance(CUSTOM_EMOJI_MAP, dict):
        CUSTOM_EMOJI_MAP = {}
except Exception:
    CUSTOM_EMOJI_MAP = {}

# =====================================================================
# 2. IN-MEMORY RUNTIME STATE (Serverless warm-container state)
# =====================================================================
STATE = {
    "users": {},  # uid -> dict
    "pending_action": {},  # uid -> {"mode": str, "target_uid": str | None}
    "stats": {
        "starts": 0,
        "callbacks": 0,
        "verifications_submitted": 0,
        "verifications_approved": 0,
        "verifications_rejected": 0,
        "channel_posts": 0,
        "photo_posts": 0,
        "broadcasts": 0,
        "errors": 0,
    },
    "recent_logs": [],
}


def now_utc() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())


def log_event(text: str):
    entry = f"[{now_utc()}] {text}"
    STATE["recent_logs"].append(entry)
    STATE["recent_logs"] = STATE["recent_logs"][-40:]


def is_admin(uid) -> bool:
    return bool(ADMIN_ID) and str(uid).strip() == ADMIN_ID


def escape_html(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def emoji_tag(key: str, fallback: str) -> str:
    eid = str(CUSTOM_EMOJI_MAP.get(key, "")).strip()
    if eid.isdigit():
        return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>'
    return fallback


# =====================================================================
# 3. TELEGRAM API CLIENT
# =====================================================================
def tg_call(method: str, payload: dict):
    if not BOT_TOKEN or ":" not in BOT_TOKEN:
        STATE["stats"]["errors"] += 1
        return {"ok": False, "error": "Invalid BOT_TOKEN"}
    raw = json.dumps(payload).encode("utf-8")
    req = Request(
        f"{API_BASE}/{method}",
        data=raw,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if not data.get("ok"):
                STATE["stats"]["errors"] += 1
            return data
    except (HTTPError, URLError, Exception) as exc:
        STATE["stats"]["errors"] += 1
        log_event(f"tg_call({method}) failed: {exc}")
        return {"ok": False, "error": str(exc)}


def send_msg(chat_id, text: str, reply_markup=None, parse_mode="HTML", disable_preview=True):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": disable_preview,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_call("sendMessage", payload)


def send_photo(chat_id, photo_url: str, caption: str, reply_markup=None, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "photo": photo_url,
        "caption": caption,
        "parse_mode": parse_mode,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_call("sendPhoto", payload)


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
    res = tg_call("editMessageText", payload)
    if not res.get("ok") and "message is not modified" in str(res.get("description", "")).lower():
        return {"ok": True, "not_modified": True}
    return res


def answer_cb(cb_id: str, text: str = "", show_alert: bool = False):
    return tg_call(
        "answerCallbackQuery",
        {
            "callback_query_id": cb_id,
            "text": text[:195],
            "show_alert": show_alert,
        },
    )


# =====================================================================
# 4. USER & STATE HELPERS
# =====================================================================
def ensure_user(from_obj: dict) -> str:
    uid = str(from_obj.get("id", "")).strip()
    if not uid:
        return ""
    full_name = (
        f"{from_obj.get('first_name', '')} {from_obj.get('last_name', '')}".strip()
        or "Trader"
    )
    username = from_obj.get("username", "")
    if uid not in STATE["users"]:
        STATE["users"][uid] = {
            "username": username,
            "name": full_name,
            "trader_id": None,
            "status": "none",  # none | pending | verified | rejected
            "joined_at": now_utc(),
            "updated_at": now_utc(),
            "submissions": 0,
        }
    else:
        rec = STATE["users"][uid]
        rec["name"] = full_name
        if username:
            rec["username"] = username
        rec["updated_at"] = now_utc()
    return uid


def clear_pending(uid: str):
    STATE["pending_action"].pop(uid, None)


def set_pending(uid: str, mode: str, target_uid: str = None):
    STATE["pending_action"][uid] = {"mode": mode, "target_uid": target_uid}


# =====================================================================
# 5. KEYBOARDS (UNIQUE HK TRADER OFFICIAL INTERFACE)
# =====================================================================
def main_menu_keyboard(uid: str):
    rows = [
        [
            {"text": "📡 Live Desk Brief", "callback_data": "desk_signals"},
            {"text": "🔗 Partner Access", "callback_data": "desk_affiliate"},
        ],
        [
            {"text": "🪪 Verify Trader ID", "callback_data": "desk_verify"},
            {"text": "📌 My Clearance", "callback_data": "desk_status"},
        ],
        [
            {"text": "🛡️ Risk Protocol", "callback_data": "desk_rules"},
            {"text": "📣 Channel Hub", "url": CHANNEL_INVITE},
        ],
        [
            {"text": "📊 Telemetry", "callback_data": "desk_stats"},
            {"text": "🧭 Setup Guide", "callback_data": "desk_help"},
        ],
    ]
    if is_admin(uid):
        rows.append([{"text": "⚙️ Admin Control Room", "callback_data": "admin_home"}])
    return {"inline_keyboard": rows}


def admin_keyboard():
    return {
        "inline_keyboard": [
            [
                {"text": "🔥 Live Emoji Alert", "callback_data": "admin_post_emoji"},
                {"text": "✍️ Custom Channel Post", "callback_data": "admin_custom_post"},
            ],
            [
                {"text": "🖼️ Banner + Post", "callback_data": "admin_photo_post"},
                {"text": "📢 Broadcast Users", "callback_data": "admin_broadcast"},
            ],
            [
                {"text": "⏳ Pending Queue", "callback_data": "admin_pending"},
                {"text": "👥 Users List", "callback_data": "admin_users"},
            ],
            [
                {"text": "🔎 Channel Check", "callback_data": "admin_check_channel"},
                {"text": "🌐 Webhook Info", "callback_data": "admin_webhook_info"},
            ],
            [
                {"text": "🧾 Runtime Logs", "callback_data": "admin_logs"},
                {"text": "⬅️ Main Menu", "callback_data": "desk_home"},
            ],
        ]
    }


def channel_cta_keyboard():
    buttons = []
    if AFFILIATE_URL.startswith("http"):
        buttons.append([{"text": f"🚀 Join {BROKER_NAME}", "url": AFFILIATE_URL}])
    if CHANNEL_INVITE.startswith("http"):
        buttons.append([{"text": "📣 Official Channel", "url": CHANNEL_INVITE}])
    return {"inline_keyboard": buttons} if buttons else None


# =====================================================================
# 6. LIVE EMOJI / CHANNEL POST BUILDERS
# =====================================================================
def build_live_emoji_post(custom_note: str = "", style: str = "radar") -> str:
    fire = emoji_tag("fire", "🔥")
    bolt = emoji_tag("bolt", "⚡")
    target = emoji_tag("target", "🎯")
    shield = emoji_tag("shield", "🛡️")
    clock = emoji_tag("clock", "🕒")

    if style == "session":
        header = f"{bolt} <b>{escape_html(BRAND_NAME)} — SESSION OPEN</b> {bolt}"
        body = (
            f"{target} Focus: <b>Structure &amp; Liquidity Sweeps</b>\n"
            f"{shield} Cap: <b>Max 2% / Position • Hard Stop</b>\n"
            f"{clock} Zone: <b>PKT Active Desk</b>\n"
        )
    else:
        header = f"{fire} <b>{escape_html(BRAND_NAME)} — LIVE RADAR</b> {fire}"
        body = (
            f"{target} Mode: <b>Clean Price Action &amp; Confirmation</b>\n"
            f"{shield} Guard: <b>2 Consecutive Losses = Pause</b>\n"
            f"{clock} Window: <b>PKT Verified Session</b>\n"
        )

    note_block = f"\n📝 <b>Desk Note:</b> {escape_html(custom_note)}\n" if custom_note else "\n"
    return (
        f"{header}\n"
        f"<i>Independent Desk Dispatch • Discipline First</i>\n\n"
        f"{body}"
        f"{note_block}"
        f"\n👇 <b>Open Partner Desk &amp; Verify Trader ID</b>"
    )


def resolve_channel_target():
    val = (CHANNEL_ID or "").strip()
    if not val:
        return None
    if val.startswith("http://") or val.startswith("https://"):
        return None
    if re.fullmatch(r"-100\d{6,}", val) or val.startswith("@"):
        return val
    return None


def publish_channel_message(text: str, photo_url: str = ""):
    target = resolve_channel_target()
    if not target:
        return (
            False,
            "Invalid <code>CHANNEL_ID</code>. Set numeric <code>-1002731802095</code> or <code>@username</code> in Vercel Env.",
        )
    markup = channel_cta_keyboard()
    if photo_url:
        res = send_photo(target, photo_url, text, reply_markup=markup)
        if res.get("ok"):
            STATE["stats"]["photo_posts"] += 1
            STATE["stats"]["channel_posts"] += 1
            log_event(f"Photo post published to {target}")
            return True, f"Banner post live on <code>{target}</code>."
    else:
        res = send_msg(target, text, reply_markup=markup)
        if res.get("ok"):
            STATE["stats"]["channel_posts"] += 1
            log_event(f"Text post published to {target}")
            return True, f"Live emoji post published on <code>{target}</code>."

    err = escape_html(str(res.get("description") or res.get("error") or "Unknown error"))
    log_event(f"Channel publish failed: {err}")
    return False, f"Publish failed: <code>{err}</code>"


def inspect_channel():
    target = resolve_channel_target()
    if not target:
        return False, "Set <code>CHANNEL_ID</code> to <code>-1002731802095</code> (not invite link)."
    chat = tg_call("getChat", {"chat_id": target})
    if not chat.get("ok"):
        err = escape_html(str(chat.get("description") or chat.get("error")))
        return False, f"getChat failed: <code>{err}</code>"
    title = escape_html(chat.get("result", {}).get("title", "Channel"))
    me = tg_call("getMe", {})
    bot_id = me.get("result", {}).get("id")
    role = "unknown"
    if bot_id:
        mem = tg_call("getChatMember", {"chat_id": target, "user_id": bot_id})
        role = mem.get("result", {}).get("status", "unknown")
    return True, f"Channel: <b>{title}</b> (<code>{target}</code>)\nBot Status: <b>{escape_html(role)}</b>"


# =====================================================================
# 7. CALLBACK HANDLER
# =====================================================================
def handle_callback(cb: dict):
    STATE["stats"]["callbacks"] += 1
    cb_id = cb.get("id", "")
    data = cb.get("data", "")
    msg = cb.get("message", {})
    chat_id = msg.get("chat", {}).get("id")
    msg_id = msg.get("message_id")
    uid = ensure_user(cb.get("from", {}))
    if not uid or not chat_id:
        return

    if data == "desk_home":
        clear_pending(uid)
        answer_cb(cb_id)
        edit_msg(
            chat_id,
            msg_id,
            f"⚡ <b>{escape_html(BRAND_NAME)}</b>\nSelect an action from your control desk:",
            reply_markup=main_menu_keyboard(uid),
        )
        return

    if data == "desk_signals":
        answer_cb(cb_id, "Desk brief updated")
        text = (
            "📡 <b>Live Desk Brief</b>\n"
            "• Pairs: Clean liquidity &amp; candle confirmation\n"
            "• Entry: Wait for close + spread check\n"
            "• Guard: Max 2% risk, no revenge trades\n"
            "• Access: Verified Trader ID required for VIP"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_affiliate":
        answer_cb(cb_id, "Partner access ready")
        markup = {
            "inline_keyboard": [
                [{"text": f"🚀 Open {BROKER_NAME}", "url": AFFILIATE_URL}],
                [{"text": "🪪 Submit Trader ID", "callback_data": "desk_verify"}],
                [{"text": "⬅️ Back", "callback_data": "desk_home"}],
            ]
        }
        send_msg(
            chat_id,
            "🔗 <b>Official Partner Access</b>\n"
            "Create your account via the button below, then submit your numeric ID:\n"
            f"<code>{escape_html(AFFILIATE_URL)}</code>",
            reply_markup=markup,
        )
        return

    if data == "desk_verify":
        set_pending(uid, "await_trader_id")
        answer_cb(cb_id, "Send numeric ID")
        send_msg(
            chat_id,
            "🪪 <b>Trader ID Verification</b>\n"
            "Send your numeric trading ID now (digits only, 5–20 chars).\n"
            "Type <code>/cancel</code> to abort.",
        )
        return

    if data == "desk_status":
        u = STATE["users"].get(uid, {})
        answer_cb(cb_id)
        text = (
            "📌 <b>Your Clearance Status</b>\n"
            f"• User ID: <code>{uid}</code>\n"
            f"• Trader ID: <code>{escape_html(u.get('trader_id') or 'Not submitted')}</code>\n"
            f"• Status: <b>{escape_html((u.get('status') or 'none').upper())}</b>\n"
            f"• Support: {escape_html(SUPPORT_HANDLE)}"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_rules":
        answer_cb(cb_id)
        text = (
            "🛡️ <b>Risk Protocol</b>\n"
            "1. Register using the official partner link\n"
            "2. Verify your numeric Trader ID\n"
            "3. Respect daily loss limits &amp; session hours"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_stats":
        st = STATE["stats"]
        users = STATE["users"].values()
        verified = sum(1 for x in users if x.get("status") == "verified")
        pending = sum(1 for x in users if x.get("status") == "pending")
        answer_cb(cb_id)
        text = (
            "📊 <b>Desk Telemetry</b>\n"
            f"• Tracked Users: <b>{len(STATE['users'])}</b>\n"
            f"• Verified: <b>{verified}</b> | Pending: <b>{pending}</b>\n"
            f"• /start Hits: <b>{st['starts']}</b>\n"
            f"• Channel Posts: <b>{st['channel_posts']}</b>\n"
            f"• Broadcasts: <b>{st['broadcasts']}</b>"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    if data == "desk_help":
        answer_cb(cb_id)
        text = (
            "🧭 <b>Setup Guide</b>\n"
            "1. Tap <b>Partner Access</b> and create account\n"
            "2. Tap <b>Verify Trader ID</b> and send digits\n"
            "3. Wait for Admin approval, then check <b>My Clearance</b>"
        )
        edit_msg(chat_id, msg_id, text, reply_markup=main_menu_keyboard(uid))
        return

    # Admin actions
    if not is_admin(uid):
        answer_cb(cb_id, "Admin access only", show_alert=True)
        return

    if data == "admin_home":
        clear_pending(uid)
        answer_cb(cb_id)
        edit_msg(
            chat_id,
            msg_id,
            f"⚙️ <b>{escape_html(BRAND_NAME)} — ADMIN CONTROL ROOM</b>\n"
            f"Channel: <code>{escape_html(CHANNEL_ID)}</code>",
            reply_markup=admin_keyboard(),
        )
        return

    if data == "admin_post_emoji":
        ok, info = publish_channel_message(build_live_emoji_post(style="radar"))
        answer_cb(cb_id, "Published!" if ok else "Failed", show_alert=not ok)
        send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
        return

    if data == "admin_custom_post":
        set_pending(uid, "await_channel_text")
        answer_cb(cb_id)
        send_msg(chat_id, "✍️ Send custom text for the channel (or <code>/cancel</code>):")
        return

    if data == "admin_photo_post":
        set_pending(uid, "await_photo_url")
        answer_cb(cb_id)
        send_msg(chat_id, "🖼️ Send direct image HTTPS URL for the channel banner (or <code>/cancel</code>):")
        return

    if data == "admin_broadcast":
        set_pending(uid, "await_broadcast")
        answer_cb(cb_id)
        send_msg(chat_id, "📢 Send broadcast message for all tracked users (or <code>/cancel</code>):")
        return

    if data == "admin_pending":
        answer_cb(cb_id)
        pending_items = [(k, v) for k, v in STATE["users"].items() if v.get("status") == "pending"]
        if not pending_items:
            send_msg(chat_id, "📭 No pending verifications.", reply_markup=admin_keyboard())
            return
        for target_uid, info in pending_items[:10]:
            kb = {
                "inline_keyboard": [
                    [
                        {"text": "✅ Approve", "callback_data": f"ver_approve_{target_uid}"},
                        {"text": "❌ Reject", "callback_data": f"ver_reject_{target_uid}"},
                    ],
                    [{"text": "✉️ Direct DM", "callback_data": f"ver_dm_{target_uid}"}],
                ]
            }
            send_msg(
                chat_id,
                f"⏳ <b>Pending Verification</b>\n"
                f"User: <code>{target_uid}</code> (@{escape_html(info.get('username') or 'none')})\n"
                f"Trader ID: <code>{escape_html(str(info.get('trader_id')))}</code>",
                reply_markup=kb,
            )
        return

    if data == "admin_users":
        answer_cb(cb_id)
        if not STATE["users"]:
            send_msg(chat_id, "No users recorded yet.", reply_markup=admin_keyboard())
            return
        lines = []
        for k, v in list(STATE["users"].items())[-15:]:
            lines.append(
                f"• <code>{k}</code> | {escape_html(v.get('status', 'none'))} | ID: <code>{escape_html(str(v.get('trader_id') or '-'))}</code>"
            )
        send_msg(chat_id, "👥 <b>Recent Users</b>\n" + "\n".join(lines), reply_markup=admin_keyboard())
        return

    if data == "admin_check_channel":
        ok, info = inspect_channel()
        answer_cb(cb_id, "OK" if ok else "Check", show_alert=not ok)
        send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
        return

    if data == "admin_webhook_info":
        info_res = tg_call("getWebhookInfo", {})
        answer_cb(cb_id)
        res = info_res.get("result", {})
        text = (
            "🌐 <b>Webhook Status</b>\n"
            f"• URL: <code>{escape_html(res.get('url') or 'NOT SET')}</code>\n"
            f"• Pending: <b>{res.get('pending_update_count', 0)}</b>\n"
            f"• Last Error: <code>{escape_html(res.get('last_error_message') or 'None')}</code>"
        )
        send_msg(chat_id, text, reply_markup=admin_keyboard())
        return

    if data == "admin_logs":
        answer_cb(cb_id)
        logs = "\n".join(STATE["recent_logs"]) if STATE["recent_logs"] else "No logs yet."
        send_msg(chat_id, f"🧾 <b>Runtime Logs</b>\n<pre>{escape_html(logs[-3500:])}</pre>", reply_markup=admin_keyboard())
        return

    if data.startswith("ver_approve_") or data.startswith("ver_reject_") or data.startswith("ver_dm_"):
        parts = data.split("_", 2)
        action, target_uid = parts[1], parts[2]
        rec = STATE["users"].get(target_uid)
        if not rec:
            answer_cb(cb_id, "User not found", show_alert=True)
            return
        if action == "approve":
            rec["status"] = "verified"
            STATE["stats"]["verifications_approved"] += 1
            send_msg(target_uid, f"🎉 Verified! Your Trader ID <code>{escape_html(str(rec.get('trader_id')))}</code> is approved.")
            answer_cb(cb_id, "Approved")
            edit_msg(chat_id, msg_id, f"✅ Approved <code>{target_uid}</code> (ID: <code>{escape_html(str(rec.get('trader_id')))}</code>)")
        elif action == "reject":
            rec["status"] = "rejected"
            STATE["stats"]["verifications_rejected"] += 1
            send_msg(target_uid, "⚠️ Verification rejected. Check partner link and resubmit via /verify.")
            answer_cb(cb_id, "Rejected")
            edit_msg(chat_id, msg_id, f"❌ Rejected <code>{target_uid}</code>")
        elif action == "dm":
            set_pending(uid, "await_dm", target_uid=target_uid)
            answer_cb(cb_id)
            send_msg(chat_id, f"✉️ Send message to DM user <code>{target_uid}</code> (or <code>/cancel</code>):")


# =====================================================================
# 8. MESSAGE HANDLER
# =====================================================================
def handle_message(msg: dict):
    chat = msg.get("chat", {})
    chat_id = chat.get("id")
    uid = ensure_user(msg.get("from", {}))
    if not uid or not chat_id:
        return
    text = (msg.get("text") or "").strip()

    if text == "/cancel":
        clear_pending(uid)
        send_msg(chat_id, "❎ Action cancelled.", reply_markup=main_menu_keyboard(uid))
        return

    pending = STATE["pending_action"].get(uid)
    if pending:
        mode = pending.get("mode")
        if mode == "await_trader_id":
            if re.fullmatch(r"\d{5,20}", text):
                clear_pending(uid)
                rec = STATE["users"][uid]
                rec["trader_id"] = text
                rec["status"] = "pending"
                rec["submissions"] = int(rec.get("submissions", 0)) + 1
                STATE["stats"]["verifications_submitted"] += 1
                log_event(f"Verification submitted by {uid}: {text}")
                send_msg(
                    chat_id,
                    f"⏳ Trader ID <code>{escape_html(text)}</code> queued for review.",
                    reply_markup=main_menu_keyboard(uid),
                )
                kb = {
                    "inline_keyboard": [
                        [
                            {"text": "✅ Approve", "callback_data": f"ver_approve_{uid}"},
                            {"text": "❌ Reject", "callback_data": f"ver_reject_{uid}"},
                        ],
                        [{"text": "✉️ Direct DM", "callback_data": f"ver_dm_{uid}"}],
                    ]
                }
                send_msg(
                    ADMIN_ID,
                    f"🆕 <b>Verification Request</b>\n"
                    f"User: <code>{uid}</code> (@{escape_html(rec.get('username') or 'none')})\n"
                    f"Trader ID: <code>{escape_html(text)}</code>",
                    reply_markup=kb,
                )
            else:
                send_msg(chat_id, "⚠️ Enter digits only (5–20 characters) or /cancel.")
            return

        if is_admin(uid):
            if mode == "await_channel_text":
                clear_pending(uid)
                ok, info = publish_channel_message(build_live_emoji_post(custom_note=text, style="session"))
                send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
                return
            if mode == "await_photo_url":
                clear_pending(uid)
                if not (text.startswith("https://") or text.startswith("http://")):
                    send_msg(chat_id, "⚠️ Send a valid http/https image URL.", reply_markup=admin_keyboard())
                    return
                ok, info = publish_channel_message(build_live_emoji_post(style="radar"), photo_url=text)
                send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
                return
            if mode == "await_broadcast":
                clear_pending(uid)
                delivered = 0
                failed = 0
                for target_uid in list(STATE["users"].keys()):
                    res = send_msg(target_uid, f"📢 <b>{escape_html(BRAND_NAME)}</b>\n\n{escape_html(text)}")
                    if res.get("ok"):
                        delivered += 1
                    else:
                        failed += 1
                    time.sleep(0.05)
                STATE["stats"]["broadcasts"] += 1
                log_event(f"Broadcast: {delivered} ok, {failed} fail")
                send_msg(chat_id, f"📢 Delivered: <b>{delivered}</b> | Failed: <b>{failed}</b>", reply_markup=admin_keyboard())
                return
            if mode == "await_dm":
                target_uid = pending.get("target_uid")
                clear_pending(uid)
                res = send_msg(target_uid, f"✉️ <b>Admin Message</b>\n\n{escape_html(text)}")
                send_msg(chat_id, "✅ DM sent." if res.get("ok") else "⚠️ DM failed.", reply_markup=admin_keyboard())
                return

    # Commands
    if text in ("/start", "/menu"):
        STATE["stats"]["starts"] += 1
        log_event(f"/start by {uid}")
        welcome = (
            f"⚡ <b>{escape_html(BRAND_NAME)}</b>\n"
            "Welcome — your desk control interface is live.\n\n"
            "• Register via partner link\n"
            "• Verify numeric Trader ID\n"
            "• Receive approved session access"
        )
        send_msg(chat_id, welcome, reply_markup=main_menu_keyboard(uid))
        return

    if text == "/verify":
        set_pending(uid, "await_trader_id")
        send_msg(chat_id, "🪪 Send your numeric Trader ID (digits only).")
        return

    if text == "/status":
        u = STATE["users"].get(uid, {})
        send_msg(
            chat_id,
            f"📌 Status: <b>{escape_html((u.get('status') or 'none').upper())}</b> | ID: <code>{escape_html(str(u.get('trader_id') or 'none'))}</code>",
            reply_markup=main_menu_keyboard(uid),
        )
        return

    if text.startswith("/post"):
        if not is_admin(uid):
            send_msg(chat_id, "⛔ Admin only.")
            return
        note = text[5:].strip()
        ok, info = publish_channel_message(build_live_emoji_post(custom_note=note, style="session"))
        send_msg(chat_id, f"{'✅' if ok else '⚠️'} {info}", reply_markup=admin_keyboard())
        return

    if text.startswith("/setwebhook ") and is_admin(uid):
        hook_url = text.split(" ", 1)[1].strip()
        res = tg_call("setWebhook", {"url": hook_url})
        send_msg(chat_id, f"<pre>{escape_html(json.dumps(res, indent=2))}</pre>", reply_markup=admin_keyboard())
        return

    send_msg(chat_id, "Use the control buttons below or send /start.", reply_markup=main_menu_keyboard(uid))


def process_update(update: dict):
    if not isinstance(update, dict):
        return
    if "callback_query" in update:
        handle_callback(update["callback_query"])
    elif "message" in update:
        handle_message(update["message"])
    elif "edited_message" in update:
        handle_message(update["edited_message"])


# =====================================================================
# 9. VERCEL SERVERLESS ENTRYPOINT
# =====================================================================
try:
    from http.server import BaseHTTPRequestHandler

    class handler(BaseHTTPRequestHandler):
        def _json(self, code: int, payload: dict):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            action = (qs.get("action") or ["health"])[0]

            if action == "set_webhook" and qs.get("url"):
                target_url = qs["url"][0]
                res = tg_call("setWebhook", {"url": target_url})
                self._json(200, {"ok": True, "webhook": res})
                return

            self._json(
                200,
                {
                    "ok": True,
                    "brand": BRAND_NAME,
                    "token_configured": bool(BOT_TOKEN and ":" in BOT_TOKEN),
                    "admin_configured": bool(ADMIN_ID),
                    "channel_configured": bool(resolve_channel_target()),
                    "stats": STATE["stats"],
                },
            )

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                update = json.loads(raw.decode("utf-8"))
                process_update(update)
            except Exception as exc:
                STATE["stats"]["errors"] += 1
                log_event(f"POST crash: {exc}")
                self._json(500, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True})
except ImportError:
    pass
