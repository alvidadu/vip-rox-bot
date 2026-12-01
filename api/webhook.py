import os
import json
import time
import uuid
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

app = FastAPI()

DEFAULT_BOT_TOKEN = "9284630006:AAHimtAGIOR9Ge-w88sPNbJVocENd6hEJFE"
DEFAULT_MAIN_ADMIN = 6318555908
DEFAULT_BOT_USERNAME = "vip_rox_mod_bot"
DEFAULT_BASE_URL = "https://vip-rox-bot.vercel.app"

DEFAULT_GW_CREATE_URL = "https://source.teamalvi.cyou/api/payment/create"
DEFAULT_GW_VERIFY_URL = "https://source.teamalvi.cyou/api/payment/verify"
DEFAULT_GW_API_KEY = "6K6pDeUmM4emGAbCtnmqxDLcKyUiwxcLE8o0odeVZOqmYntIfz"
DEFAULT_GW_SECRET_KEY = ""
DEFAULT_GW_BRAND_KEY = ""

DEFAULT_KEY_API_URL = ""
DEFAULT_KEY_API_KEY = ""

DEFAULT_FIREBASE_DB_URL = "https://viproxmod-default-rtdb.firebaseio.com"
DEFAULT_FIREBASE_DB_SECRET = ""
DEFAULT_FIREBASE_ROOT = "vip_rox_bot"

BOT_TOKEN = os.getenv("BOT_TOKEN", DEFAULT_BOT_TOKEN).strip()
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
BOT_USERNAME = os.getenv("BOT_USERNAME", DEFAULT_BOT_USERNAME).strip().lstrip("@")
BASE_URL = os.getenv("BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")

BANNER_IMAGE_URL = os.getenv("BANNER_IMAGE_URL", "").strip()

KEY_API_URL = os.getenv("KEY_API_URL", DEFAULT_KEY_API_URL).strip()
KEY_API_KEY = os.getenv("KEY_API_KEY", DEFAULT_KEY_API_KEY).strip()

GW_CREATE_URL = os.getenv("GW_CREATE_URL", DEFAULT_GW_CREATE_URL).strip()
GW_VERIFY_URL = os.getenv("GW_VERIFY_URL", DEFAULT_GW_VERIFY_URL).strip()
GW_API_KEY = os.getenv("GW_API_KEY", DEFAULT_GW_API_KEY).strip()
GW_SECRET_KEY = os.getenv("GW_SECRET_KEY", DEFAULT_GW_SECRET_KEY).strip()
GW_BRAND_KEY = os.getenv("GW_BRAND_KEY", DEFAULT_GW_BRAND_KEY).strip()

FIREBASE_DB_URL = os.getenv("FIREBASE_DB_URL", DEFAULT_FIREBASE_DB_URL).strip().rstrip("/")
FIREBASE_DB_SECRET = os.getenv("FIREBASE_DB_SECRET", DEFAULT_FIREBASE_DB_SECRET).strip()
FIREBASE_ROOT = os.getenv("FIREBASE_ROOT", DEFAULT_FIREBASE_ROOT).strip().strip("/") or "vip_rox_bot"

FREE_HOURS = float(os.getenv("FREE_HOURS", "6"))
FREE_MAX_DEVICES = int(os.getenv("FREE_MAX_DEVICES", "1"))
FREE_COOLDOWN_HOURS = float(os.getenv("FREE_COOLDOWN_HOURS", "24"))
FREE_PREFIX = os.getenv("FREE_PREFIX", "VIPROX-FREE")

DEFAULT_PANEL_DESCRIPTION = (
    "🔥 <b>ROX MODS PANEL</b> 🔥\n\n"
    "👉 Supported Normal Root ✔️\n"
    "👉 No Kernel Driver ✔️\n"
    "👉 No KPM ✔️\n\n"
    "কোনো ড্রাইভার লোড ছাড়াই সাধারণ রুট দিয়ে সেফভাবে কাজ করবে। "
    "Magisk, Delta, APatch, Folk Patch, KernelSU অথবা Temporary Root—সব রুটেই সাপোর্টেড।\n\n"
    "⚠️ <b>Note:</b> সেটআপ ভিডিও ভালো করে দেখে সেটআপ করতে হবে। "
    "ভিডিওতে যেভাবে (On) ও (Off) করতে বলা হয়েছে, ঠিক সেভাবেই খেলতে হবে।"
)

DEFAULT_PACKAGES = {
    "pkg_1d":   {"title": "24 Hours • 1 Device",    "amount": 30,   "hours": 24,  "max_devices": 1,   "badge": "⚡"},
    "pkg_7d":   {"title": "7 Days • 20 Devices",    "amount": 200,  "hours": 168, "max_devices": 20,  "badge": "💎"},
    "pkg_30d":  {"title": "30 Days • 50 Devices",   "amount": 500,  "hours": 720, "max_devices": 50,  "badge": "👑"},
    "pkg_life": {"title": "Lifetime • 100 Devices", "amount": 1200, "hours": 0,   "max_devices": 100, "badge": "🔮"},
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
ADMIN_AWAITING: dict[int, dict] = {}
RUNTIME_CONFIG = {
    "gw_api_key": GW_API_KEY,
    "key_api_url": KEY_API_URL,
    "key_api_key": KEY_API_KEY,
    "free_hours": FREE_HOURS,
    "free_max_devices": FREE_MAX_DEVICES,
    "free_cooldown_hours": FREE_COOLDOWN_HOURS,
    "panel_description": DEFAULT_PANEL_DESCRIPTION,
    "setup_video_url": "",
    "support_url": "",
    "file_url": "",
    "maintenance_mode": False,
    "packages": {k: dict(v) for k, v in DEFAULT_PACKAGES.items()},
    "fb_loaded": False,
}

USER_FREE_CLAIMS: dict[int, float] = {}
PENDING_ORDERS: dict[int, dict] = {}
ORDERS_BY_ID: dict[str, dict] = {}
DELIVERED_TXNS: set[str] = set()


def firebase_enabled() -> bool:
    return bool(FIREBASE_DB_URL)


def _fb_url(path: str) -> str:
    clean = path.strip("/")
    url = f"{FIREBASE_DB_URL}/{FIREBASE_ROOT}/{clean}.json"
    if FIREBASE_DB_SECRET:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}auth={FIREBASE_DB_SECRET}"
    return url


