import os
import json
import time
import uuid
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()

DEFAULT_BOT_TOKEN = "9284630006:AAHimtAGIOR9Ge-w88sPNbJVocENd6hEJFE"
DEFAULT_MAIN_ADMIN = 6318555908

DEFAULT_GW_CREATE_URL = "https://source.teamalvi.cyou/api/payment/create"
DEFAULT_GW_VERIFY_URL = "https://source.teamalvi.cyou/api/payment/verify"
DEFAULT_GW_API_KEY = "6K6pDeUmM4emGAbCtnmqxDLcKyUiwxcLE8o0odeVZOqmYntIfz"
DEFAULT_GW_SECRET_KEY = ""
DEFAULT_GW_BRAND_KEY = ""
DEFAULT_SUCCESS_URL = "https://vip-rox-bot.vercel.app"
DEFAULT_CANCEL_URL = "https://vip-rox-bot.vercel.app"
DEFAULT_WEBHOOK_URL = "https://vip-rox-bot.vercel.app/api/webhook"

DEFAULT_KEY_API_URL = ""
DEFAULT_KEY_API_KEY = ""

BOT_TOKEN = os.getenv("BOT_TOKEN", DEFAULT_BOT_TOKEN).strip()
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

BANNER_IMAGE_URL = os.getenv("BANNER_IMAGE_URL", "").strip()

KEY_API_URL = os.getenv("KEY_API_URL", DEFAULT_KEY_API_URL).strip()
KEY_API_KEY = os.getenv("KEY_API_KEY", DEFAULT_KEY_API_KEY).strip()

GW_CREATE_URL = os.getenv("GW_CREATE_URL", DEFAULT_GW_CREATE_URL).strip()
GW_VERIFY_URL = os.getenv("GW_VERIFY_URL", DEFAULT_GW_VERIFY_URL).strip()
GW_API_KEY = os.getenv("GW_API_KEY", DEFAULT_GW_API_KEY).strip()
GW_SECRET_KEY = os.getenv("GW_SECRET_KEY", DEFAULT_GW_SECRET_KEY).strip()
GW_BRAND_KEY = os.getenv("GW_BRAND_KEY", DEFAULT_GW_BRAND_KEY).strip()
SUCCESS_URL = os.getenv("SUCCESS_URL", DEFAULT_SUCCESS_URL).strip()
CANCEL_URL = os.getenv("CANCEL_URL", DEFAULT_CANCEL_URL).strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", DEFAULT_WEBHOOK_URL).strip()

FREE_HOURS = float(os.getenv("FREE_HOURS", "6"))
FREE_MAX_DEVICES = int(os.getenv("FREE_MAX_DEVICES", "1"))
FREE_PREFIX = os.getenv("FREE_PREFIX", "VIPROX-FREE")

PACKAGES = {
    "pkg_1d":  {"title": "24 Hours • 10 Devices",   "amount": 50,   "hours": 24,   "max_devices": 10, "badge": "⚡"},
    "pkg_7d":  {"title": "7 Days • 20 Devices",     "amount": 200,  "hours": 168,  "max_devices": 20, "badge": "💎"},
    "pkg_30d": {"title": "30 Days • 50 Devices",    "amount": 500,  "hours": 720,  "max_devices": 50, "badge": "👑"},
    "pkg_life":{"title": "Lifetime • 100 Devices",  "amount": 1200, "hours": 0,    "max_devices": 100,"badge": "🔮"},
}


def _parse_initial_admins() -> set[int]:
    admins = {DEFAULT_MAIN_ADMIN}
    raw = os.getenv("ADMIN_IDS", "")
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            admins.add(int(part))
    return admins


ADMINS: set[int] = _parse_initial_admins()
ADMIN_AWAITING: dict[int, str] = {}
RUNTIME_CONFIG = {
    "gw_api_key": GW_API_KEY,
}

USER_FREE_CLAIMS: dict[int, float] = {}
PENDING_ORDERS: dict[int, dict] = {}
DELIVERED_TXNS: set[str] = set()


def is_admin(user_id: int | None) -> bool:
    return user_id is not None and int(user_id) in ADMINS


