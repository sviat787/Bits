# app.py — Telegram-бот приватного NFT-обмена (эскроу) с админ-панелью
# Владелец: @sviat787
# Требования: python 3.10+, aiogram 3.13+, aiohttp, aiosqlite
# Установка: pip install aiogram==3.13.1 aiohttp aiosqlite

import asyncio
import re
import time
import aiohttp
import aiosqlite
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand, BotCommandScopeDefault,
)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ===================== КОНФИГ =====================
BOT_TOKEN = "ВСТАВЬ_ТОКЕН_БОТА"
API_BASE  = "https://api.example-nft.local"
API_KEY   = "ВСТАВЬ_API_KEY"

# Владелец задаётся по username. При первом /start владельца он получит роль owner.
OWNER_USERNAME  = "sviat787"      # без @
ESCROW_TTL_SEC  = 900             # 15 мин
RATE_LIMIT_SEC  = 3
MAX_URL_PER_DAY = 50
DB_PATH         = "bot.db"

URL_RE = re.compile(r"https?://\S+")

# ===================== БОТ =====================
bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher(storage=MemoryStorage())

# ===================== FSM =====================
class AdminSG(StatesGroup):
    add_admin         = State()
    remove_admin      = State()
    broadcast_text    = State()
    broadcast_confirm = State()
    set_limit         = State()
    set_ttl           = State()
    block_user        = State()
    unblock_user      = State()