async def fb_get(path: str):
    if not firebase_enabled():
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(_fb_url(path))
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        return None
    return None


async def fb_put(path: str, data) -> bool:
    if not firebase_enabled():
        return False
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.put(_fb_url(path), json=data)
            return resp.status_code in (200, 204)
    except Exception:
        return False


async def fb_patch(path: str, data: dict) -> bool:
    if not firebase_enabled():
        return False
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.patch(_fb_url(path), json=data)
            return resp.status_code in (200, 204)
    except Exception:
        return False


async def sync_from_firebase(force: bool = False):
    if not firebase_enabled():
        return
    if RUNTIME_CONFIG.get("fb_loaded") and not force:
        return

    pkgs_data = await fb_get("packages")
    if isinstance(pkgs_data, dict) and pkgs_data:
        merged = {k: dict(v) for k, v in DEFAULT_PACKAGES.items()}
        for k, v in pkgs_data.items():
            if isinstance(v, dict):
                base = dict(merged.get(k, {"badge": "💎"}))
                base.update(v)
                merged[k] = base
        RUNTIME_CONFIG["packages"] = merged

    cfg_data = await fb_get("config")
    if isinstance(cfg_data, dict):
        if isinstance(cfg_data.get("gw_api_key"), str) and cfg_data["gw_api_key"].strip():
            RUNTIME_CONFIG["gw_api_key"] = cfg_data["gw_api_key"].strip()
        if isinstance(cfg_data.get("key_api_url"), str) and cfg_data["key_api_url"].strip():
            RUNTIME_CONFIG["key_api_url"] = cfg_data["key_api_url"].strip()
        if isinstance(cfg_data.get("key_api_key"), str) and cfg_data["key_api_key"].strip():
            RUNTIME_CONFIG["key_api_key"] = cfg_data["key_api_key"].strip()
        if "free_hours" in cfg_data:
            try:
                RUNTIME_CONFIG["free_hours"] = float(cfg_data["free_hours"])
            except Exception:
                pass
        if "free_max_devices" in cfg_data:
            try:
                RUNTIME_CONFIG["free_max_devices"] = int(float(cfg_data["free_max_devices"]))
            except Exception:
                pass
        if "free_cooldown_hours" in cfg_data:
            try:
                RUNTIME_CONFIG["free_cooldown_hours"] = float(cfg_data["free_cooldown_hours"])
            except Exception:
                pass
        if isinstance(cfg_data.get("panel_description"), str) and cfg_data["panel_description"].strip():
            RUNTIME_CONFIG["panel_description"] = cfg_data["panel_description"].strip()
        for _k in ("setup_video_url", "support_url", "file_url"):
            if isinstance(cfg_data.get(_k), str):
                RUNTIME_CONFIG[_k] = cfg_data[_k].strip()
        if "maintenance_mode" in cfg_data:
            RUNTIME_CONFIG["maintenance_mode"] = bool(cfg_data["maintenance_mode"])

    admins_data = await fb_get("admins")
    if isinstance(admins_data, list):
        for item in admins_data:
            if str(item).isdigit():
                ADMINS.add(int(item))
    elif isinstance(admins_data, dict):
        for k, v in admins_data.items():
            if v and str(k).isdigit():
                ADMINS.add(int(k))
            elif v and str(v).isdigit():
                ADMINS.add(int(v))

    RUNTIME_CONFIG["fb_loaded"] = True


async def save_packages_to_firebase():
    if firebase_enabled():
        await fb_put("packages", get_packages())


async def save_admins_to_firebase():
    if firebase_enabled():
        await fb_put("admins", sorted(ADMINS))


async def save_gw_key_to_firebase(key_val: str):
    if firebase_enabled():
        await fb_patch("config", {"gw_api_key": key_val.strip()})


async def record_user_activity(user_id: int | None, username: str = "", first_name: str = "", extra: dict | None = None):
    if not user_id or not firebase_enabled():
        return
    patch_data = {
        "user_id": int(user_id),
        "username": username or "",
        "first_name": first_name or "",
        "last_seen": int(time.time()),
    }
    if extra:
        patch_data.update(extra)
    await fb_patch(f"users/{int(user_id)}", patch_data)


def get_key_api_url() -> str:
    return (RUNTIME_CONFIG.get("key_api_url") or KEY_API_URL or "").strip()


def get_key_api_key() -> str:
    return (RUNTIME_CONFIG.get("key_api_key") or KEY_API_KEY or "").strip()


def get_free_hours() -> float:
    try:
        return max(0.0, float(RUNTIME_CONFIG.get("free_hours", FREE_HOURS)))
    except Exception:
        return FREE_HOURS


def get_free_max_devices() -> int:
    try:
        return max(1, int(float(RUNTIME_CONFIG.get("free_max_devices", FREE_MAX_DEVICES))))
    except Exception:
        return FREE_MAX_DEVICES


def get_free_cooldown_hours() -> float:
    try:
        return max(0.0, float(RUNTIME_CONFIG.get("free_cooldown_hours", FREE_COOLDOWN_HOURS)))
    except Exception:
        return FREE_COOLDOWN_HOURS


async def get_last_free_claim_ts(user_id: int) -> float:
    local_ts = float(USER_FREE_CLAIMS.get(user_id, 0) or 0)
    fb_ts = 0.0
    if firebase_enabled():
        u_data = await fb_get(f"users/{int(user_id)}")
        if isinstance(u_data, dict):
            try:
                fb_ts = float(u_data.get("free_claimed_at") or 0)
            except Exception:
                fb_ts = 0.0
    best = max(local_ts, fb_ts)
    if best > 0:
        USER_FREE_CLAIMS[user_id] = best
    return best


def is_maintenance_on() -> bool:
    return bool(RUNTIME_CONFIG.get("maintenance_mode", False))


def get_packages() -> dict:
    pkgs = RUNTIME_CONFIG.get("packages")
    if not isinstance(pkgs, dict) or not pkgs:
        pkgs = {k: dict(v) for k, v in DEFAULT_PACKAGES.items()}
        RUNTIME_CONFIG["packages"] = pkgs
    return pkgs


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
    api_url = get_key_api_url()
    api_key = get_key_api_key()
    if not api_url or not api_key:
        return {"status": "error", "message": "KEY_API_URL or KEY_API_KEY not configured"}
    params = {
        "api_key": api_key,
        "action": "generate",
        "hours": hours,
        "max_devices": max_devices,
        "prefix": prefix,
        "note": note,
    }
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(api_url, params=params)
        return resp.json()