def get_gw_api_key() -> str:
    return (RUNTIME_CONFIG.get("gw_api_key") or GW_API_KEY or "").strip()


def gw_headers() -> dict:
    headers = {
        "Content-Type": "application/json",
        "API-KEY": get_gw_api_key(),
    }
    if GW_SECRET_KEY:
        headers["SECRET-KEY"] = GW_SECRET_KEY
    if GW_BRAND_KEY:
        headers["BRAND-KEY"] = GW_BRAND_KEY
    return headers


def extract_payment_url(data: dict) -> str:
    if not isinstance(data, dict):
        return ""
    for k in ("payment_url", "url", "pay_url", "checkout_url", "paymentLink", "link"):
        val = data.get(k)
        if isinstance(val, str) and val.strip().startswith("http"):
            return val.strip()
    nested = data.get("data")
    if isinstance(nested, dict):
        for k in ("payment_url", "url", "pay_url", "checkout_url", "paymentLink", "link"):
            val = nested.get(k)
            if isinstance(val, str) and val.strip().startswith("http"):
                return val.strip()
    return ""


async def tg_send(chat_id: int, text: str, reply_markup: dict | None = None, photo_url: str = ""):
    async with httpx.AsyncClient(timeout=25) as client:
        if photo_url:
            payload = {
                "chat_id": chat_id,
                "photo": photo_url,
                "caption": text,
                "parse_mode": "HTML",
            }
            if reply_markup:
                payload["reply_markup"] = reply_markup
            resp = await client.post(f"{TG_API}/sendPhoto", json=payload)
            if resp.status_code == 200 and resp.json().get("ok"):
                return

        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        await client.post(f"{TG_API}/sendMessage", json=payload)


async def tg_answer_callback(callback_query_id: str, text: str = "", show_alert: bool = False):
    async with httpx.AsyncClient(timeout=15) as client:
        await client.post(
            f"{TG_API}/answerCallbackQuery",
            json={
                "callback_query_id": callback_query_id,
                "text": text,
                "show_alert": show_alert,
            },
        )


async def generate_mod_key(hours: float, max_devices: int, note: str, prefix: str = "VIPROX") -> dict:
    if not KEY_API_URL or not KEY_API_KEY:
        return {"status": "error", "message": "KEY_API_URL or KEY_API_KEY not configured"}
    params = {
        "api_key": KEY_API_KEY,
        "action": "generate",
        "hours": hours,
        "max_devices": max_devices,
        "prefix": prefix,
        "note": note,
    }
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(KEY_API_URL, params=params)
        return resp.json()


async def create_gateway_payment(user_id: int, username: str, pkg_key: str, pkg: dict) -> dict:
    if not get_gw_api_key():
        return {"status": False, "message": "Gateway API-KEY সেট করা হয়নি। /admin থেকে সেট করুন।"}

    order_id = f"ORD-{user_id}-{uuid.uuid4().hex[:8].upper()}"
    safe_user = "".join(ch for ch in (username or f"TG_{user_id}") if ch.isalnum() or ch in "_-")
    meta_obj = {
        "order_id": order_id,
        "tg_user_id": user_id,
        "pkg_key": pkg_key,
        "hours": pkg["hours"],
        "max_devices": pkg["max_devices"],
        "phone": "01700000000",
    }
    body = {
        "cus_name": safe_user or f"TG_{user_id}",
        "cus_email": f"tg_{user_id}@vipbox.local",
        "phone": "01700000000",
        "amount": str(pkg["amount"]),
        "success_url": SUCCESS_URL,
        "cancel_url": CANCEL_URL,
        "webhook_url": WEBHOOK_URL,
        "metadata": meta_obj,
        "meta_data": meta_obj,
    }

    try:
        async with httpx.AsyncClient(timeout=25) as client:
            resp = await client.post(GW_CREATE_URL, headers=gw_headers(), json=body)
            data = resp.json()
    except Exception as e:
        return {"status": False, "message": f"Gateway request failed: {e}"}

    pay_url = extract_payment_url(data)
    if pay_url:
        PENDING_ORDERS[user_id] = {
            "order_id": order_id,
            "pkg_key": pkg_key,
            "amount": pkg["amount"],
            "created_at": time.time(),
        }
        return {"status": True, "payment_url": pay_url, "raw": data}

    raw_msg = str(data.get("message") or "").strip()
    if not raw_msg or raw_msg.lower() == "payment link":
        raw_msg = f"No payment URL found in response: {json.dumps(data)[:180]}"
    return {"status": False, "message": raw_msg}