# ===================== БД =====================
async def db_init():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            role TEXT DEFAULT 'user',
            is_blocked INTEGER DEFAULT 0,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS offers (
            offer_id TEXT PRIMARY KEY,
            owner_id INTEGER,
            nft_url TEXT,
            claim_url TEXT,
            status TEXT,
            counter_nft_url TEXT,
            created_at INTEGER,
            expires_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS stats (
            user_id INTEGER,
            day TEXT,
            offers INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, day)
        );
        """)
        await db.commit()

async def db_get_user(uid: int) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id=?", (uid,))
        row = await cur.fetchone()
        return dict(row) if row else None

async def db_get_user_by_username(username: str) -> Optional[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM users WHERE LOWER(username)=LOWER(?)", (username.lstrip("@"),)
        )
        row = await cur.fetchone()
        return dict(row) if row else None

async def db_upsert_user(uid: int, username: str, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO users(user_id, username, first_name, created_at) VALUES(?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name",
            (uid, (username or "").lstrip("@"), first_name or "", int(time.time())),
        )
        await db.commit()

async def db_set_role(uid: int, role: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET role=? WHERE user_id=?", (role, uid))
        await db.commit()

async def db_set_blocked(uid: int, blocked: bool):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET is_blocked=? WHERE user_id=?", (int(blocked), uid))
        await db.commit()

async def db_list_admins() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM users WHERE role IN ('owner','admin') ORDER BY role, user_id"
        )
        return [dict(r) for r in await cur.fetchall()]

async def db_get_setting(key: str, default: str) -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = await cur.fetchone()
        return row[0] if row else default

async def db_set_setting(key: str, value: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        await db.commit()

async def db_save_offer(offer: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO offers(offer_id, owner_id, nft_url, claim_url, status, created_at, expires_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (offer["offer_id"], offer["owner_id"], offer["nft_url"], offer["claim_url"],
             offer.get("status", "pending"), int(time.time()), offer["expires_at"]),
        )
        await db.commit()

async def db_update_offer_status(offer_id: str, status: str, counter_nft_url: str = ""):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE offers SET status=?, counter_nft_url=? WHERE offer_id=?",
            (status, counter_nft_url, offer_id),
        )
        await db.commit()

async def db_user_offers_today(uid: int) -> int:
    day = time.strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT offers FROM stats WHERE user_id=? AND day=?", (uid, day)
        )
        r = await cur.fetchone()
        return r[0] if r else 0

async def db_inc_user_offers(uid: int):
    day = time.strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO stats(user_id, day, offers) VALUES(?,?,1) "
            "ON CONFLICT(user_id, day) DO UPDATE SET offers = offers + 1",
            (uid, day),
        )
        await db.commit()

async def db_stats() -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async def one(q):
            cur = await db.execute(q)
            return (await cur.fetchone())[0]
        return dict(
            users=await one("SELECT COUNT(*) FROM users"),
            offers=await one("SELECT COUNT(*) FROM offers"),
            swapped=await one("SELECT COUNT(*) FROM offers WHERE status='swapped'"),
            expired=await one("SELECT COUNT(*) FROM offers WHERE status='expired'"),
            cancelled=await one("SELECT COUNT(*) FROM offers WHERE status='cancelled'"),
            pending=await one("SELECT COUNT(*) FROM offers WHERE status='pending'"),
        )

# ===================== РОЛИ =====================
async def get_role(uid: int, username: str | None = None) -> str:
    u = await db_get_user(uid)
    if u and u["role"] == "owner":
        return "owner"
    # Если username совпадает с OWNER_USERNAME — назначаем owner на лету.
    uname = (username or (u["username"] if u else "") or "").lstrip("@").lower()
    if uname == OWNER_USERNAME.lower():
        if u:
            await db_set_role(uid, "owner")
        return "owner"
    return u["role"] if u else "user"

async def is_admin(uid: int, username: str | None = None) -> bool:
    return await get_role(uid, username) in ("owner", "admin")

async def is_owner(uid: int, username: str | None = None) -> bool:
    return await get_role(uid, username) == "owner"

async def check_access(message: Message) -> bool:
    u = await db_get_user(message.from_user.id)
    if u and u["is_blocked"]:
        await message.answer("🚫 Ты заблокирован. Обратись к администратору.")
        return False
    return True

# ===================== АНТИФЛУД =====================
_last_action: dict[int, float] = {}

def rate_limited(uid: int) -> bool:
    now = time.time()
    if now - _last_action.get(uid, 0) < RATE_LIMIT_SEC:
        return True
    _last_action[uid] = now
    return False

# ===================== API =====================
async def api_create_escrow(owner_id: int, nft_url: str, ttl_sec: int) -> dict:
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    async with aiohttp.ClientSession() as s:
        async with s.post(f"{API_BASE}/escrow/offers",
                          json={"owner_id": owner_id, "nft_url": nft_url, "ttl_sec": ttl_sec},
                          headers=headers) as r:
            r.raise_for_status()
            return await r.json()

async def api_get_escrow(offer_id: str) -> dict:
    headers = {"Authorization": f"Bearer {API_KEY}"}
    async with aiohttp.ClientSession() as s:
        async with s.get(f"{API_BASE}/escrow/offers/{offer_id}", headers=headers) as r:
            r.raise_for_status()
            return await r.json()

async def api_cancel_escrow(offer_id: str) -> dict:
    headers = {"Authorization": f"Bearer {API_KEY}"}
    async with aiohttp.ClientSession() as s:
        async with s.post(f"{API_BASE}/escrow/offers/{offer_id}/cancel", headers=headers) as r:
            r.raise_for_status()
            return await r.json()

# ===================== КЛАВИАТУРЫ =====================
def main_menu_kb(admin_flag: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🆕 Новый обмен", callback_data="menu_new")],
        [InlineKeyboardButton(text="📄 Мои офферы", callback_data="menu_my")],
        [InlineKeyboardButton(text="ℹ️ Помощь", callback_data="menu_help")],
    ]
    if admin_flag:
        rows.append([InlineKeyboardButton(text="🛠 Админ-панель", callback_data="adm_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def admin_menu_kb(owner_flag: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
        [InlineKeyboardButton(text="👥 Админы", callback_data="adm_admins")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="adm_broadcast")],
        [InlineKeyboardButton(text="⚙️ Настройки", callback_data="adm_settings")],
        [InlineKeyboardButton(text="🚫 Блокировки", callback_data="adm_blocks")],
    ]
    if owner_flag:
        rows.insert(2, [InlineKeyboardButton(text="➕ Назначить админа", callback_data="adm_add_admin")])
        rows.insert(3, [InlineKeyboardButton(text="➖ Снять админа", callback_data="adm_rm_admin")])
    rows.append([InlineKeyboardButton(text="🔙 Назад", callback_data="menu_back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

# ===================== МЕНЮ КОМАНД =====================
async def set_commands():
    await bot.set_my_commands([
        BotCommand(command="start",  description="Главное меню"),
        BotCommand(command="menu",   description="Меню"),
        BotCommand(command="status", description="Статус оффера"),
        BotCommand(command="cancel", description="Отменить оффер"),
        BotCommand(command="admin",  description="Админ-панель"),
        BotCommand(command="help",   description="Помощь"),
    ], scope=BotCommandScopeDefault())

# ===================== СТАРТ =====================
@dp.message(CommandStart())
async def cmd_start(message: Message):
    await db_upsert_user(message.from_user.id,
                         message.from_user.username or "",
                         message.from_user.first_name or "")
    # Автоназначение владельца по username
    role = await get_role(message.from_user.id, message.from_user.username)
    if role == "owner":
        await db_set_role(message.from_user.id, "owner")

    if not await check_access(message):
        return

    adm = await is_admin(message.from_user.id, message.from_user.username)
    await message.answer(
        "👋 <b>Приватный NFT-обмен (эскроу)</b>\n\n"
        "Как работает:\n"
        "1. Пришли ссылку на NFT — он <b>блокируется в эскроу</b>.\n"
        "2. Бот выдаёт <b>claim-ссылку</b> — перекинь другу.\n"
        "3. Друг открывает ссылку и присылает свой NFT — тоже в эскроу.\n"
        "4. Бэкенд <b>атомарно меняет</b> NFT.\n"
        f"5. Таймаут {ESCROW_TTL_SEC // 60} мин — эскроу вернёт NFT.\n\n"
        "Выбери действие:",
        reply_markup=main_menu_kb(adm),
    )

@dp.message(Command("menu"))
async def cmd_menu(message: Message):
    if not await check_access(message):
        return
    adm = await is_admin(message.from_user.id, message.from_user.username)
    await message.answer("📋 <b>Главное меню</b>", reply_markup=main_menu_kb(adm))

@dp.message(Command("help"))
async def cmd_help(message: Message):
    if not await check_access(message):
        return
    adm = await is_admin(message.from_user.id, message.from_user.username)
    text = (
        "ℹ️ <b>Помощь</b>\n\n"
        "• <b>Новый обмен</b> — пришли ссылку на NFT.\n"
        "• <b>Мои офферы</b> — список офферов.\n"
        "• <b>/status</b> — статус последнего оффера.\n"
        "• <b>/cancel</b> — отменить и вернуть NFT.\n"
    )
    if adm:
        text += "\n• <b>/admin</b> — админ-панель.\n"
    await message.answer(text)

@dp.callback_query(F.data == "menu_back")
async def cb_menu_back(cq: CallbackQuery):
    adm = await is_admin(cq.from_user.id, cq.from_user.username)
    await cq.message.edit_text("📋 <b>Главное меню</b>", reply_markup=main_menu_kb(adm))
    await cq.answer()

@dp.callback_query(F.data == "menu_help")
async def cb_menu_help(cq: CallbackQuery):
    await cq.answer()
    await cmd_help(cq.message)

@dp.callback_query(F.data == "menu_new")
async def cb_menu_new(cq: CallbackQuery):
    await cq.answer()
    await cq.message.answer("🔗 Пришли ссылку на свой NFT:")

@dp.callback_query(F.data == "menu_my")
async def cb_menu_my(cq: CallbackQuery):
    await cq.answer()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM offers WHERE owner_id=? ORDER BY created_at DESC LIMIT 10",
            (cq.from_user.id,),
        )
        rows = await cur.fetchall()
    if not rows:
        await cq.message.answer("У тебя пока нет офферов.")
        return
    text = "📄 <b>Последние офферы:</b>\n\n"
    for r in rows:
        text += f"• <code>{r['offer_id']}</code> — <b>{r['status']}</b>\n"
    await cq.message.answer(text)

# ===================== ПРИЁМ NFT-ССЫЛКИ =====================
@dp.message(F.text.regexp(URL_RE))
async def handle_nft_url(message: Message):
    if not await check_access(message):
        return
    if rate_limited(message.from_user.id):
        await message.answer("⏳ Слишком часто. Подожди пару секунд.")
        return

    ttl = int(await db_get_setting("ttl", str(ESCROW_TTL_SEC)))
    max_day = int(await db_get_setting("max_url_per_day", str(MAX_URL_PER_DAY)))
    today = await db_user_offers_today(message.from_user.id)
    if today >= max_day:
        await message.answer(f"🚫 Лимит {max_day} офферов в сутки исчерпан.")
        return

    url = URL_RE.search(message.text).group(0)
    await message.answer("⏳ Блокирую NFT в эскроу...")
    try:
        offer = await api_create_escrow(message.from_user.id, url, ttl)
    except Exception as e:
        await message.answer(f"❌ Ошибка API: <code>{e}</code>")
        return

    await db_save_offer({
        "offer_id": offer["offer_id"],
        "owner_id": message.from_user.id,
        "nft_url": url,
        "claim_url": offer["claim_url"],
        "expires_at": offer.get("expires_at", int(time.time()) + ttl),
    })
    await db_inc_user_offers(message.from_user.id)

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔗 Открыть claim-ссылку", url=offer["claim_url"])
    ]])
    await message.answer(
        "✅ NFT заблокирован в эскроу.\n\n"
        f"Claim-ссылка:\n<code>{offer['claim_url']}</code>\n\n"
        "Перекинь её другу. Как только он пришлёт свой NFT — обмен произойдёт автоматически.\n"
        "Команды: /status, /cancel",
        reply_markup=kb,
    )

# ===================== СТАТУС / ОТМЕНА =====================
@dp.message(Command("status"))
async def cmd_status(message: Message):
    if not await check_access(message):
        return
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM offers WHERE owner_id=? ORDER BY created_at DESC LIMIT 1",
            (message.from_user.id,),
        )
        r = await cur.fetchone()
    if not r:
        await message.answer("Нет активных офферов.")
        return
    try:
        info = await api_get_escrow(r["offer_id"])
        status = info.get("status", r["status"])
        await db_update_offer_status(r["offer_id"], status, info.get("counter_nft_url") or "")
    except Exception:
        status = r["status"]

    lines = [
        f"📄 Оффер: <code>{r['offer_id']}</code>",
        f"Статус: <b>{status}</b>",
        f"Твой NFT: <code>{r['nft_url']}</code>",
    ]
    if r["counter_nft_url"]:
        lines.append(f"Встречный NFT: <code>{r['counter_nft_url']}</code>")
    if status == "pending":
        rem = max(0, r["expires_at"] - int(time.time()))
        lines.append(f"⏳ Осталось: {rem // 60} мин {rem % 60} сек.")
    await message.answer("\n".join(lines))

@dp.message(Command("cancel"))
async def cmd_cancel(message: Message):
    if not await check_access(message):
        return
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM offers WHERE owner_id=? AND status='pending' "
            "ORDER BY created_at DESC LIMIT 1",
            (message.from_user.id,),
        )
        r = await cur.fetchone()
    if not r:
        await message.answer("Нет активных офферов для отмены.")
        return
    try:
        await api_cancel_escrow(r["offer_id"])
        await db_update_offer_status(r["offer_id"], "cancelled")
    except Exception as e:
        await message.answer(f"❌ Ошибка API: <code>{e}</code>")
        return
    await message.answer("↩️ Оффер отменён, NFT возвращён.")

# ===================== АДМИН-ПАНЕЛЬ =====================
@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    if not await is_admin(message.from_user.id, message.from_user.username):
        await message.answer("🚫 Только для администраторов.")
        return
    owner = await is_owner(message.from_user.id, message.from_user.username)
    await message.answer("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb(owner))

@dp.callback_query(F.data == "adm_menu")
async def cb_adm_menu(cq: CallbackQuery):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    owner = await is_owner(cq.from_user.id, cq.from_user.username)
    await cq.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb(owner))
    await cq.answer()

@dp.callback_query(F.data == "adm_stats")
async def cb_adm_stats(cq: CallbackQuery):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    s = await db_stats()
    await cq.message.answer(
        "📊 <b>Статистика</b>\n\n"
        f"👤 Пользователей: <b>{s['users']}</b>\n"
        f"📦 Всего офферов: <b>{s['offers']}</b>\n"
        f"✅ Обменов: <b>{s['swapped']}</b>\n"
        f"⏳ Ожидают: <b>{s['pending']}</b>\n"
        f"⌛ Истекли: <b>{s['expired']}</b>\n"
        f"↩️ Отменены: <b>{s['cancelled']}</b>"
    )
    await cq.answer()

@dp.callback_query(F.data == "adm_admins")
async def cb_adm_admins(cq: CallbackQuery):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    admins = await db_list_admins()
    text = "👥 <b>Администраторы</b>\n\n"
    for a in admins:
        text += f"• <code>{a['user_id']}</code> @{a['username'] or '—'} — <b>{a['role']}</b>\n"
    text += f"\n👑 Владелец: @{OWNER_USERNAME}"
    await cq.message.answer(text)
    await cq.answer()

# ---- Назначение/снятие админов (только владелец) ----
@dp.callback_query(F.data == "adm_add_admin")
async def cb_adm_add_admin(cq: CallbackQuery, state: FSMContext):
    if not await is_owner(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫 Только владелец", show_alert=True); return
    await state.set_state(AdminSG.add_admin)
    await cq.message.answer(
        "➕ Пришли <code>user_id</code> или <code>@username</code> нового админа:"
    )
    await cq.answer()

@dp.message(AdminSG.add_admin)
async def msg_add_admin(message: Message, state: FSMContext):
    if not await is_owner(message.from_user.id, message.from_user.username):
        await state.clear(); return
    text = message.text.strip()
    target = None
    if text.startswith("@") or not text.lstrip("-").isdigit():
        u = await db_get_user_by_username(text.lstrip("@"))
        if u:
            target = u["user_id"]
    else:
        try:
            target = int(text)
        except ValueError:
            target = None
    if target is None:
        await message.answer("❌ Пользователь не найден в БД. Он должен сначала написать /start.")
        return
    if await is_owner(target):
        await message.answer("Это владелец."); await state.clear(); return
    if not await db_get_user(target):
        await db_upsert_user(target, "", "")
    await db_set_role(target, "admin")
    await state.clear()
    await message.answer(f"✅ <code>{target}</code> теперь админ.")

@dp.callback_query(F.data == "adm_rm_admin")
async def cb_adm_rm_admin(cq: CallbackQuery, state: FSMContext):
    if not await is_owner(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫 Только владелец", show_alert=True); return
    await state.set_state(AdminSG.remove_admin)
    await cq.message.answer("➖ Пришли <code>user_id</code> или <code>@username</code> для снятия:")
    await cq.answer()

@dp.message(AdminSG.remove_admin)
async def msg_rm_admin(message: Message, state: FSMContext):
    if not await is_owner(message.from_user.id, message.from_user.username):
        await state.clear(); return
    text = message.text.strip()
    target = None
    if text.startswith("@") or not text.lstrip("-").isdigit():
        u = await db_get_user_by_username(text.lstrip("@"))
        if u:
            target = u["user_id"]
    else:
        try:
            target = int(text)
        except ValueError:
            target = None
    if target is None:
        await message.answer("❌ Пользователь не найден в БД.")
        return
    if await is_owner(target):
        await message.answer("Владельца снять нельзя."); await state.clear(); return
    await db_set_role(target, "user")
    await state.clear()
    await message.answer(f"✅ <code>{target}</code> больше не админ.")

# ---- Рассылка ----
@dp.callback_query(F.data == "adm_broadcast")
async def cb_adm_broadcast(cq: CallbackQuery, state: FSMContext):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    await state.set_state(AdminSG.broadcast_text)
    await cq.message.answer("📢 Пришли текст рассылки:")
    await cq.answer()

@dp.message(AdminSG.broadcast_text)
async def msg_broadcast_text(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id, message.from_user.username):
        await state.clear(); return
    await state.update_data(text=message.text)
    await state.set_state(AdminSG.broadcast_confirm)
    await message.answer(
        f"⚠️ Отправить всем?\n\n{message.text}\n\nНапиши <b>yes</b> для подтверждения."
    )

@dp.message(AdminSG.broadcast_confirm)
async def msg_broadcast_confirm(message: Message, state: FSMContext):
    if message.text.strip().lower() != "yes":
        await state.clear()
        await message.answer("Отменено.")
        return
    data = await state.get_data()
    text = data["text"]
    await state.clear()
    sent = 0; failed = 0
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id FROM users WHERE is_blocked=0")
        users = await cur.fetchall()
    for (uid,) in users:
        try:
            await bot.send_message(uid, f"📢 <b>Рассылка</b>\n\n{text}")
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await message.answer(f"✅ Отправлено: {sent}, ошибок: {failed}")

# ---- Настройки ----
@dp.callback_query(F.data == "adm_settings")
async def cb_adm_settings(cq: CallbackQuery):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    ttl = await db_get_setting("ttl", str(ESCROW_TTL_SEC))
    lim = await db_get_setting("max_url_per_day", str(MAX_URL_PER_DAY))
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"⏱ TTL: {ttl} сек", callback_data="adm_set_ttl")],
        [InlineKeyboardButton(text=f"📈 Лимит: {lim}/сутки", callback_data="adm_set_limit")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_menu")],
    ])
    await cq.message.edit_text("⚙️ <b>Настройки</b>", reply_markup=kb)
    await cq.answer()

@dp.callback_query(F.data == "adm_set_ttl")
async def cb_adm_set_ttl(cq: CallbackQuery, state: FSMContext):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    await state.set_state(AdminSG.set_ttl)
    await cq.message.answer("⏱ Новое значение TTL (сек, >= 60):")
    await cq.answer()

@dp.message(AdminSG.set_ttl)
async def msg_set_ttl(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id, message.from_user.username):
        await state.clear(); return
    try:
        v = int(message.text.strip())
        if v < 60: raise ValueError
    except ValueError:
        await message.answer("❌ Целое >= 60."); return
    await db_set_setting("ttl", str(v))
    await state.clear()
    await message.answer(f"✅ TTL = {v} сек.")

@dp.callback_query(F.data == "adm_set_limit")
async def cb_adm_set_limit(cq: CallbackQuery, state: FSMContext):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    await state.set_state(AdminSG.set_limit)
    await cq.message.answer("📈 Новый лимит офферов в сутки (>= 1):")
    await cq.answer()

@dp.message(AdminSG.set_limit)
async def msg_set_limit(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id, message.from_user.username):
        await state.clear(); return
    try:
        v = int(message.text.strip())
        if v < 1: raise ValueError
    except ValueError:
        await message.answer("❌ Целое >= 1."); return
    await db_set_setting("max_url_per_day", str(v))
    await state.clear()
    await message.answer(f"✅ Лимит = {v}/сутки.")

# ---- Блокировки ----
@dp.callback_query(F.data == "adm_blocks")
async def cb_adm_blocks(cq: CallbackQuery):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚫 Заблокировать", callback_data="adm_block_user")],
        [InlineKeyboardButton(text="✅ Разблокировать", callback_data="adm_unblock_user")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_menu")],
    ])
    await cq.message.edit_text("🚫 <b>Блокировки</b>", reply_markup=kb)
    await cq.answer()

@dp.callback_query(F.data == "adm_block_user")
async def cb_adm_block_user(cq: CallbackQuery, state: FSMContext):
    if not await is_admin(cq.from_user.id, cq.from_user.username):
        await cq.answer("🚫", show_alert=True); return
    await state.set_state(AdminSG.block_user)
    await cq.message.answer("🚫 Пришли <code>user_id</code> или <code>@username</code>:")
    await cq.answer()

@dp.message(AdminSG.block_user)
async def msg_block_user(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id, message.from_user.username):
        await state.clear(); return
    text = message.text.strip()
    target = None
    if text.startswith("@") or not text.lstrip("-").isdigit():
        u = await db_get_user_by_username(text.lstrip("@"))
        target = u["user_id"] if u else None
    else:
        try: target = int(text)
        except ValueError: target = None
    if target is None:
        await message.answer("❌ Пользователь не найден в БД."); return
    if await is_owner(target):