async def create_gateway_payment(user_id: int, chat_id: int, username: str, pkg_key: str, pkg: dict) -> dict:
    if not get_gw_api_key():
        return {"status": False, "message": "Gateway API-KEY সেট করা হয়নি। /admin থেকে সেট করুন।"}

    order_id = f"ORD-{user_id}-{uuid.uuid4().hex[:8].upper()}"
    safe_user = "".join(ch for ch in (username or f"TG_{user_id}") if ch.isalnum() or ch in "_-")
    success_url = f"{BASE_URL}/success?order_id={order_id}"
    cancel_url = f"{BASE_URL}/cancel?order_id={order_id}"
    webhook_url = f"{BASE_URL}/api/webhook"

    meta_obj = {
        "order_id": order_id,
        "tg_user_id": user_id,
        "tg_chat_id": chat_id,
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
        "success_url": success_url,
        "cancel_url": cancel_url,
        "webhook_url": webhook_url,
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
        order_record = {
            "order_id": order_id,
            "user_id": user_id,
            "chat_id": chat_id,
            "username": username or "",
            "pkg_key": pkg_key,
            "title": pkg["title"],
            "amount": pkg["amount"],
            "hours": pkg["hours"],
            "max_devices": pkg["max_devices"],
            "status": "PENDING",
            "created_at": int(time.time()),
        }
        PENDING_ORDERS[user_id] = order_record
        ORDERS_BY_ID[order_id] = order_record
        if firebase_enabled():
            await fb_put(f"orders/{order_id}", order_record)
            await fb_patch(f"users/{user_id}", {
                "last_order_id": order_id,
                "last_plan": pkg["title"],
                "last_amount": pkg["amount"],
            })
        return {"status": True, "payment_url": pay_url, "order_id": order_id, "raw": data}

    raw_msg = str(data.get("message") or "").strip()
    if not raw_msg or raw_msg.lower() == "payment link":
        raw_msg = f"No payment URL found in response: {json.dumps(data)[:180]}"
    return {"status": False, "message": raw_msg}


async def verify_gateway_payment(transaction_id: str) -> dict:
    if not get_gw_api_key():
        return {"status": "ERROR", "message": "Gateway API-KEY সেট করা হয়নি।"}
    tid = transaction_id.strip()
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            resp = await client.post(
                GW_VERIFY_URL,
                headers=gw_headers(),
                json={"transaction_id": tid, "trx_id": tid},
            )
            data = resp.json()
            if isinstance(data, dict) and not data.get("message"):
                inner = data.get("data")
                if isinstance(inner, dict) and inner.get("message"):
                    data["message"] = inner["message"]
            return data if isinstance(data, dict) else {"status": "ERROR", "message": str(data)}
    except Exception as e:
        return {"status": "ERROR", "message": f"Verify request failed: {e}"}


def build_welcome_message(first_name: str = "Player") -> str:
    safe_name = (first_name or "Player").replace("<", "").replace(">", "")
    cd_hours = get_free_cooldown_hours()
    return (
        "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ</b> 💎\n"
        "<i>✦ ᴇʟɪᴛᴇ ɢᴀᴍɪɴɢ ᴘᴀɴᴇʟ & ᴀᴜᴛᴏ ᴋᴇʏ ʜᴜʙ ✦</i>\n\n"
        f"স্বাগতম <b>{safe_name}</b>! 🚀\n\n"
        "💠 <b>আমাদের প্যানেলের বিশেষত্ব:</b>\n"
        "• ⚡ <b>Instant Auto Key:</b> পেমেন্ট ভেরিফাই হওয়ার সাথে সাথেই অটো Key ও পাসওয়ার্ড ডেলিভারি।\n"
        "• 📱 <b>Custom Device Limit:</b> অ্যাডমিন নির্ধারিত প্ল্যান অনুযায়ী ডিভাইস সাপোর্ট।\n"
        "• ⏳ <b>Flexible Duration:</b> ২৪ ঘণ্টা, সাপ্তাহিক, মাসিক ও লাইফটাইম প্ল্যান।\n"
        "• 🛡️ <b>Anti-Abuse & Fast Sync:</b> সরাসরি প্যানেল API ও গেটওয়ের সাথে রিয়েল-টাইম যুক্ত।\n"
        f"• 🎟️ <b>Free Trial Access:</b> প্রতি <b>{cd_hours:g} ঘণ্টায়</b> একবার ফ্রি ট্রায়াল Key নেওয়ার সুবিধা।\n\n"
        "👇 <i>শুরু করতে নিচের প্রিমিয়াম মেনু থেকে অপশন বেছে নিন:</i>"
    )


def build_delivery_card(
    plan_title: str,
    generated_key: str,
    password_val: str,
    dur_label: str,
    max_devices: int,
    txn_label: str = "",
    method_label: str = "",
    is_free: bool = False,
) -> str:
    header = "🎟️ <b>Vɪᴘ Rᴏx Mᴏᴅ • FREE TRIAL KEY</b> ✨" if is_free else "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ • VIP KEY ACTIVATED</b> 💎"
    lines = [
        header,
        "━━━━━━━━━━━━━━━━━━━━━━",
    ]
    if not is_free:
        lines.append(f"📦 <b>Plan:</b> <code>{plan_title}</code>")
    lines.extend([
        "",
        "🔑 <b>License Key</b> <i>(Tap to Copy)</i>",
        f"<code>{generated_key}</code>",
    ])
    if not is_free:
        lines.extend([
            "",
            "🔐 <b>Password / Access Code</b> <i>(Tap to Copy)</i>",
            f"<code>{password_val}</code>",
        ])
    lines.extend([
        "",
        "━━━━━━━━━━━━━━━━━━━━━━",
        f"⏳ <b>Duration:</b> <b>{dur_label}</b>",
        f"📱 <b>Devices:</b> <b>{max_devices} {'Device' if max_devices == 1 else 'Devices'}</b>",
    ])
    if txn_label:
        lines.append(f"🧾 <b>TrxID:</b> <code>{txn_label}</code>")
    if method_label:
        lines.append(f"💳 <b>Method:</b> <b>{method_label}</b>")
    lines.extend([
        "━━━━━━━━━━━━━━━━━━━━━━",
        "<i>✦ Powered by Developer Alvi ✦</i>",
    ])
    return "\n".join(lines)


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
                {"text": "🛠️ Edit Plans", "callback_data": "adm_edit_plans"},
            ],
            [
                {"text": "🔑 Gateway API Key", "callback_data": "adm_set_gw"},
                {"text": "📊 System Telemetry", "callback_data": "adm_status"},
            ],
            [{"text": "⬅️ Main Menu", "callback_data": "back_menu"}],
        ]
    }


