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

BOT_TOKEN = os.getenv("BOT_TOKEN", DEFAULT_BOT_TOKEN).strip()
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

KEY_API_URL = os.getenv("KEY_API_URL", "").strip()
KEY_API_KEY = os.getenv("KEY_API_KEY", "").strip()

GW_CREATE_URL = os.getenv("GW_CREATE_URL", "https://source.teamalvi.cyou/api/payment/create").strip()
GW_VERIFY_URL = os.getenv("GW_VERIFY_URL", "https://source.teamalvi.cyou/api/payment/verify").strip()
GW_API_KEY = os.getenv("GW_API_KEY", "").strip()
GW_SECRET_KEY = os.getenv("GW_SECRET_KEY", "").strip()
GW_BRAND_KEY = os.getenv("GW_BRAND_KEY", "").strip()
SUCCESS_URL = os.getenv("SUCCESS_URL", "https://example.com/payment-success").strip()
CANCEL_URL = os.getenv("CANCEL_URL", "https://example.com/payment-cancel").strip()

FREE_HOURS = float(os.getenv("FREE_HOURS", "6"))
FREE_MAX_DEVICES = int(os.getenv("FREE_MAX_DEVICES", "1"))
FREE_PREFIX = os.getenv("FREE_PREFIX", "VIPROX-FREE")

PACKAGES = {
    "pkg_1d":  {"title": "1 Day (24h) • 10 Devices",  "amount": 50,   "hours": 24,   "max_devices": 10},
    "pkg_7d":  {"title": "7 Days • 20 Devices",       "amount": 200,  "hours": 168,  "max_devices": 20},
    "pkg_30d": {"title": "30 Days • 50 Devices",      "amount": 500,  "hours": 720,  "max_devices": 50},
    "pkg_life":{"title": "Lifetime • 100 Devices",    "amount": 1200, "hours": 0,    "max_devices": 100},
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


async def tg_send(chat_id: int, text: str, reply_markup: dict | None = None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    async with httpx.AsyncClient(timeout=20) as client:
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
    order_id = f"ORD-{user_id}-{uuid.uuid4().hex[:8].upper()}"
    body = {
        "cus_name": username or f"TG_{user_id}",
        "cus_email": f"tg_{user_id}@vipbox.local",
        "amount": str(pkg["amount"]),
        "success_url": SUCCESS_URL,
        "cancel_url": CANCEL_URL,
        "meta_data": {
            "order_id": order_id,
            "tg_user_id": user_id,
            "pkg_key": pkg_key,
            "hours": pkg["hours"],
            "max_devices": pkg["max_devices"],
        },
    }
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.post(GW_CREATE_URL, headers=gw_headers(), json=body)
        data = resp.json()

    if data.get("status") is True and data.get("payment_url"):
        PENDING_ORDERS[user_id] = {
            "order_id": order_id,
            "pkg_key": pkg_key,
            "created_at": time.time(),
        }
    return data


async def verify_gateway_payment(transaction_id: str) -> dict:
    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.post(
            GW_VERIFY_URL,
            headers=gw_headers(),
            json={"transaction_id": transaction_id.strip()},
        )
        return resp.json()


def main_menu_keyboard(user_id: int | None = None) -> dict:
    rows = [
        [{"text": "🎁 Free Claim Key", "callback_data": "free_claim"}],
        [{"text": "🛒 Buy Key / API", "callback_data": "buy_menu"}],
        [{"text": "✅ Verify Payment (By TrxID)", "callback_data": "ask_verify"}],
    ]
    if is_admin(user_id):
        rows.append([{"text": "🛠 Admin Panel", "callback_data": "admin_panel"}])
    return {"inline_keyboard": rows}


def admin_panel_keyboard() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "➕ Add Admin", "callback_data": "adm_add"},
                {"text": "➖ Remove Admin", "callback_data": "adm_remove"},
            ],
            [
                {"text": "👥 Admin List", "callback_data": "adm_list"},
                {"text": "🔑 Set Gateway Key", "callback_data": "adm_set_gw"},
            ],
            [{"text": "📊 Bot Status", "callback_data": "adm_status"}],
            [{"text": "⬅️ Back to Menu", "callback_data": "back_menu"}],
        ]
    }


def packages_keyboard() -> dict:
    rows = []
    for k, p in PACKAGES.items():
        rows.append([{
            "text": f"{p['title']} — ৳{p['amount']}",
            "callback_data": f"select_{k}",
        }])
    rows.append([{"text": "⬅️ Back to Menu", "callback_data": "back_menu"}])
    return {"inline_keyboard": rows}


def format_admin_list() -> str:
    lines = ["👥 <b>Current Admins:</b>\n"]
    for aid in sorted(ADMINS):
        tag = " (Main Owner)" if aid == DEFAULT_MAIN_ADMIN else ""
        lines.append(f"• <code>{aid}</code>{tag}")
    return "\n".join(lines)