async def verify_gateway_payment(transaction_id: str) -> dict:
    if not get_gw_api_key():
        return {"status": "ERROR", "message": "Gateway API-KEY সেট করা হয়নি।"}
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            resp = await client.post(
                GW_VERIFY_URL,
                headers=gw_headers(),
                json={"transaction_id": transaction_id.strip()},
            )
            return resp.json()
    except Exception as e:
        return {"status": "ERROR", "message": f"Verify request failed: {e}"}


def build_welcome_message(first_name: str = "Player") -> str:
    safe_name = (first_name or "Player").replace("<", "").replace(">", "")
    return (
        "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ</b> 💎\n"
        "<i>✦ ᴇʟɪᴛᴇ ɢᴀᴍɪɴɢ ᴘᴀɴᴇʟ & ᴀᴜᴛᴏ ᴋᴇʏ ʜᴜʙ ✦</i>\n\n"
        f"স্বাগতম <b>{safe_name}</b>! 🚀\n\n"
        "💠 <b>আমাদের প্যানেলের বিশেষত্ব:</b>\n"
        "• ⚡ <b>Instant Auto Key:</b> পেমেন্ট ভেরিফাই হওয়ার সাথে সাথেই অটো Key ডেলিভারি।\n"
        "• 📱 <b>Custom Device Limit:</b> প্যাকেজ অনুযায়ী ১ থেকে ১০০ ডিভাইস পর্যন্ত সাপোর্ট।\n"
        "• ⏳ <b>Flexible Duration:</b> ২৪ ঘণ্টা, সাপ্তাহিক, মাসিক ও লাইফটাইম প্ল্যান।\n"
        "• 🛡️ <b>Anti-Abuse & Fast Sync:</b> সরাসরি প্যানেল API ও গেটওয়ের সাথে রিয়েল-টাইম যুক্ত।\n"
        "• 🎟️ <b>Free Trial Access:</b> কেনার আগে ফ্রি ট্রায়াল Key যাচাই করার সুবিধা।\n\n"
        "👇 <i>শুরু করতে নিচের প্রিমিয়াম মেনু থেকে অপশন বেছে নিন:</i>"
    )


def main_menu_keyboard(user_id: int | None = None) -> dict:
    rows = [
        [
            {"text": "🎟️ Free Trial Key", "callback_data": "free_claim"},
            {"text": "💎 Buy Premium Key", "callback_data": "buy_menu"},
        ],
        [
            {"text": "💠 Verify TrxID", "callback_data": "ask_verify"},
            {"text": "🛡️ Panel Features", "callback_data": "panel_info"},
        ],
    ]
    if is_admin(user_id):
        rows.append([{"text": "👑 Admin Control Suite", "callback_data": "admin_panel"}])
    return {"inline_keyboard": rows}


def admin_panel_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "➕ Add Admin", "callback_data": "adm_add"},
                {"text": "➖ Remove Admin", "callback_data": "adm_remove"},
            ],
            [
                {"text": "👑 Admin List", "callback_data": "adm_list"},
                {"text": "🔑 Gateway API Key", "callback_data": "adm_set_gw"},
            ],
            [{"text": "📊 System Telemetry", "callback_data": "adm_status"}],
            [{"text": "⬅️ Main Menu", "callback_data": "back_menu"}],
        ]
    }


def packages_keyboard() -> dict:
    rows = []
    for k, p in PACKAGES.items():
        rows.append([{
            "text": f"{p['badge']} {p['title']} • ৳{p['amount']}",
            "callback_data": f"select_{k}",
        }])
    rows.append([{"text": "⬅️ Main Menu", "callback_data": "back_menu"}])
    return {"inline_keyboard": rows}