def edit_plans_keyboard() -> dict:
    pkgs = get_packages()
    rows = []
    for k, p in pkgs.items():
        dur = "Lifetime" if float(p.get("hours", 0)) == 0 else f"{float(p.get('hours', 24)):g}h"
        rows.append([{
            "text": f"✏️ {p.get('title', k)} • ৳{p.get('amount', 0)} ({dur}, {p.get('max_devices', 1)} Dev)",
            "callback_data": f"editpkg_{k}",
        }])
    rows.append([{"text": "🔄 Reset Default Plans", "callback_data": "reset_plans"}])
    rows.append([{"text": "⬅️ Admin Suite", "callback_data": "admin_panel"}])
    return {"inline_keyboard": rows}


def packages_keyboard() -> dict:
    pkgs = get_packages()
    rows = []
    for k, p in pkgs.items():
        rows.append([{
            "text": f"{p.get('badge', '💎')} {p.get('title', k)} • ৳{p.get('amount', 0)}",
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


def parse_plan_update_text(raw: str, current_pkg: dict) -> tuple[bool, str, dict | None]:
    parts = [x.strip() for x in raw.split("|")]
    if len(parts) < 4:
        return False, "❌ ফরম্যাট ভুল হয়েছে। লিখুন: <code>নাম | টাকা | ঘণ্টা | ডিভাইস</code>", None

    title, amt_str, hrs_str, dev_str = parts[0], parts[1], parts[2], parts[3]
    if not title:
        return False, "❌ প্ল্যানের নাম খালি রাখা যাবে না।", None
    try:
        amount = int(float(amt_str))
        hours = float(hrs_str)
        max_devices = int(float(dev_str))
        if amount <= 0 or hours < 0 or max_devices <= 0:
            return False, "❌ টাকা ও ডিভাইস সংখ্যা ০-এর বেশি হতে হবে এবং ঘণ্টা ০ বা তার বেশি হতে হবে।", None
    except ValueError:
        return False, "❌ টাকা, ঘণ্টা এবং ডিভাইস অবশ্যই সংখ্যা হতে হবে।", None

    updated = dict(current_pkg)
    updated["title"] = title
    updated["amount"] = amount
    updated["hours"] = hours
    updated["max_devices"] = max_devices
    return True, "✅ প্ল্যান সফলভাবে আপডেট হয়েছে।", updated


async def deliver_paid_key(chat_id: int, user_id: int, txn_id: str, verify_data: dict, order_id: str = ""):
    txn_key = (txn_id or order_id or "").strip()
    if txn_key and txn_key in DELIVERED_TXNS:
        return {"ok": True, "already_delivered": True, "message": "Key already delivered"}

    order = ORDERS_BY_ID.get(order_id) or PENDING_ORDERS.get(user_id) or {}
    meta = verify_data.get("metadata") or {}
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            meta = {}

    pkgs = get_packages()
    pkg_key = meta.get("pkg_key") or order.get("pkg_key") or "pkg_1d"
    pkg = pkgs.get(pkg_key, DEFAULT_PACKAGES.get(pkg_key, next(iter(pkgs.values()))))

    hours = float(meta.get("hours", order.get("hours", pkg["hours"])))
    max_devices = int(meta.get("max_devices", order.get("max_devices", pkg["max_devices"])))
    plan_title = str(order.get("title") or pkg.get("title") or pkg_key)

    key_res = await generate_mod_key(
        hours=hours,
        max_devices=max_devices,
        note=f"TG:{user_id}|TXN:{txn_key}|ORD:{order_id}",
        prefix="VIPROX",
    )

    if key_res.get("status") == "success" and key_res.get("key"):
        if txn_key:
            DELIVERED_TXNS.add(txn_key)
        if order_id and order_id in ORDERS_BY_ID:
            ORDERS_BY_ID[order_id]["status"] = "COMPLETED"
            ORDERS_BY_ID[order_id]["key"] = key_res["key"]
            if firebase_enabled():
                await fb_put(f"orders/{order_id}", ORDERS_BY_ID[order_id])
        if PENDING_ORDERS.get(user_id, {}).get("order_id") == order_id or not order_id:
            PENDING_ORDERS.pop(user_id, None)

        generated_key = str(key_res["key"])
        password_val = str(key_res.get("password") or generated_key)
        dur_label = "Lifetime" if hours == 0 else f"{hours:g} Hours"

        await record_user_activity(user_id, extra={
            "plan_type": "VIP",
            "vip_plan": plan_title,
            "vip_key": generated_key,
            "vip_password": password_val,
            "vip_devices": max_devices,
            "vip_hours": hours,
            "last_trx": txn_key,
            "vip_activated_at": int(time.time()),
        })

        msg = build_delivery_card(
            plan_title=plan_title,
            generated_key=generated_key,
            password_val=password_val,
            dur_label=dur_label,
            max_devices=max_devices,
            txn_label=txn_key,
            method_label=str(verify_data.get("payment_method") or ""),
            is_free=False,
        )
        await tg_send(chat_id, msg, main_menu_keyboard(user_id))
        return {"ok": True, "key": generated_key, "password": password_val}

    err_msg = key_res.get("message", "Key generation failed")
    await tg_send(chat_id, f"❌ পেমেন্ট ভেরিফাই হয়েছে, কিন্তু Key/পাসওয়ার্ড জেনারেট করতে সমস্যা হয়েছে: <code>{err_msg}</code>")
    return {"ok": False, "message": err_msg}


@app.get("/admin-panel")
@app.get("/panel")
async def serve_admin_panel():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html_path = os.path.join(base_dir, "admin.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h3>admin.html not found</h3>", status_code=404)


@app.get("/admin.html")
@app.get("/admin-panel")
@app.get("/panel")
async def serve_admin_panel():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html_path = os.path.join(base_dir, "admin.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h3>admin.html not found</h3>", status_code=404)


@app.get("/")
async def health():
    await sync_from_firebase()
    return {"status": "ok", "bot": "Vip Rox Mod Bot", "firebase": firebase_enabled()}


@app.get("/success")
@app.get("/cancel")
async def payment_return_page(request: Request):
    await sync_from_firebase(force=True)
    qp = request.query_params
    order_id = (qp.get("order_id") or qp.get("orderId") or qp.get("metadata[order_id]") or "").strip()
    txn_id = (
        qp.get("transactionId")
        or qp.get("transaction_id")
        or qp.get("trx_id")
        or qp.get("payment_id")
        or ""
    ).strip()

    order = ORDERS_BY_ID.get(order_id) or {}
    if not order and order_id and firebase_enabled():
        fb_ord = await fb_get(f"orders/{order_id}")
        if isinstance(fb_ord, dict):
            order = fb_ord
            ORDERS_BY_ID[order_id] = order

    if not txn_id:
        txn_id = str(order.get("txn_id") or order_id or "").strip()

    status_banner = "পেমেন্ট যাচাই করা হচ্ছে..."
    detail_line = f"Order: {order_id or 'N/A'}"
    auto_delivered = False

    if txn_id and get_gw_api_key():
        v_res = await verify_gateway_payment(txn_id)
        v_status = str(v_res.get("status") or v_res.get("payment_status") or "").upper()
        if v_status in ("COMPLETED", "SUCCESS", "PAID") or v_res.get("status") is True:
            user_id = int(order.get("user_id") or DEFAULT_MAIN_ADMIN)
            chat_id = int(order.get("chat_id") or user_id)
            res = await deliver_paid_key(chat_id, user_id, txn_id, v_res, order_id=order_id)
            if res.get("ok"):
                status_banner = "পেমেন্ট সফল! Key ও পাসওয়ার্ড বটে পাঠানো হয়েছে।"
                auto_delivered = True
            else:
                status_banner = f"পেমেন্ট সফল, তবে Key API কনফিগার প্রয়োজন: {res.get('message', '')}"
        else:
            status_banner = "পেমেন্ট সম্পন্ন হলে বটে ফিরে Key/পাসওয়ার্ড বুঝে নিন অথবা TrxID দিয়ে ভেরিফাই করুন।"

    tg_web_link = f"https://t.me/{BOT_USERNAME}" if BOT_USERNAME else "https://t.me/"

    html = f"""<!DOCTYPE html>
<html lang="bn">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Vɪᴘ Rᴏx Mᴏᴅ — Payment Status</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    body {{
      margin: 0; font-family: system-ui, -apple-system, sans-serif;
      background: #070b14; color: #f1f5f9;
      display: flex; align-items: center; justify-content: center; min-height: 100vh; padding: 20px;
    }}
    .card {{
      width: 100%; max-width: 420px; background: rgba(15, 23, 42, 0.92);
      border: 1px solid rgba(56, 189, 248, 0.25); border-radius: 18px;
      padding: 24px; text-align: center; box-shadow: 0 20px 50px rgba(0,0,0,0.5);
    }}
    h2 {{ margin: 0 0 10px; color: #38bdf8; font-size: 20px; }}
    p {{ margin: 8px 0; color: #cbd5e1; font-size: 14px; line-height: 1.5; }}
    .meta {{ font-size: 12px; color: #94a3b8; margin-top: 12px; word-break: break-all; }}
    .btn {{
      display: block; width: 100%; box-sizing: border-box; margin-top: 18px;
      padding: 13px 16px; border: 0; border-radius: 12px; cursor: pointer;
      background: linear-gradient(135deg, #06b6d4, #6366f1); color: #fff;
      text-decoration: none; font-weight: 700; font-size: 15px;
    }}
  </style>
</head>
<body>
  <div class="card">
    <h2>Vɪᴘ Rᴏx Mᴏᴅ</h2>
    <p>{status_banner}</p>
    <div class="meta">{detail_line}</div>
    <a class="btn" id="backBotBtn" href="{tg_web_link}" target="_top">⬅️ বটে ফিরে যান</a>
  </div>
  <script>
    const webBotUrl = "{tg_web_link}";
    function returnToBot(e) {{
      try {{
        if (window.Telegram && window.Telegram.WebApp) {{
          window.Telegram.WebApp.ready();
          window.Telegram.WebApp.close();
          setTimeout(function() {{
            if (window.top) {{ window.top.location.href = webBotUrl; }}
            else {{ window.location.href = webBotUrl; }}
          }}, 250);
          return;
        }}
      }} catch (_) {{}}
      if (e) e.preventDefault();
      if (window.top) {{ window.top.location.href = webBotUrl; }}
      else {{ window.location.href = webBotUrl; }}
    }}
    document.getElementById("backBotBtn").addEventListener("click", returnToBot);
  </script>
</body>
</html>"""
    return HTMLResponse(html)


@app.post("/api/payment/callback")
@app.post("/")
@app.post("/api/webhook")
@app.post("/api/webhook.py")
async def telegram_webhook(request: Request):
    await sync_from_firebase(force=True)
    payload = await request.json()

    if "message" not in payload and "callback_query" not in payload:
        meta = payload.get("metadata") or payload.get("meta_data") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:
                meta = {}
        order_id = str(payload.get("order_id") or meta.get("order_id") or "").strip()
        txn_id = str(
            payload.get("transaction_id")
            or payload.get("transactionId")
            or payload.get("trx_id")
            or order_id
            or ""
        ).strip()
        status_val = str(payload.get("status") or payload.get("payment_status") or "").upper()
        order = ORDERS_BY_ID.get(order_id) or {}
        if order_id and txn_id and order_id in ORDERS_BY_ID:
            ORDERS_BY_ID[order_id]["txn_id"] = txn_id

        if status_val in ("COMPLETED", "SUCCESS", "PAID", "1", "TRUE") and (order or meta):
            user_id = int(order.get("user_id") or meta.get("tg_user_id") or DEFAULT_MAIN_ADMIN)
            chat_id = int(order.get("chat_id") or meta.get("tg_chat_id") or user_id)
            await deliver_paid_key(chat_id, user_id, txn_id, payload, order_id=order_id)
        return JSONResponse({"ok": True})

    update = payload

    if "message" in update:
        msg = update["message"]
        chat_id = msg["chat"]["id"]
        user = msg.get("from", {})
        user_id = user.get("id")
        username = user.get("username") or ""
        first_name = user.get("first_name") or username or "Player"
        text = (msg.get("text") or "").strip()

        await record_user_activity(user_id, username=username, first_name=first_name)

        if is_maintenance_on() and not is_admin(user_id):
            await tg_send(chat_id, "🛠️ <b>Vɪᴘ Rᴏx Mᴏᴅ</b> বর্তমানে মেইনটেন্যান্সে আছে। কিছুক্ষণ পর আবার চেষ্টা করুন।")
            return JSONResponse({"ok": True})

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
                await tg_send(chat_id, "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ — Admin Suite</b>\nনিচের বাটন থেকে অ্যাডমিন, প্ল্যান ও গেটওয়ে কন্ট্রোল করুন:", admin_panel_keyboard())

        elif text.startswith("/addadmin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ শুধুমাত্র অ্যাডমিনরা নতুন অ্যাডমিন যুক্ত করতে পারবেন।")
            else:
                parts = text.split(maxsplit=1)
                if len(parts) < 2 or not parts[1].strip().isdigit():
                    await tg_send(chat_id, "ব্যবহার: <code>/addadmin USER_ID</code>")
                else:
                    ok_add, resp_msg = add_admin_id(int(parts[1].strip()))
                    if ok_add:
                        await save_admins_to_firebase()
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

        elif text.startswith("/deladmin") or text.startswith("/removeadmin"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ শুধুমাত্র অ্যাডমিনরা অ্যাডমিন রিমুভ করতে পারবেন।")
            else:
                parts = text.split(maxsplit=1)
                if len(parts) < 2 or not parts[1].strip().isdigit():
                    await tg_send(chat_id, "ব্যবহার: <code>/deladmin USER_ID</code>")
                else:
                    ok_rem, resp_msg = remove_admin_id(int(parts[1].strip()))
                    if ok_rem:
                        await save_admins_to_firebase()
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

        elif text.startswith("/admins"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ শুধুমাত্র অ্যাডমিনরা এই লিস্ট দেখতে পারবেন।")
            else:
                await tg_send(chat_id, format_admin_list(), admin_panel_keyboard())

        elif is_admin(user_id) and user_id in ADMIN_AWAITING:
            state = ADMIN_AWAITING.pop(user_id)
            mode = state.get("mode")
            if mode == "add_admin":
                if not text.isdigit():
                    await tg_send(chat_id, "❌ সঠিক সংখ্যার Telegram User ID দিন।", admin_panel_keyboard())
                else:
                    ok_add, resp_msg = add_admin_id(int(text))
                    if ok_add:
                        await save_admins_to_firebase()
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

            elif mode == "remove_admin":
                if not text.isdigit():
                    await tg_send(chat_id, "❌ সঠিক সংখ্যার Telegram User ID দিন।", admin_panel_keyboard())
                else:
                    ok_rem, resp_msg = remove_admin_id(int(text))
                    if ok_rem:
                        await save_admins_to_firebase()
                    await tg_send(chat_id, resp_msg, admin_panel_keyboard())

            elif mode == "set_gw_key":
                new_gw = text.strip()
                RUNTIME_CONFIG["gw_api_key"] = new_gw
                await save_gw_key_to_firebase(new_gw)
                await tg_send(chat_id, "🔑 Gateway API-KEY সফলভাবে আপডেট ও সেভ করা হয়েছে।", admin_panel_keyboard())

            elif mode == "edit_pkg":
                pkg_key = state.get("pkg_key", "")
                pkgs = get_packages()
                cur = pkgs.get(pkg_key)
                if not cur:
                    await tg_send(chat_id, "❌ প্ল্যান পাওয়া যায়নি।", edit_plans_keyboard())
                else:
                    ok, msg_txt, new_pkg = parse_plan_update_text(text, cur)
                    if not ok or not new_pkg:
                        await tg_send(chat_id, msg_txt, edit_plans_keyboard())
                    else:
                        pkgs[pkg_key] = new_pkg
                        await save_packages_to_firebase()
                        dur_txt = "Lifetime" if new_pkg["hours"] == 0 else f"{new_pkg['hours']:g} Hours"
                        await tg_send(
                            chat_id,
                            f"{msg_txt}\n\n"
                            f"📦 <b>Plan:</b> <b>{new_pkg['title']}</b>\n"
                            f"💰 <b>Price:</b> <b>৳{new_pkg['amount']}</b>\n"
                            f"⏳ <b>Duration:</b> <b>{dur_txt}</b>\n"
                            f"📱 <b>Devices:</b> <b>{new_pkg['max_devices']}</b>",
                            edit_plans_keyboard(),
                        )

        elif text.startswith("/givekey"):
            if not is_admin(user_id):
                await tg_send(chat_id, "🛡️ শুধুমাত্র অ্যাডমিনরা এই কমান্ড ব্যবহার করতে পারবেন।")
            else:
                parts = text.split()
                if len(parts) < 2 or not parts[1].isdigit():
                    await tg_send(chat_id, "ব্যবহার: <code>/givekey USER_ID [HOURS] [DEVICES]</code>\nউদাহরণ: <code>/givekey 6318555908 24 1</code>")
                else:
                    target_uid = int(parts[1])
                    hrs = float(parts[2]) if len(parts) >= 3 else 24.0
                    devs = int(float(parts[3])) if len(parts) >= 4 else 1
                    await deliver_paid_key(
                        chat_id=target_uid,
                        user_id=target_uid,
                        txn_id=f"MANUAL-{int(time.time())}",
                        verify_data={"status": "COMPLETED", "hours": hrs, "max_devices": devs, "payment_method": "Manual Admin"},
                    )
                    await tg_send(chat_id, f"✅ ইউজার <code>{target_uid}</code>-এর জন্য Key পাঠানো হয়েছে।")

        elif text.startswith("/verify"):
            parts = text.split(maxsplit=1)
            if len(parts) < 2 or not parts[1].strip():
                await tg_send(chat_id, "ব্যবহার: <code>/verify TRANSACTION_ID</code>")
            else:
                txn_id = parts[1].strip()
                v_res = await verify_gateway_payment(txn_id)
                status = str(v_res.get("status") or v_res.get("payment_status") or "").upper()
                if status in ("COMPLETED", "SUCCESS", "PAID") or v_res.get("status") is True:
                    await deliver_paid_key(chat_id, user_id, txn_id, v_res)
                elif status == "PENDING":
                    await tg_send(chat_id, f"⏳ Transaction <code>{txn_id}</code> এখনও <b>PENDING</b> আছে। কিছুক্ষণ পর আবার চেষ্টা করুন।")
                else:
                    err = v_res.get("message") or "Invalid transaction or verification failed"
                    await tg_send(chat_id, f"❌ ভেরিফাই হয়নি: <code>{err}</code>")

        elif text and not text.startswith("/") and (
            (user_id in PENDING_ORDERS and PENDING_ORDERS[user_id].get("awaiting_trx"))
            or (len(text.strip()) >= 8 and text.strip().replace("-", "").replace("_", "").isalnum() and " " not in text.strip())
        ):
            txn_id = text.strip()
            v_res = await verify_gateway_payment(txn_id)
            status = str(v_res.get("status") or v_res.get("payment_status") or "").upper()
            if status in ("COMPLETED", "SUCCESS", "PAID") or v_res.get("status") is True:
                await deliver_paid_key(chat_id, user_id, txn_id, v_res)
            else:
                err = v_res.get("message") or status or "Not completed"
                await tg_send(chat_id, f"❌ যাচাই করা যায়নি (<code>{err}</code>)। সঠিক Transaction ID দিন বা <code>/verify TrxID</code> লিখুন।")

    elif "callback_query" in update:
        cq = update["callback_query"]
        cq_id = cq["id"]
        user = cq.get("from", {})
        user_id = user.get("id")
        username = user.get("username") or ""
        first_name = user.get("first_name") or username or "Player"
        chat_id = cq["message"]["chat"]["id"]
        data = cq.get("data", "")

        await record_user_activity(user_id, username=username, first_name=first_name)

        if is_maintenance_on() and not is_admin(user_id):
            await tg_answer_callback(cq_id, "বট বর্তমানে মেইনটেন্যান্সে আছে!", show_alert=True)
            return JSONResponse({"ok": True})

        if data == "back_menu":
            ADMIN_AWAITING.pop(user_id, None)
            await tg_answer_callback(cq_id)
            await tg_send(chat_id, build_welcome_message(first_name), main_menu_keyboard(user_id))

        elif data == "panel_info":
            await tg_answer_callback(cq_id)
            desc_txt = str(RUNTIME_CONFIG.get("panel_description") or DEFAULT_PANEL_DESCRIPTION)
            setup_url = str(RUNTIME_CONFIG.get("setup_video_url") or "").strip()
            sup_url = str(RUNTIME_CONFIG.get("support_url") or "").strip()
            f_url = str(RUNTIME_CONFIG.get("file_url") or "").strip()

            btn_rows = []
            if setup_url.startswith("http"):
                btn_rows.append([{"text": "🎬 Setup Video", "url": setup_url}])
            if sup_url.startswith("http"):
                btn_rows.append([{"text": "💬 Support Group", "url": sup_url}])
            if f_url.startswith("http"):
                btn_rows.append([{"text": "📦 Download File", "url": f_url}])
            btn_rows.append([{"text": "⬅️ Main Menu", "callback_data": "back_menu"}])

            await tg_send(chat_id, desc_txt, {"inline_keyboard": btn_rows})

        elif data == "admin_panel":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "শুধুমাত্র অ্যাডমিনদের জন্য!", show_alert=True)
            else:
                ADMIN_AWAITING.pop(user_id, None)
                await tg_answer_callback(cq_id)
                await tg_send(chat_id, "👑 <b>Vɪᴘ Rᴏx Mᴏᴅ — Admin Suite</b>\nনিচের বাটন থেকে অ্যাডমিন, প্ল্যান ও গেটওয়ে কন্ট্রোল করুন:", admin_panel_keyboard())

        elif data == "adm_edit_plans":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                await tg_send(
                    chat_id,
                    "🛠️ <b>Plan Editor</b>\nযে প্ল্যানের দাম, নাম, মেয়াদ বা ডিভাইস বদলাতে চান সেটা বেছে নিন:",
                    edit_plans_keyboard(),
                )

        elif data.startswith("editpkg_"):
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                pkg_key = data.replace("editpkg_", "", 1)
                cur = get_packages().get(pkg_key)
                if not cur:
                    await tg_answer_callback(cq_id, "প্ল্যান পাওয়া যায়নি", show_alert=True)
                else:
                    await tg_answer_callback(cq_id)
                    ADMIN_AWAITING[user_id] = {"mode": "edit_pkg", "pkg_key": pkg_key}
                    await tg_send(
                        chat_id,
                        f"✏️ <b>Editing Plan:</b> <code>{pkg_key}</code>\n"
                        f"বর্তমান: <b>{cur.get('title')}</b> • <b>৳{cur.get('amount')}</b> • <b>{cur.get('hours')}h</b> • <b>{cur.get('max_devices')} Devices</b>\n\n"
                        "নতুন তথ্য পাঠান এই ফরম্যাটে:\n"
                        "<code>নাম | টাকা | ঘণ্টা | ডিভাইস</code>\n"
                        "<i>উদাহরণ: 24 Hours • 1 Device | 30 | 24 | 1</i>",
                    )

        elif data == "reset_plans":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                RUNTIME_CONFIG["packages"] = {k: dict(v) for k, v in DEFAULT_PACKAGES.items()}
                await save_packages_to_firebase()
                await tg_answer_callback(cq_id, "ডিফল্ট প্ল্যান রিসেট হয়েছে", show_alert=True)
                await tg_send(chat_id, "🔄 সব প্ল্যান ডিফল্ট অবস্থায় রিসেট করা হয়েছে।", edit_plans_keyboard())

        elif data == "adm_add":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                ADMIN_AWAITING[user_id] = {"mode": "add_admin"}
                await tg_send(chat_id, "➕ যে ইউজারকে অ্যাডমিন যুক্ত করতে চান তার <b>Telegram User ID</b> পাঠান অথবা <code>/addadmin ID</code> লিখুন।")

        elif data == "adm_remove":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                ADMIN_AWAITING[user_id] = {"mode": "remove_admin"}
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
                ADMIN_AWAITING[user_id] = {"mode": "set_gw_key"}
                await tg_send(chat_id, "🔑 নতুন <b>Gateway API-KEY</b> পাঠান:")

        elif data == "adm_status":
            if not is_admin(user_id):
                await tg_answer_callback(cq_id, "Permission denied!", show_alert=True)
            else:
                await tg_answer_callback(cq_id)
                gw_set = "✅ Active" if get_gw_api_key() else "❌ Not Set"
                key_api_set = "✅ Active" if (get_key_api_url() and get_key_api_key()) else "❌ Not Set"
                fb_set = "✅ Connected" if firebase_enabled() else "⚠️ Memory Only"
                cd_h = get_free_cooldown_hours()
                status_text = (
                    "📊 <b>System Telemetry</b> 💎\n\n"
                    f"🔥 <b>Firebase DB:</b> <b>{fb_set}</b>\n"
                    f"🎟️ <b>Free Cooldown:</b> <b>{cd_h:g} Hours</b>\n"
                    f"👑 <b>Total Admins:</b> <b>{len(ADMINS)}</b>\n"
                    f"📦 <b>Active Plans:</b> <b>{len(get_packages())}</b>\n"
                    f"🔑 <b>Gateway API:</b> <b>{gw_set}</b>\n"
                    f"⚙️ <b>Key Generator API:</b> <b>{key_api_set}</b>\n"
                    f"🧾 <b>Delivered Keys:</b> <b>{len(DELIVERED_TXNS)}</b>"
                )
                await tg_send(chat_id, status_text, admin_panel_keyboard())

        elif data == "free_claim":
            cd_hours = get_free_cooldown_hours()
            cooldown_sec = cd_hours * 3600.0
            last_claim = await get_last_free_claim_ts(user_id)
            elapsed = time.time() - last_claim
            if cooldown_sec > 0 and last_claim > 0 and elapsed < cooldown_sec:
                rem_sec = int(cooldown_sec - elapsed)
                rem_h = rem_sec // 3600
                rem_m = (rem_sec % 3600) // 60
                await tg_answer_callback(
                    cq_id,
                    f"প্রতি {cd_hours:g} ঘণ্টায় একবার ফ্রি ট্রায়াল নেওয়া যায়! আর {rem_h}h {rem_m}m বাকি।",
                    show_alert=True,
                )
            else:
                await tg_answer_callback(cq_id, "Trial Key তৈরি হচ্ছে...")
                f_hours = get_free_hours()
                f_devs = get_free_max_devices()
                res = await generate_mod_key(
                    hours=f_hours,
                    max_devices=f_devs,
                    note=f"FREE:{user_id}",
                    prefix=FREE_PREFIX,
                )
                if res.get("status") == "success" and res.get("key"):
                    now_ts = time.time()
                    USER_FREE_CLAIMS[user_id] = now_ts
                    await record_user_activity(user_id, extra={
                        "plan_type": "FREE",
                        "free_key": str(res["key"]),
                        "free_hours": f_hours,
                        "free_claimed_at": int(now_ts),
                    })
                    msg = build_delivery_card(
                        plan_title="Free Trial",
                        generated_key=str(res["key"]),
                        password_val="",
                        dur_label=f"{f_hours:g} Hours",
                        max_devices=f_devs,
                        is_free=True,
                    )
                    await tg_send(chat_id, msg, main_menu_keyboard(user_id))
                else:
                    await tg_send(chat_id, f"❌ Trial Key তৈরি করা যায়নি: <code>{res.get('message', 'Error')}</code>")

        elif data == "buy_menu":
            await tg_answer_callback(cq_id)
            await tg_send(chat_id, "💎 <b>Select Your Premium Package:</b>", packages_keyboard())

        elif data.startswith("select_"):
            pkg_key = data.replace("select_", "", 1)
            pkg = get_packages().get(pkg_key)
            if not pkg:
                await tg_answer_callback(cq_id, "প্যাকেজ পাওয়া যায়নি", show_alert=True)
            else:
                await tg_answer_callback(cq_id, "Invoice তৈরি হচ্ছে...")
                gw_res = await create_gateway_payment(user_id, chat_id, username, pkg_key, pkg)
                if gw_res.get("status") is True and gw_res.get("payment_url"):
                    order_id = gw_res.get("order_id", "-")
                    pay_url = gw_res["payment_url"]
                    msg = (
                        "💳 <b>Premium Invoice Generated</b> 💎\n\n"
                        f"{pkg.get('badge', '💎')} <b>Package:</b> <b>{pkg['title']}</b>\n"
                        f"💰 <b>Amount:</b> <b>৳{pkg['amount']}</b>\n"
                        f"📱 <b>Devices:</b> <b>{pkg['max_devices']} Devices</b>\n"
                        f"🆔 <b>Order ID:</b> <code>{order_id}</code>\n\n"
                        f"নিচের <b>Pay Now</b> বাটনে গিয়ে ঠিক <b>৳{pkg['amount']}</b> পেমেন্ট সম্পন্ন করুন। পেমেন্ট শেষ হলে স্বয়ংক্রিয়ভাবে Key ও পাসওয়ার্ড বটে চলে আসবে।"
                    )
                    markup = {
                        "inline_keyboard": [
                            [{"text": f"🚀 Pay Now (৳{pkg['amount']})", "web_app": {"url": pay_url}}],
                            [{"text": "💠 Verify TrxID (Manual)", "callback_data": "ask_verify"}],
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
            await tg_send(chat_id, "💠 পেমেন্ট পেজে আটকে গেলে বা অটো না আসলে আপনার <b>Transaction ID</b> (যেমন <code>NFIFZ0159772</code>) সরাসরি পাঠান অথবা <code>/verify TRANSACTION_ID</code> লিখুন।")

    return JSONResponse({"ok": True})