def add_admin_id(target_id: int) -> tuple[bool, str]:
    if target_id in ADMINS:
        return False, f"⚠️ ইউজার <code>{target_id}</code> ইতিমধ্যে অ্যাডমিন হিসেবে আছে।"
    ADMINS.add(target_id)
    return True, f"✅ নতুন অ্যাডমিন যোগ করা হয়েছে: <code>{target_id}</code>"


def remove_admin_id(target_id: int) -> tuple[bool, str]:
    if target_id == DEFAULT_MAIN_ADMIN:
        return False, f"⛔ মূল অ্যাডমিন (<code>{DEFAULT_MAIN_ADMIN}</code>) রিমুভ করা যাবে না।"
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
            "✅ <b>Payment Verified & Key Generated!</b>\n\n"
            f"🔑 Key: <code>{generated_key}</code>\n"
            f"⏳ Duration: <b>{dur_label}</b>\n"
            f"📱 Device Limit: <b>{max_devices} Devices</b>\n"
            f"🧾 TrxID: <code>{txn_id}</code>\n"
            f"💳 Method: <b>{verify_data.get('payment_method', 'N/A')}</b>\n\n"
            "<i>Developer Alvi</i>"
        )
        await tg_send(chat_id, msg, main_menu_keyboard(user_id))
    else:
        err_msg = key_res.get("message", "Key generation failed")
        await tg_send(chat_id, f"❌ পেমেন্ট সফল হয়েছে, কিন্তু Key তৈরি করতে সমস্যা হয়েছে: <code>{err_msg}</code>")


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
        text = (msg.get("text") or "").strip()

        if text.startswith("/start"):
            ADMIN_AWAITING.pop(user_id, None)
            welcome = (
                "💝 <b>Vɪᴘ Rᴏx Mᴏᴅ</b> 😍\n"
                "✨ <i>GAMING EDITION</i> ✨\n\n"
                "নিচের বাটন থেকে Free Key ক্লেইম করুন অথবা প্যাকেজ কিনে অটো Key নিন।"
            )
            await tg_send(chat_id, welcome, main_menu_keyboard(user_id))

        elif text.startswith("/admin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "⛔ এই কমান্ডটি শুধুমাত্র অ্যাডমিনদের জন্য।")
            else:
                await tg_send(chat_id, "🛠 <b>Admin Control Panel</b>\nনিচের অপশন থেকে অ্যাডমিন বা সেটিংস কন্ট্রোল করুন:", admin_panel_keyboard())

        elif text.startswith("/addadmin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "⛔ শুধুমাত্র অ্যাডমিনরা নতুন অ্যাডমিন যোগ করতে পারবেন।")
            else:
                parts = text.split(maxsplit=1)
                if len(parts) < 2 or not parts[1].strip().isdigit():
                    await tg_send(chat_id, "ব্যবহার: <code>/addadmin USER_ID</code>")
                else:
                    _, resp_msg = add_admin_id(int(parts[1].strip()))
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

        elif text.startswith("/deladmin") or text.startswith("/removeadmin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "⛔ শুধুমাত্র অ্যাডমিনরা অ্যাডমিন রিমুভ করতে পারবেন।")
            else:
                parts = text.split(maxsplit=1)
                if len(parts) < 2 or not parts[1].strip().isdigit():
                    await tg_send(chat_id, "ব্যবহার: <code>/deladmin USER_ID</code>")
                else:
                    _, resp_msg = remove_admin_id(int(parts[1].strip()))
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

        elif text.startswith("/admins"):
            if not is_admin(user_id):
                await tg_send(chat_id, "⛔ শুধুমাত্র অ্যাডমিনরা এই লিস্ট দেখতে পারবেন।")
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
                await tg_send(chat_id, "✅ Gateway API Key আপডেট করা হয়েছে।", admin_panel_keyboard())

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
                    await tg_send(chat_id, f"⏳ Transaction <code>{txn_id}</code> এখনও <b>PENDING</b> অবস্থায় আছে। কিছুক্ষণ পর আবার চেষ্টা করুন।")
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
        username = user.get("username") or user.get("first_name") or f"User_{user_id}"
        chat_id = cq["message"]["chat"]["id"]
        data = cq.get("data", "")

        if data == "back_menu":
            ADMIN_AWAITING.pop(user_id, None)
            await tg_answer_callback(cq_id)
            await tg_send(chat_id, "মেইন মেনু:", main_menu_keyboard(user_id))

        elif data == "admin_panel":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "শুধুমাত্র অ্যাডমিনদের জন্য!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                await tg_send(chat_id, "🛠 <b>Admin Control Panel</b>\nনিচের অপশন থেকে অ্যাডমিন বা সেটিংস কন্ট্রোল করুন:", admin_panel_keyboard())

        elif data == "adm_add":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                ADMIN_AWAITING[user_id] = "add_admin"
                await tg_send(chat_id, "➕ যে ইউজারকে অ্যাডমিন বানাতে চান তার <b>Telegram User ID</b> পাঠান অথবা <code>/addadmin ID</code> লিখুন।")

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
                gw_set = "✅ Set" if get_gw_api_key() else "❌ Missing"
                key_api_set = "✅ Set" if (KEY_API_URL and KEY_API_KEY) else "❌ Missing"
                status_text = (
                    "📊 <b>Bot Status</b>\n\n"
                    f"👑 Total Admins: <b>{len(ADMINS)}</b>\n"
                    f"🔑 Gateway API Key: <b>{gw_set}</b>\n"
                    f"⚙️ Key Generator API: <b>{key_api_set}</b>\n"
                    f"🧾 Delivered Txns (Memory): <b>{len(DELIVERED_TXNS)}</b>"
                )
                await tg_send(chat_id, status_text, admin_panel_keyboard())

        elif data == "free_claim":
            last_claim = USER_FREE_CLAIMS.get(user_id, 0)
            if time.time() - last_claim < 86400:
                await tg_answer_callback(cq_id, "আপনি আজকের ফ্রি Key ইতিমধ্যে নিয়েছেন!", show_alert=True)
            else:
                await tg_answer_callback(cq_id, "Key তৈরি হচ্ছে...")
                res = await generate_mod_key(
                    hours=FREE_HOURS,
                    max_devices=FREE_MAX_DEVICES,
                    note=f"FREE:{user_id}",
                    prefix=FREE_PREFIX,
                )
                if res.get("status") == "success" and res.get("key"):
                    USER_FREE_CLAIMS[user_id] = time.time()
                    msg = (
                        "🎁 <b>Free Trial Key Claimed!</b>\n\n"
                        f"🔑 Key: <code>{res['key']}</code>\n"
                        f"⏳ Duration: <b>{FREE_HOURS:g} Hours</b>\n"
                        f"📱 Device Limit: <b>{FREE_MAX_DEVICES} Device</b>\n\n"
                        "<i>Developer Alvi</i>"
                    )
                    await tg_send(chat_id, msg, main_menu_keyboard(user_id))
                else:
                    await tg_send(chat_id, f"❌ ফ্রি Key তৈরি করা যায়নি: <code>{res.get('message', 'Error')}</code>")

        elif data == "buy_menu":
            await tg_answer_callback(cq_id)
            await tg_send(chat_id, "🛒 <b>একটি প্যাকেজ সিলেক্ট করুন:</b>", packages_keyboard())

        elif data.startswith("select_"):
            pkg_key = data.replace("select_", "", 1)
            pkg = PACKAGES.get(pkg_key)
            if not pkg:
                await tg_answer_callback(cq_id, "প্যাকেজ পাওয়া যায়নি", show_alert=True)
            else:
                await tg_answer_callback(cq_id, "পেমেন্ট লিংক তৈরি হচ্ছে...")
                gw_res = await create_gateway_payment(user_id, username, pkg_key, pkg)
                if gw_res.get("status") is True and gw_res.get("payment_url"):
                    order_info = PENDING_ORDERS.get(user_id, {})
                    pay_url = gw_res["payment_url"]
                    msg = (
                        "💳 <b>Payment Invoice Created</b>\n\n"
                        f"📦 Package: <b>{pkg['title']}</b>\n"
                        f"💰 Amount: <b>৳{pkg['amount']}</b>\n"
                        f"🆔 Order ID: <code>{order_info.get('order_id', '-')}</code>\n\n"
                        "নিচের বাটনে চাপ দিয়ে পেমেন্ট সম্পন্ন করুন। পেমেন্ট শেষে পাওয়া <b>Transaction ID</b> দিয়ে <code>/verify TrxID</code> কমান্ড দিন বা নিচের বাটনে চাপুন।"
                    )
                    markup = {
                        "inline_keyboard": [
                            [{"text": "🌐 Pay Now", "url": pay_url}],
                            [{"text": "✅ I Have Paid (Enter TrxID)", "callback_data": "ask_verify"}],
                            [{"text": "⬅️ Back", "callback_data": "buy_menu"}],
                        ]
                    }
                    await tg_send(chat_id, msg, markup)
                else:
                    err = gw_res.get("message", "Gateway error")
                    await tg_send(chat_id, f"❌ পেমেন্ট লিংক তৈরি করা যায়নি: <code>{err}</code>")

        elif data == "ask_verify":
            await tg_answer_callback(cq_id)
            PENDING_ORDERS.setdefault(user_id, {})["awaiting_trx"] = True
            await tg_send(chat_id, "🧾 আপনার <b>Transaction ID</b> পাঠান অথবা <code>/verify TRANSACTION_ID</code> লিখুন।")

    return JSONResponse({"ok": True})