def format_admin_list() -> str:
    lines = ["👑 <b>Authorized Admins:</b>\n"]
    for aid in sorted(ADMINS):
        tag = " <code>[OWNER]</code>" if aid == DEFAULT_MAIN_ADMIN else " <code>[ADMIN]</code>"
        lines.append(f"💠 <code>{aid}</code>{tag}")
    return "\n".join(lines)


def add_admin_id(target_id: int) -> tuple[bool, str]:
    if target_id in ADMINS:
        return False, f"⚠️ ইউজার <code>{target_id}</code> ইতিমধ্যে অ্যাডমিন লিস্টে আছে।"
    ADMINS.add(target_id)
    return True, f"✅ নতুন অ্যাডমিন যুক্ত হয়েছে: <code>{target_id}</code>"


def remove_admin_id(target_id: int) -> tuple[bool, str]:
    if target_id == DEFAULT_MAIN_ADMIN:
        return False, f"🛡️ মূল ওনার (<code>{DEFAULT_MAIN_ADMIN}</code>) রিমুভ করা যাবে না।"
    if target_id not in ADMINS:
        return False, f"⚠️ ইউজার <code>{target_id}</code> অ্যাডমিন লিস্টে নেই।"
    ADMINS.remove(target_id)
    return True, f"🗑 অ্যাডমিন রিমুভ করা হয়েছে: <code>{target_id}</code>"


async def deliver_paid_key(chat_id: int, user_id: int, txn_id: str, verify_data: dict):
    if txn_id in DELIVERED_TXNS:
        await tg_send(chat_id, f"⚠️ এই Transaction ID (<code>{txn_id}</code>)-এর Key ইতিমধ্যে ডেলিভারি করা হয়েছে।")
        return

    meta = verify_data.get("metadata") or {}
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = {}

    order = PENDING_ORDERS.get(user_id, {})
    pkg_key = meta.get("pkg_key") or order.get("pkg_key") or "pkg_1d"
    pkg = PACKAGES.get(pkg_key, PACKAGES["pkg_1d"])

    hours = float(meta.get("hours", pkg["hours"]))
    max_devices = int(meta.get("max_devices", pkg["max_devices"]))

    key_res = await generate_mod_key(
        hours=hours,
        max_devices=max_devices,
        note=f"TG:{user_id}|TXN:{txn_id}",
        prefix="VIPROX",
    )

    if key_res.get("status") == "success" and key_res.get("key"):
        DELIVERED_TXNS.add(txn_id)
        PENDING_ORDERS.pop(user_id, None)
        generated_key = key_res["key"]
        dur_label = "Lifetime" if hours == 0 else f"{hours:g} Hours"
        msg = (
            "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ — Key Activated!</b> 💎\n\n"
            f"🔑 <b>License Key:</b> <code>{generated_key}</code>\n"
            f"⏳ <b>Validity:</b> <b>{dur_label}</b>\n"
            f"📱 <b>Device Slot:</b> <b>{max_devices} Devices</b>\n"
            f"🧾 <b>TrxID:</b> <code>{txn_id}</code>\n"
            f"💳 <b>Gateway Method:</b> <b>{verify_data.get('payment_method', 'N/A')}</b>\n\n"
            "<i>✦ Powered by Developer Alvi ✦</i>"
        )
        await tg_send(chat_id, msg, main_menu_keyboard(user_id))
    else:
        err_msg = key_res.get("message", "Key generation failed")
        await tg_send(chat_id, f"❌ পেমেন্ট ভেরিফাই হয়েছে, কিন্তু Key জেনারেট করতে সমস্যা হয়েছে: <code>{err_msg}</code>")


@app.get("/")
async def health():
    return {"status": "ok", "bot": "Vip Rox Mod Bot"}


@app.post("/")
@app.post("/api/webhook")
@app.post("/api/webhook.py")
async def telegram_webhook(request: Request):
    update = await request.json()

    if "message" in update:
        msg = update["message"]
        chat_id = msg["chat"]["id"]
        user = msg.get("from", {})
        user_id = user.get("id")
        first_name = user.get("first_name") or user.get("username") or "Player"
        text = (msg.get("text") or "").strip()

        if text.startswith("/start"):
            ADMIN_AWAITING.pop(user_id, None)
            await tg_send(
                chat_id,
                build_welcome_message(first_name),
                main_menu_keyboard(user_id),
                photo_url=BANNER_IMAGE_URL,
            )

        elif text.startswith("/admin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ এই কমান্ডটি শুধুমাত্র অথরাইজড অ্যাডমিনদের জন্য।")
            else:
                await tg_send(chat_id, "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ — Admin Suite</b>\nনিচের বাটন থেকে অ্যাডমিন ও গেটওয়ে কন্ট্রোল করুন:", admin_panel_keyboard())

        elif text.startswith("/addadmin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ শুধুমাত্র অ্যাডমিনরা নতুন অ্যাডমিন যুক্ত করতে পারবেন।")
            else:
                parts = text.split(maxsplit=1)
                if len(parts) < 2 or not parts[1].strip().isdigit():
                    await tg_send(chat_id, "ব্যবহার: <code>/addadmin USER_ID</code>")
                else:
                    _, resp_msg = add_admin_id(int(parts[1].strip()))
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

        elif text.startswith("/deladmin") or text.startswith("/removeadmin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ শুধুমাত্র অ্যাডমিনরা অ্যাডমিন রিমুভ করতে পারবেন।")
            else:
                parts = text.split(maxsplit=1)
                if len(parts) < 2 or not parts[1].strip().isdigit():
                    await tg_send(chat_id, "ব্যবহার: <code>/deladmin USER_ID</code>")
                else:
                    _, resp_msg = remove_admin_id(int(parts[1].strip()))
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

        elif text.startswith("/admins"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ শুধুমাত্র অ্যাডমিনরা এই লিস্ট দেখতে পারবেন।")
            else:
                await tg_send(chat_id, format_admin_list(), admin_panel_keyboard())

        elif is_admin(user_id) and user_id in ADMIN_AWAITING:
            mode = ADMIN_AWAITING.pop(user_id)
            if mode == "add_admin":
                if not text.isdigit():
                    await tg_send(chat_id, "❌ সঠিক সংখ্যার Telegram User ID দিন।", admin_panel_keyboard())
                else:
                    _, resp_msg = add_admin_id(int(text))
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

            elif mode == "remove_admin":
                if not text.isdigit():
                    await tg_send(chat_id, "❌ সঠিক সংখ্যার Telegram User ID দিন।", admin_panel_keyboard())
                else:
                    _, resp_msg = remove_admin_id(int(text))
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

            elif mode == "set_gw_key":
                RUNTIME_CONFIG["gw_api_key"] = text.strip()
                await tg_send(chat_id, "🔑 Gateway API-KEY সফলভাবে আপডেট করা হয়েছে।", admin_panel_keyboard())

        elif text.startswith("/verify"):
            parts = text.split(maxsplit=1)
            if len(parts) < 2 or not parts[1].strip():
                await tg_send(chat_id, "ব্যবহার: <code>/verify TRANSACTION_ID</code>")
            else:
                txn_id = parts[1].strip()
                v_res = await verify_gateway_payment(txn_id)
                status = str(v_res.get("status", "")).upper()
                if status == "COMPLETED":
                    await deliver_paid_key(chat_id, user_id, txn_id, v_res)
                elif status == "PENDING":
                    await tg_send(chat_id, f"⏳ Transaction <code>{txn_id}</code> এখনও <b>PENDING</b> আছে। কিছুক্ষণ পর আবার চেষ্টা করুন।")
                else:
                    err = v_res.get("message") or "Invalid transaction or verification failed"
                    await tg_send(chat_id, f"❌ ভেরিফাই হয়নি: <code>{err}</code>")

        elif text and not text.startswith("/") and user_id in PENDING_ORDERS and PENDING_ORDERS[user_id].get("awaiting_trx"):
            txn_id = text.strip()
            v_res = await verify_gateway_payment(txn_id)
            status = str(v_res.get("status", "")).upper()
            if status == "COMPLETED":
                await deliver_paid_key(chat_id, user_id, txn_id, v_res)
            else:
                err = v_res.get("message") or status or "Not completed"
                await tg_send(chat_id, f"❌ যাচাই করা যায়নি (<code>{err}</code>)। সঠিক Transaction ID দিন বা <code>/verify TrxID</code> লিখুন।")

    elif "callback_query" in update:
        cq = update["callback_query"]
        cq_id = cq["id"]
        user = cq.get("from", {})
        user_id = user.get("id")
        first_name = user.get("first_name") or user.get("username") or "Player"
        username = user.get("username") or first_name or f"User_{user_id}"
        chat_id = cq["message"]["chat"]["id"]
        data = cq.get("data", "")

        if data == "back_menu":
            ADMIN_AWAITING.pop(user_id, None)
            await tg_answer_callback(cq_id)
            await tg_send(chat_id, build_welcome_message(first_name), main_menu_keyboard(user_id))

        elif data == "panel_info":
            await tg_answer_callback(cq_id)
            info_msg = (
                "🛡️ <b>Vɪᴘ Rᴏx Mᴏᴅ — Panel Overview</b> 💎\n\n"
                "• <b>100% Automated:</b> পেমেন্ট সম্পন্ন হওয়ার পর TrxID দিলে বা ভেরিফাই হলে সাথে সাথে Key জেনারেট হয়।\n"
                "• <b>Multi-Tier Slots:</b> 10, 20, 50 এবং 100 ডিভাইস লিমিট পর্যন্ত প্যাকেজ সুবিধা।\n"
                "• <b>Instant Support Flow:</b> ভুল বা পেন্ডিং TrxID হলে সঙ্গে সঙ্গে সঠিক স্ট্যাটাস দেখা যায়।\n\n"
                "<i>✦ Developer Alvi ✦</i>"
            )
            await tg_send(chat_id, info_msg, main_menu_keyboard(user_id))

        elif data == "admin_panel":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "শুধুমাত্র অ্যাডমিনদের জন্য!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                await tg_send(chat_id, "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ — Admin Suite</b>\nনিচের বাটন থেকে অ্যাডমিন ও গেটওয়ে কন্ট্রোল করুন:", admin_panel_keyboard())

        elif data == "adm_add":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                ADMIN_AWAITING[user_id] = "add_admin"
                await tg_send(chat_id, "➕ যে ইউজারকে অ্যাডমিন যুক্ত করতে চান তার <b>Telegram User ID</b> পাঠান অথবা <code>/addadmin ID</code> লিখুন।")

        elif data == "adm_remove":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                ADMIN_AWAITING[user_id] = "remove_admin"
                await tg_send(chat_id, f"➖ যে অ্যাডমিনকে রিমুভ করতে চান তার <b>Telegram User ID</b> পাঠান অথবা <code>/deladmin ID</code> লিখুন।\n\n{format_admin_list()}")

        elif data == "adm_list":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                await tg_send(chat_id, format_admin_list(), admin_panel_keyboard())

        elif data == "adm_set_gw":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                ADMIN_AWAITING[user_id] = "set_gw_key"
                await tg_send(chat_id, "🔑 নতুন <b>Gateway API-KEY</b> পাঠান:")

        elif data == "adm_status":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                gw_set = "✅ Active" if get_gw_api_key() else "❌ Not Set"
                key_api_set = "✅ Active" if (KEY_API_URL and KEY_API_KEY) else "❌ Not Set"
                status_text = (
                    "📊 <b>System Telemetry</b> 💎\n\n"
                    f"👑 <b>Total Admins:</b> <b>{len(ADMINS)}</b>\n"
                    f"🔑 <b>Gateway API:</b> <b>{gw_set}</b>\n"
                    f"⚙️ <b>Key Generator API:</b> <b>{key_api_set}</b>\n"
                    f"🧾 <b>Delivered Keys:</b> <b>{len(DELIVERED_TXNS)}</b>"
                )
                await tg_send(chat_id, status_text, admin_panel_keyboard())

        elif data == "free_claim":
            last_claim = USER_FREE_CLAIMS.get(user_id, 0)
            if time.time() - last_claim < 86400:
                await tg_answer_callback(cq_id, "আপনি আজকের Free Trial Key ইতিমধ্যে নিয়েছেন!", show_alert=True)
            else:
                await tg_answer_callback(cq_id, "Trial Key তৈরি হচ্ছে...")
                res = await generate_mod_key(
                    hours=FREE_HOURS,
                    max_devices=FREE_MAX_DEVICES,
                    note=f"FREE:{user_id}",
                    prefix=FREE_PREFIX,
                )
                if res.get("status") == "success" and res.get("key"):
                    USER_FREE_CLAIMS[user_id] = time.time()
                    msg = (
                        "🎟️ <b>Free Trial Key Activated!</b> ✨\n\n"
                        f"🔑 <b>Key:</b> <code>{res['key']}</code>\n"
                        f"⏳ <b>Duration:</b> <b>{FREE_HOURS:g} Hours</b>\n"
                        f"📱 <b>Device Slot:</b> <b>{FREE_MAX_DEVICES} Device</b>\n\n"
                        "<i>✦ Developer Alvi ✦</i>"
                    )
                    await tg_send(chat_id, msg, main_menu_keyboard(user_id))
                else:
                    await tg_send(chat_id, f"❌ Trial Key তৈরি করা যায়নি: <code>{res.get('message', 'Error')}</code>")

        elif data == "buy_menu":
            await tg_answer_callback(cq_id)
            await tg_send(chat_id, "💎 <b>Select Your Premium Package:</b>", packages_keyboard())

        elif data.startswith("select_"):
            pkg_key = data.replace("select_", "", 1)
            pkg = PACKAGES.get(pkg_key)
            if not pkg:
                await tg_answer_callback(cq_id, "প্যাকেজ পাওয়া যায়নি", show_alert=True)
            else:
                await tg_answer_callback(cq_id, "Invoice তৈরি হচ্ছে...")
                gw_res = await create_gateway_payment(user_id, username, pkg_key, pkg)
                if gw_res.get("status") is True and gw_res.get("payment_url"):
                    order_info = PENDING_ORDERS.get(user_id, {})
                    pay_url = gw_res["payment_url"]
                    msg = (
                        "💳 <b>Premium Invoice Generated</b> 💎\n\n"
                        f"{pkg['badge']} <b>Package:</b> <b>{pkg['title']}</b>\n"
                        f"💰 <b>Amount:</b> <b>৳{pkg['amount']}</b>\n"
                        f"🆔 <b>Order ID:</b> <code>{order_info.get('order_id', '-')}</code>\n\n"
                        f"নিচের <b>Pay Now</b> বাটনে গিয়ে ঠিক <b>৳{pkg['amount']}</b> পেমেন্ট সম্পন্ন করুন। পেমেন্ট শেষে পাওয়া <b>Transaction ID</b> দিয়ে <code>/verify TrxID</code> দিন বা <b>Verify TrxID</b> বাটনে চাপুন।"
                    )
                    markup = {
                        "inline_keyboard": [
                            [{"text": f"🚀 Pay Now (৳{pkg['amount']})", "web_app": {"url": pay_url}}],
                            [{"text": "💠 Verify TrxID", "callback_data": "ask_verify"}],
                            [{"text": "⬅️ Packages", "callback_data": "buy_menu"}],
                        ]
                    }
                    await tg_send(chat_id, msg, markup)
                else:
                    err = gw_res.get("message", "Gateway error")
                    await tg_send(chat_id, f"❌ পেমেন্ট লিংক তৈরি করা যায়নি: <code>{err}</code>")

        elif data == "ask_verify":
            await tg_answer_callback(cq_id)
            PENDING_ORDERS.setdefault(user_id, {})["awaiting_trx"] = True
            await tg_send(chat_id, "💠 আপনার <b>Transaction ID</b> পাঠান অথবা <code>/verify TRANSACTION_ID</code> লিখুন।")

    return JSONResponse({"ok": True})
