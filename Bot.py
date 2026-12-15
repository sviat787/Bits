# app.py — NFT-ескроу бот + адмін-панель + whitelist + глобальні фічі + мова
# Без aiogram/pydantic. Тільки aiohttp + sqlite3.
# Власник: @sviat787

import os, re, time, csv, io, sqlite3, asyncio, aiohttp
from datetime import datetime

# ===================== КОНФІГ =====================
BOT_TOKEN       = os.getenv("BOT_TOKEN",       "ВСТАВЬ_ТОКЕН")
API_BASE        = os.getenv("API_BASE",        "https://example.com")
API_HASH        = os.getenv("API_HASH",        "ВСТАВЬ_HASH")
OWNER_USERNAME  = os.getenv("OWNER_USERNAME",  "sviat787").lower().lstrip("@")
ESCROW_TTL_SEC  = int(os.getenv("ESCROW_TTL_SEC",  "900"))
RATE_LIMIT_SEC  = int(os.getenv("RATE_LIMIT_SEC",  "3"))
MAX_URL_PER_DAY = int(os.getenv("MAX_URL_PER_DAY", "50"))
DB_PATH         = os.getenv("DB_PATH",         "bot.db")

TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"
URL_RE = re.compile(r"https?://\S+")

# ===================== ГЛОБАЛЬНІ ФІЧІ =====================
FLAGS = [
    ("maintenance",  "🚧 Тех. роботи",    "0"),
    ("bonus",        "🎁 Бонус",           "1"),
    ("tickets",      "🎫 Тікети",          "1"),
    ("refs",         "🎁 Реферали",        "1"),
    ("export",       "📤 Експорт CSV",     "1"),
    ("announce",     "📢 Банер",           "0"),
    ("private",      "🔒 Приватний режим", "1"),
]
DEFAULT_FLAGS = {k: v for k, _, v in FLAGS}

# ===================== ПЕРЕКЛАДИ =====================
TEXTS = {
    "uk": {
        "start": "👋 <b>Приватний NFT-обмін (ескроу)</b>\n\n1. Пришли посилання на NFT — він блокується.\n2. Бот видає claim-посилання.\n3. Друг відкриває та надсилає свій NFT.\n4. Бекенд атомарно міняє NFT.\n5. Таймаут {ttl} хв.\n\n{extra}Обери дію:",
        "menu": "📋 <b>Головне меню</b>",
        "btn_new": "🆕 Новий обмін",
        "btn_my": "📄 Мої офери",
        "btn_help": "ℹ️ Допомога",
        "btn_admin": "🛠 Адмін-панель",
        "btn_bonus": "🎁 Щоденний бонус",
        "help": "ℹ️ <b>Допомога</b>\n\n/start — меню\n/status — статус\n/cancel — скасувати\n/bonus — бонус",
        "send_nft": "🔗 Пришли посилання на NFT:",
        "blocking": "⏳ Блокую NFT...",
        "api_err": "❌ Помилка API: <code>{e}</code>",
        "offer_ok": "✅ NFT в ескроу.\n\n<code>{url}</code>\n\nПерекинь другу.",
        "open_claim": "🔗 Відкрити",
        "no_offers": "Оферів немає.",
        "no_active": "Немає активних оферів.",
        "no_cancel": "Немає що скасовувати.",
        "cancelled": "↩️ Офер скасовано.",
        "blocked": "🚫 Тебе заблоковано.",
        "too_fast": "⏳ Занадто часто.",
        "limit_hit": "🚫 Ліміт {lim}/добу.",
        "private_bot": "🔒 Приватний бот. Заявку надіслано адміну.",
        "pending_wait": "⏳ Заявка вже надіслана.",
        "denied": "🚫 Відмовлено.",
        "access_allowed": "✅ Доступ надано. Напиши /start",
        "new_request": "🔔 <b>Заявка</b>\n\nID: <code>{uid}</code>\n@{un}\n{fn}",
        "btn_allow": "✅ Дозволити",
        "btn_deny": "❌ Відмовити",
        "allowed_ok": "✅ Дозволено <code>{uid}</code>",
        "denied_ok": "❌ Відмовлено <code>{uid}</code>",
        "only_admin": "🚫 Тільки адмін.",
        "only_owner": "🚫 Тільки власник.",
        "admin_panel": "🛠 <b>Адмін-панель</b>",
        "btn_stats": "📊 Статистика",
        "btn_admins": "👥 Адміни",
        "btn_whitelist": "✅ Whitelist",
        "btn_pending": "⏳ Заявки",
        "btn_blocks": "🚫 Блокування",
        "btn_broadcast": "📢 Розсилка",
        "btn_settings": "⚙️ Налаштування",
        "btn_flags": "🔧 Фічі (глобально)",
        "btn_logs": "📜 Логи",
        "btn_add_admin": "➕ Призначити адміна",
        "btn_rm_admin": "➖ Зняти адміна",
        "btn_back": "🔙 Назад",
        "stats": "📊 <b>Статистика</b>\n\n👤 Юзерів: <b>{users}</b>\n✅ Дозволено: <b>{allowed}</b>\n⏳ Заявок: <b>{pending}</b>\n🚫 Блок: <b>{blocked}</b>\n📦 Оферів: <b>{offers}</b>\n✅ Обмінів: <b>{swapped}</b>\n⏳ Очікують: <b>{pending_offers}</b>\n⌛ Спливли: <b>{expired}</b>\n↩️ Скасовані: <b>{cancelled}</b>",
        "admins_list": "👥 <b>Адміни</b>\n\n{list}\n👑 @{owner}",
        "whitelist_empty": "Whitelist пустий.",
        "whitelist": "✅ <b>Whitelist</b>\n\n{list}",
        "no_requests": "Немає заявок.",
        "blocked_list_empty": "Немає заблокованих.",
        "blocked_list": "🚫 <b>Заблоковані</b>\n\n{list}",
        "ask_user_id": "Пришли ID або @username:",
        "not_found": "❌ Не знайдено.",
        "this_owner": "Це власник.",
        "owner_cant_remove": "Власника зняти не можна.",
        "owner_cant_block": "Власника заблокувати не можна.",
        "admin_added": "✅ <code>{uid}</code> — адмін.",
        "admin_removed": "✅ <code>{uid}</code> — не адмін.",
        "blocked_ok": "🚫 <code>{uid}</code> заблоковано.",
        "unblocked_ok": "✅ <code>{uid}</code> розблоковано.",
        "broadcast_ask": "📢 Пришли текст:",
        "broadcast_confirm": "⚠️ Надіслати всім?\n\n{text}\n\nНапиши <b>yes</b>:",
        "broadcast_cancel": "Скасовано.",
        "broadcast_sent": "✅ Надіслано: {sent}, помилок: {failed}",
        "broadcast_header": "📢 <b>Розсилка</b>\n\n{text}",
        "ttl_ask": "⏱ TTL (сек, >= 60):",
        "ttl_bad": "❌ Ціле >= 60.",
        "ttl_ok": "✅ TTL = {v} сек.",
        "limit_ask": "📈 Ліміт/добу (>= 1):",
        "limit_bad": "❌ Ціле >= 1.",
        "limit_ok": "✅ Ліміт = {v}/добу.",
        "settings": "⚙️ <b>Налаштування</b>",
        "ttl_btn": "⏱ TTL: {ttl} сек",
        "limit_btn": "📈 Ліміт: {lim}/добу",
        "lang_btn": "🌐 Мова для всіх: {lang}",
        "lang_title": "🌐 <b>Мова для всього бота</b>\n\nОбери — застосується для ВСІХ:",
        "lang_changed": "✅ Мову змінено на {lang}",
        "logs_empty": "Логи пусті.",
        "logs": "📜 <b>Логи</b>\n\n{list}",
        "admin_ask": "➕ ID/@username нового адміна:",
        "admin_rm_ask": "➖ ID/@username для зняття:",
        "user_not_found": "❌ Не знайдено в БД.",
        "lang_uk": "🇺🇦 Українська",
        "lang_ru": "🇷🇺 Русский",
        "lang_en": "🇬🇧 English",
        "access_add_ask": "🔑 ID/@username кому дозволити:",
        "access_rm_ask": "🔑 ID/@username кому заборонити:",
        "access_added": "✅ <code>{uid}</code> отримав доступ.",
        "access_removed": "✅ <code>{uid}</code> без доступу.",
        "btn_access_add": "🔑 Додати доступ",
        "btn_access_rm": "🔒 Прибрати доступ",
        "maintenance": "🚧 <b>Тех. роботи</b>\n\nБот тимчасово недоступний.",
        "bonus_ok": "🎁 Бонус +{amt}!",
        "bonus_wait": "⏳ Наступний бонус через {h} год.",
        "bonus_off": "🔕 Бонус вимкнено.",
        "flags_title": "🔧 <b>Глобальні фічі</b>\n\nНатисни — увімк/вимк для ВСІХ:",
        "flag_on": "✅ {name}",
        "flag_off": "❌ {name}",
        "announce_ask": "📢 Текст банера (або 'off'):",
        "announce_set": "✅ Банер оновлено.",
        "announce_off": "✅ Банер вимкнено.",
        "export_sent": "📤 CSV надіслано.",
        "export_empty": "Немає даних.",
    },
    "ru": {
        "start": "👋 <b>Приватный NFT-обмен (эскроу)</b>\n\n1. Пришли ссылку на NFT — он блокируется.\n2. Бот выдаёт claim-ссылку.\n3. Друг открывает и присылает свой NFT.\n4. Бэкенд атомарно меняет NFT.\n5. Таймаут {ttl} мин.\n\n{extra}Выбери действие:",
        "menu": "📋 <b>Главное меню</b>",
        "btn_new": "🆕 Новый обмен",
        "btn_my": "📄 Мои офферы",
        "btn_help": "ℹ️ Помощь",
        "btn_admin": "🛠 Админ-панель",
        "btn_bonus": "🎁 Ежедневный бонус",
        "help": "ℹ️ <b>Помощь</b>\n\n/start — меню\n/status — статус\n/cancel — отменить\n/bonus — бонус",
        "send_nft": "🔗 Пришли ссылку на NFT:",
        "blocking": "⏳ Блокирую NFT...",
        "api_err": "❌ Ошибка API: <code>{e}</code>",
        "offer_ok": "✅ NFT в эскроу.\n\n<code>{url}</code>\n\nПерекинь другу.",
        "open_claim": "🔗 Открыть",
        "no_offers": "Офферов нет.",
        "no_active": "Нет активных офферов.",
        "no_cancel": "Нечего отменять.",
        "cancelled": "↩️ Оффер отменён.",
        "blocked": "🚫 Ты заблокирован.",
        "too_fast": "⏳ Слишком часто.",
        "limit_hit": "🚫 Лимит {lim}/сутки.",
        "private_bot": "🔒 Приватный бот. Заявка отправлена админу.",
        "pending_wait": "⏳ Заявка уже отправлена.",
        "denied": "🚫 Отказано.",
        "access_allowed": "✅ Доступ предоставлен. Напиши /start",
        "new_request": "🔔 <b>Заявка</b>\n\nID: <code>{uid}</code>\n@{un}\n{fn}",
        "btn_allow": "✅ Разрешить",
        "btn_deny": "❌ Отказать",
        "allowed_ok": "✅ Разрешено <code>{uid}</code>",
        "denied_ok": "❌ Отказано <code>{uid}</code>",
        "only_admin": "🚫 Только админ.",
        "only_owner": "🚫 Только владелец.",
        "admin_panel": "🛠 <b>Админ-панель</b>",
        "btn_stats": "📊 Статистика",
        "btn_admins": "👥 Админы",
        "btn_whitelist": "✅ Whitelist",
        "btn_pending": "⏳ Заявки",
        "btn_blocks": "🚫 Блокировки",
        "btn_broadcast": "📢 Рассылка",
        "btn_settings": "⚙️ Настройки",
        "btn_flags": "🔧 Фичи (глобально)",
        "btn_logs": "📜 Логи",
        "btn_add_admin": "➕ Назначить админа",
        "btn_rm_admin": "➖ Снять админа",
        "btn_back": "🔙 Назад",
        "stats": "📊 <b>Статистика</b>\n\n👤 Юзеров: <b>{users}</b>\n✅ Разрешено: <b>{allowed}</b>\n⏳ Заявок: <b>{pending}</b>\n🚫 Блок: <b>{blocked}</b>\n📦 Офферов: <b>{offers}</b>\n✅ Обменов: <b>{swapped}</b>\n⏳ Ожидают: <b>{pending_offers}</b>\n⌛ Истекли: <b>{expired}</b>\n↩️ Отменены: <b>{cancelled}</b>",
        "admins_list": "👥 <b>Админы</b>\n\n{list}\n👑 @{owner}",
        "whitelist_empty": "Whitelist пуст.",
        "whitelist": "✅ <b>Whitelist</b>\n\n{list}",
        "no_requests": "Нет заявок.",
        "blocked_list_empty": "Нет заблокированных.",
        "blocked_list": "🚫 <b>Заблокированные</b>\n\n{list}",
        "ask_user_id": "Пришли ID или @username:",
        "not_found": "❌ Не найдено.",
        "this_owner": "Это владелец.",
        "owner_cant_remove": "Владельца снять нельзя.",
        "owner_cant_block": "Владельца заблокировать нельзя.",
        "admin_added": "✅ <code>{uid}</code> — админ.",
        "admin_removed": "✅ <code>{uid}</code> — не админ.",
        "blocked_ok": "🚫 <code>{uid}</code> заблокирован.",
        "unblocked_ok": "✅ <code>{uid}</code> разблокирован.",
        "broadcast_ask": "📢 Пришли текст:",
        "broadcast_confirm": "⚠️ Отправить всем?\n\n{text}\n\nНапиши <b>yes</b>:",
        "broadcast_cancel": "Отменено.",
        "broadcast_sent": "✅ Отправлено: {sent}, ошибок: {failed}",
        "broadcast_header": "📢 <b>Рассылка</b>\n\n{text}",
        "ttl_ask": "⏱ TTL (сек, >= 60):",
        "ttl_bad": "❌ Целое >= 60.",
        "ttl_ok": "✅ TTL = {v} сек.",
        "limit_ask": "📈 Лимит/сутки (>= 1):",
        "limit_bad": "❌ Целое >= 1.",
        "limit_ok": "✅ Лимит = {v}/сутки.",
        "settings": "⚙️ <b>Настройки</b>",
        "ttl_btn": "⏱ TTL: {ttl} сек",
        "limit_btn": "📈 Лимит: {lim}/сутки",
        "lang_btn": "🌐 Язык для всех: {lang}",
        "lang_title": "🌐 <b>Язык для всего бота</b>\n\nВыбери — применится для ВСЕХ:",
        "lang_changed": "✅ Язык изменён на {lang}",
        "logs_empty": "Логи пусты.",
        "logs": "📜 <b>Логи</b>\n\n{list}",
        "admin_ask": "➕ ID/@username нового админа:",
        "admin_rm_ask": "➖ ID/@username для снятия:",
        "user_not_found": "❌ Не найдено в БД.",
        "lang_uk": "🇺🇦 Українська",
        "lang_ru": "🇷🇺 Русский",
        "lang_en": "🇬🇧 English",
        "access_add_ask": "🔑 ID/@username кому разрешить:",
        "access_rm_ask": "🔑 ID/@username кому запретить:",
        "access_added": "✅ <code>{uid}</code> получил доступ.",
        "access_removed": "✅ <code>{uid}</code> без доступа.",
        "btn_access_add": "🔑 Дать доступ",
        "btn_access_rm": "🔒 Убрать доступ",
        "maintenance": "🚧 <b>Тех. работы</b>\n\nБот временно недоступен.",
        "bonus_ok": "🎁 Бонус +{amt}!",
        "bonus_wait": "⏳ Следующий бонус через {h} ч.",
        "bonus_off": "🔕 Бонус отключён.",
        "flags_title": "🔧 <b>Глобальные фичи</b>\n\nНажми — вкл/выкл для ВСЕХ:",
        "flag_on": "✅ {name}",
        "flag_off": "❌ {name}",
        "announce_ask": "📢 Текст баннера (или 'off'):",
        "announce_set": "✅ Баннер обновлён.",
        "announce_off": "✅ Баннер отключён.",
        "export_sent": "📤 CSV отправлен.",
        "export_empty": "Нет данных.",
    },
    "en": {
        "start": "👋 <b>Private NFT escrow</b>\n\n1. Send an NFT link — it is locked.\n2. Bot returns a claim link.\n3. Friend opens and sends their NFT.\n4. Backend atomically swaps NFTs.\n5. Timeout {ttl} min.\n\n{extra}Choose action:",
        "menu": "📋 <b>Main menu</b>",
        "btn_new": "🆕 New exchange",
        "btn_my": "📄 My offers",
        "btn_help": "ℹ️ Help",
        "btn_admin": "🛠 Admin panel",
        "btn_bonus": "🎁 Daily bonus",
        "help": "ℹ️ <b>Help</b>\n\n/start — menu\n/status — status\n/cancel — cancel\n/bonus — bonus",
        "send_nft": "🔗 Send NFT link:",
        "blocking": "⏳ Locking NFT...",
        "api_err": "❌ API error: <code>{e}</code>",
        "offer_ok": "✅ NFT escrowed.\n\n<code>{url}</code>\n\nForward to a friend.",
        "open_claim": "🔗 Open",
        "no_offers": "No offers.",
        "no_active": "No active offers.",
        "no_cancel": "Nothing to cancel.",
        "cancelled": "↩️ Offer cancelled.",
        "blocked": "🚫 You are blocked.",
        "too_fast": "⏳ Too fast.",
        "limit_hit": "🚫 Daily limit {lim}.",
        "private_bot": "🔒 Private bot. Request sent to admin.",
        "pending_wait": "⏳ Request already sent.",
        "denied": "🚫 Access denied.",
        "access_allowed": "✅ Access granted. Send /start",
        "new_request": "🔔 <b>Request</b>\n\nID: <code>{uid}</code>\n@{un}\n{fn}",
        "btn_allow": "✅ Allow",
        "btn_deny": "❌ Deny",
        "allowed_ok": "✅ Allowed <code>{uid}</code>",
        "denied_ok": "❌ Denied <code>{uid}</code>",
        "only_admin": "🚫 Admins only.",
        "only_owner": "🚫 Owner only.",
        "admin_panel": "🛠 <b>Admin panel</b>",
        "btn_stats": "📊 Stats",
        "btn_admins": "👥 Admins",
        "btn_whitelist": "✅ Whitelist",
        "btn_pending": "⏳ Requests",
        "btn_blocks": "🚫 Blocks",
        "btn_broadcast": "📢 Broadcast",
        "btn_settings": "⚙️ Settings",
        "btn_flags": "🔧 Global features",
        "btn_logs": "📜 Logs",
        "btn_add_admin": "➕ Add admin",
        "btn_rm_admin": "➖ Remove admin",
        "btn_back": "🔙 Back",
        "stats": "📊 <b>Stats</b>\n\n👤 Users: <b>{users}</b>\n✅ Allowed: <b>{allowed}</b>\n⏳ Requests: <b>{pending}</b>\n🚫 Blocked: <b>{blocked}</b>\n📦 Offers: <b>{offers}</b>\n✅ Swaps: <b>{swapped}</b>\n⏳ Pending: <b>{pending_offers}</b>\n⌛ Expired: <b>{expired}</b>\n↩️ Cancelled: <b>{cancelled}</b>",
        "admins_list": "👥 <b>Admins</b>\n\n{list}\n👑 @{owner}",
        "whitelist_empty": "Whitelist empty.",
        "whitelist": "✅ <b>Whitelist</b>\n\n{list}",
        "no_requests": "No requests.",
        "blocked_list_empty": "No blocked.",
        "blocked_list": "🚫 <b>Blocked</b>\n\n{list}",
        "ask_user_id": "Send ID or @username:",
        "not_found": "❌ Not found.",
        "this_owner": "This is owner.",
        "owner_cant_remove": "Owner cannot be removed.",
        "owner_cant_block": "Owner cannot be blocked.",
        "admin_added": "✅ <code>{uid}</code> is admin.",
        "admin_removed": "✅ <code>{uid}</code> is not admin.",
        "blocked_ok": "🚫 <code>{uid}</code> blocked.",
        "unblocked_ok": "✅ <code>{uid}</code> unblocked.",
        "broadcast_ask": "📢 Send text:",
        "broadcast_confirm": "⚠️ Send to everyone?\n\n{text}\n\nType <b>yes</b>:",
        "broadcast_cancel": "Cancelled.",
        "broadcast_sent": "✅ Sent: {sent}, failed: {failed}",
        "broadcast_header": "📢 <b>Broadcast</b>\n\n{text}",
        "ttl_ask": "⏱ TTL (sec, >= 60):",
        "ttl_bad": "❌ Integer >= 60.",
        "ttl_ok": "✅ TTL = {v} sec.",
        "limit_ask": "📈 Daily limit (>= 1):",
        "limit_bad": "❌ Integer >= 1.",
        "limit_ok": "✅ Limit = {v}/day.",
        "settings": "⚙️ <b>Settings</b>",
        "ttl_btn": "⏱ TTL: {ttl} sec",
        "limit_btn": "📈 Limit: {lim}/day",
        "lang_btn": "🌐 Global language: {lang}",
        "lang_title": "🌐 <b>Language for the whole bot</b>\n\nPick one — applies to ALL:",
        "lang_changed": "✅ Language changed to {lang}",
        "logs_empty": "Logs empty.",
        "logs": "📜 <b>Logs</b>\n\n{list}",
        "admin_ask": "➕ ID/@username of new admin:",
        "admin_rm_ask": "➖ ID/@username to remove:",
        "user_not_found": "❌ Not found in DB.",
        "lang_uk": "🇺🇦 Українська",
        "lang_ru": "🇷🇺 Русский",
        "lang_en": "🇬🇧 English",
        "access_add_ask": "🔑 ID/@username to allow:",
        "access_rm_ask": "🔑 ID/@username to revoke:",
        "access_added": "✅ <code>{uid}</code> granted.",
        "access_removed": "✅ <code>{uid}</code> revoked.",
        "btn_access_add": "🔑 Grant access",
        "btn_access_rm": "🔒 Revoke access",
        "maintenance": "🚧 <b>Maintenance</b>\n\nBot is temporarily unavailable.",
        "bonus_ok": "🎁 Bonus +{amt}!",
        "bonus_wait": "⏳ Next bonus in {h} h.",
        "bonus_off": "🔕 Bonus disabled.",
        "flags_title": "🔧 <b>Global features</b>\n\nTap to toggle for ALL users:",
        "flag_on": "✅ {name}",
        "flag_off": "❌ {name}",
        "announce_ask": "📢 Banner text (or 'off'):",
        "announce_set": "✅ Banner updated.",
        "announce_off": "✅ Banner disabled.",
        "export_sent": "📤 CSV sent.",
        "export_empty": "No data.",
    },
}

# ===================== БД =====================
def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def db_init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            role TEXT DEFAULT 'user',
            access TEXT DEFAULT 'none',
            is_blocked INTEGER DEFAULT 0,
            balance REAL DEFAULT 0,
            wallet TEXT DEFAULT '',
            last_bonus INTEGER DEFAULT 0,
            created_at INTEGER,
            last_seen INTEGER
        );
        CREATE TABLE IF NOT EXISTS offers(
            offer_id TEXT PRIMARY KEY,
            owner_id INTEGER,
            nft_url TEXT,
            claim_url TEXT,
            status TEXT DEFAULT 'pending',
            counter_nft_url TEXT,
            created_at INTEGER,
            expires_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS stats(
            user_id INTEGER, day TEXT, offers INTEGER DEFAULT 0,
            PRIMARY KEY(user_id, day)
        );
        CREATE TABLE IF NOT EXISTS logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER, user_id INTEGER, action TEXT, details TEXT
        );
        CREATE TABLE IF NOT EXISTS tickets(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER, user_id INTEGER, text TEXT, status TEXT DEFAULT 'new'
        );
        """)
        if not c.execute("SELECT 1 FROM settings WHERE key='lang'").fetchone():
            c.execute("INSERT INTO settings(key,value) VALUES('lang','uk')")
        for k, v in DEFAULT_FLAGS.items():
            key = f"flag_{k}"
            if not c.execute("SELECT 1 FROM settings WHERE key=?", (key,)).fetchone():
                c.execute("INSERT INTO settings(key,value) VALUES(?,?)", (key, v))

def get_setting(k, d):
    with db() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
        return r["value"] if r else d

def set_setting(k, v):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))

def flag(name):
    return get_setting(f"flag_{name}", DEFAULT_FLAGS.get(name, "0")) == "1"

def toggle_flag(name):
    new = "0" if flag(name) else "1"
    set_setting(f"flag_{name}", new)
    return new == "1"

def lang():
    l = get_setting("lang", "uk")
    return l if l in TEXTS else "uk"

def t(key, **kw):
    s = TEXTS[lang()].get(key, key)
    try:
        return s.format(**kw)
    except Exception:
        return s

def get_user(uid):
    with db() as c:
        r = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        return dict(r) if r else None

def get_user_by_username(u):
    u = u.lower().lstrip("@")
    with db() as c:
        r = c.execute("SELECT * FROM users WHERE LOWER(username)=?", (u,)).fetchone()
        return dict(r) if r else None

def upsert_user(uid, un, fn):
    with db() as c:
        c.execute(
            "INSERT INTO users(user_id,username,first_name,created_at,last_seen) VALUES(?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, "
            "first_name=excluded.first_name, last_seen=excluded.last_seen",
            (uid, (un or "").lstrip("@"), fn or "", int(time.time()), int(time.time()))
        )

def set_role(uid, r):
    with db() as c: c.execute("UPDATE users SET role=? WHERE user_id=?", (r, uid))

def set_access(uid, a):
    with db() as c: c.execute("UPDATE users SET access=? WHERE user_id=?", (a, uid))

def set_blocked(uid, f):
    with db() as c: c.execute("UPDATE users SET is_blocked=? WHERE user_id=?", (int(f), uid))

def set_wallet(uid, w):
    with db() as c: c.execute("UPDATE users SET wallet=? WHERE user_id=?", (w, uid))

def add_balance(uid, amt):
    with db() as c: c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (amt, uid))

def set_last_bonus(uid, ts):
    with db() as c: c.execute("UPDATE users SET last_bonus=? WHERE user_id=?", (ts, uid))

def list_admins():
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM users WHERE role IN ('owner','admin') ORDER BY role,user_id").fetchall()]

def list_allowed():
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM users WHERE access='allowed' ORDER BY created_at DESC").fetchall()]

def list_pending():
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM users WHERE access='pending' ORDER BY created_at DESC").fetchall()]

def list_blocked():
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM users WHERE is_blocked=1 ORDER BY created_at DESC").fetchall()]

def save_offer(o):
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO offers(offer_id,owner_id,nft_url,claim_url,status,created_at,expires_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (o["offer_id"], o["owner_id"], o["nft_url"], o["claim_url"],
             o.get("status", "pending"), int(time.time()), o["expires_at"])
        )

def update_offer(oid, st, ctr=""):
    with db() as c:
        c.execute("UPDATE offers SET status=?, counter_nft_url=? WHERE offer_id=?",
                  (st, ctr, oid))

def offers_today(uid):
    day = time.strftime("%Y-%m-%d")
    with db() as c:
        r = c.execute("SELECT offers FROM stats WHERE user_id=? AND day=?", (uid, day)).fetchone()
        return r["offers"] if r else 0

def inc_offers(uid):
    day = time.strftime("%Y-%m-%d")
    with db() as c:
        c.execute("INSERT INTO stats(user_id,day,offers) VALUES(?,?,1) "
                  "ON CONFLICT(user_id,day) DO UPDATE SET offers=offers+1", (uid, day))

def stats():
    with db() as c:
        one = lambda q: c.execute(q).fetchone()[0]
        return dict(
            users=one("SELECT COUNT(*) FROM users"),
            allowed=one("SELECT COUNT(*) FROM users WHERE access='allowed'"),
            pending=one("SELECT COUNT(*) FROM users WHERE access='pending'"),
            blocked=one("SELECT COUNT(*) FROM users WHERE is_blocked=1"),
            offers=one("SELECT COUNT(*) FROM offers"),
            swapped=one("SELECT COUNT(*) FROM offers WHERE status='swapped'"),
            expired=one("SELECT COUNT(*) FROM offers WHERE status='expired'"),
            cancelled=one("SELECT COUNT(*) FROM offers WHERE status='cancelled'"),
            pending_offers=one("SELECT COUNT(*) FROM offers WHERE status='pending'"),
        )

def add_log(uid, action, details=""):
    if not flag("logs"):
        return
    with db() as c:
        c.execute("INSERT INTO logs(ts,user_id,action,details) VALUES(?,?,?,?)",
                  (int(time.time()), uid, action, details))

def get_logs(limit=30):
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

def add_ticket(uid, text):
    with db() as c:
        c.execute("INSERT INTO tickets(ts,user_id,text) VALUES(?,?,?)",
                  (int(time.time()), uid, text))

def list_tickets(limit=20):
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM tickets ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

# ===================== РОЛІ =====================
def get_role(uid, un=None):
    u = get_user(uid)
    if u and u["role"] == "owner": return "owner"
    uname = (un or (u["username"] if u else "") or "").lower().lstrip("@")
    if uname == OWNER_USERNAME:
        if u: set_role(uid, "owner")
        return "owner"
    return u["role"] if u else "user"

def is_admin(uid, un=None): return get_role(uid, un) in ("owner", "admin")
def is_owner(uid, un=None): return get_role(uid, un) == "owner"

def has_access(uid, un=None):
    if is_admin(uid, un): return True
    if not flag("private"): return True
    u = get_user(uid)
    return bool(u and u["access"] == "allowed")

# ===================== АНТИФЛУД =====================
_last = {}
def rate_limited(uid):
    n = time.time()
    if n - _last.get(uid, 0) < RATE_LIMIT_SEC: return True
    _last[uid] = n
    return False

# ===================== TELEGRAM API =====================
session = None

async def tg(method, **p):
    async with session.post(f"{TG_API}/{method}", json=p) as r:
        return await r.json()

async def send(cid, text, kb=None):
    p = {"chat_id": cid, "text": text, "parse_mode": "HTML"}
    if kb: p["reply_markup"] = kb
    return await tg("sendMessage", **p)

async def edit(cid, mid, text, kb=None):
    p = {"chat_id": cid, "message_id": mid, "text": text, "parse_mode": "HTML"}
    if kb: p["reply_markup"] = kb
    return await tg("editMessageText", **p)

async def answer_cb(cbid, text=None, alert=False):
    p = {"callback_query_id": cbid}
    if text: p["text"] = text; p["show_alert"] = alert
    return await tg("answerCallbackQuery", **p)

def ikb(rows): return {"inline_keyboard": rows}
def btn(txt, data=None, url=None):
    return {"text": txt, "url": url} if url else {"text": txt, "callback_data": data}

def main_menu(adm=False):
    r = [
        [btn(t("btn_new"), "menu_new")],
        [btn(t("btn_my"), "menu_my")],
    ]
    if flag("bonus"):
        r.append([btn(t("btn_bonus"), "menu_bonus")])
    r.append([btn(t("btn_help"), "menu_help")])
    if adm:
        r.append([btn(t("btn_admin"), "adm_menu")])
    return ikb(r)

def admin_menu(owner=False):
    r = [
        [btn(t("btn_stats"), "adm_stats")],
        [btn(t("btn_admins"), "adm_admins")],
        [btn(t("btn_whitelist"), "adm_whitelist")],
        [btn(t("btn_pending"), "adm_pending")],
        [btn(t("btn_blocks"), "adm_blocks")],
        [btn(t("btn_broadcast"), "adm_broadcast")],
        [btn(t("btn_settings"), "adm_settings")],
        [btn(t("btn_flags"), "adm_flags")],
        [btn(t("btn_logs"), "adm_logs")],
    ]
    if owner:
        r.insert(2, [btn(t("btn_add_admin"), "adm_add_admin")])
        r.insert(3, [btn(t("btn_rm_admin"), "adm_rm_admin")])
    r.append([btn(t("btn_back"), "menu_back")])
    return ikb(r)

def flags_menu():
    rows = []
    for k, name, _ in FLAGS:
        on = flag(k)
        prefix = "✅" if on else "❌"
        rows.append([btn(f"{prefix} {name}", f"adm_flag:{k}")])
    rows.append([btn(t("btn_back"), "adm_menu")])
    return ikb(rows)

# ===================== NFT API =====================
async def api_create_escrow(oid, url, ttl):
    h = {"Authorization": f"Bearer {API_HASH}", "Content-Type": "application/json"}
    async with session.post(f"{API_BASE}/escrow/offers",
                            json={"owner_id": oid, "nft_url": url, "ttl_sec": ttl},
                            headers=h) as r:
        r.raise_for_status(); return await r.json()

async def api_get_escrow(oid):
    h = {"Authorization": f"Bearer {API_HASH}"}
    async with session.get(f"{API_BASE}/escrow/offers/{oid}", headers=h) as r:
        r.raise_for_status(); return await r.json()

async def api_cancel_escrow(oid):
    h = {"Authorization": f"Bearer {API_HASH}"}
    async with session.post(f"{API_BASE}/escrow/offers/{oid}/cancel", headers=h) as r:
        r.raise_for_status(); return await r.json()

# ===================== FSM =====================
state = {}
def set_state(uid, s, **d): state[uid] = {"state": s, "data": d}
def get_state(uid): return state.get(uid)
def clear_state(uid): state.pop(uid, None)

# ===================== ACCESS =====================
async def check_access(uid, un, fn):
    u = get_user(uid)
    if u and u["is_blocked"]:
        await send(uid, t("blocked")); return False

    if not flag("maintenance") or is_admin(uid, un):
        if has_access(uid, un):
            return True

    if not flag("private"):
        return True

    if u and u["access"] == "pending":
        await send(uid, t("pending_wait")); return False
    if u and u["access"] == "denied":
        await send(uid, t("denied")); return False

    set_access(uid, "pending")
    add_log(uid, "access_request", f"@{un}")
    await send(uid, t("private_bot"))
    for a in list_admins():
        try:
            kb = ikb([[btn(t("btn_allow"), f"allow:{uid}"),
                       btn(t("btn_deny"), f"deny:{uid}")]])
            await send(a["user_id"], t("new_request", uid=uid, un=un or "—", fn=fn or "—"), kb=kb)
        except Exception:
            pass
    return False

# ===================== HANDLERS =====================
async def handle_message(msg):
    uid = msg["from"]["id"]
    un  = msg["from"].get("username") or ""
    fn  = msg["from"].get("first_name") or ""
    text = msg.get("text") or ""

    upsert_user(uid, un, fn)
    if get_role(uid, un) == "owner":
        set_role(uid, "owner")

    if flag("maintenance") and not is_admin(uid, un):
        await send(uid, t("maintenance")); return

    if not await check_access(uid, un, fn):
        return

    if text.startswith("/start"):
        extra = ""
        if flag("announce"):
            b = get_setting("announce_text", "")
            if b:
                extra = f"📢 <b>{b}</b>\n\n"
        await send(uid, t("start", ttl=ESCROW_TTL_SEC // 60, extra=extra),
                   kb=main_menu(is_admin(uid, un)))
        add_log(uid, "start")
        return

    if text == "/menu":
        await send(uid, t("menu"), kb=main_menu(is_admin(uid, un))); return

    if text == "/admin":
        if not is_admin(uid, un):
            await send(uid, t("only_admin")); return
        await send(uid, t("admin_panel"), kb=admin_menu(is_owner(uid, un))); return

    if text == "/help":
        await send(uid, t("help")); return

    if text == "/status":
        await handle_status(uid); return

    if text == "/cancel":
        await handle_cancel(uid); return

    if text == "/bonus":
        await handle_bonus(uid); return

    st = get_state(uid)
    if st:
        await handle_state(uid, un, text, st); return

    if URL_RE.search(text):
        await handle_nft_url(msg); return

async def handle_bonus(uid):
    if not flag("bonus"):
        await send(uid, t("bonus_off")); return
    u = get_user(uid)
    now = int(time.time())
    if now - (u["last_bonus"] or 0) < 86400:
        h = 24 - (now - u["last_bonus"]) // 3600
        await send(uid, t("bonus_wait", h=h)); return
    amt = float(get_setting("bonus_amount", "1"))
    add_balance(uid, amt)
    set_last_bonus(uid, now)
    await send(uid, t("bonus_ok", amt=amt))

async def handle_nft_url(msg):
    uid = msg["from"]["id"]
    text = msg["text"]

    if rate_limited(uid):
        await send(uid, t("too_fast")); return

    ttl = int(get_setting("ttl", str(ESCROW_TTL_SEC)))
    lim = int(get_setting("max_url_per_day", str(MAX_URL_PER_DAY)))
    if offers_today(uid) >= lim:
        await send(uid, t("limit_hit", lim=lim)); return

    url = URL_RE.search(text).group(0)
    await send(uid, t("blocking"))
    try:
        o = await api_create_escrow(uid, url, ttl)
    except Exception as e:
        await send(uid, t("api_err", e=e)); return

    save_offer({"offer_id": o["offer_id"], "owner_id": uid,
                "nft_url": url, "claim_url": o["claim_url"],
                "expires_at": o.get("expires_at", int(time.time()) + ttl)})
    inc_offers(uid)
    add_log(uid, "offer_created", o["offer_id"])

    kb = ikb([[btn(t("open_claim"), url=o["claim_url"])]])
    await send(uid, t("offer_ok", url=o["claim_url"]), kb=kb)

async def handle_status(uid):
    with db() as c:
        r = c.execute("SELECT * FROM offers WHERE owner_id=? ORDER BY created_at DESC LIMIT 1",
                      (uid,)).fetchone()
    if not r: await send(uid, t("no_active")); return
    r = dict(r)
    try:
        info = await api_get_escrow(r["offer_id"])
        st = info.get("status", r["status"])
        update_offer(r["offer_id"], st, info.get("counter_nft_url") or "")
    except Exception:
        st = r["status"]
    await send(uid, f"📄 <code>{r['offer_id']}</code> — <b>{st}</b>")

async def handle_cancel(uid):
    with db() as c:
        r = c.execute("SELECT * FROM offers WHERE owner_id=? AND status='pending' "
                      "ORDER BY created_at DESC LIMIT 1", (uid,)).fetchone()
    if not r: await send(uid, t("no_cancel")); return
    r = dict(r)
    try:
        await api_cancel_escrow(r["offer_id"])
        update_offer(r["offer_id"], "cancelled")
    except Exception as e:
        await send(uid, t("api_err", e=e)); return
    add_log(uid, "offer_cancel", r["offer_id"])
    await send(uid, t("cancelled"))

# ===================== CALLBACKS =====================
async def handle_callback(cb):
    uid = cb["from"]["id"]
    un  = cb["from"].get("username") or ""
    data = cb.get("data", "")
    msg = cb["message"]
    cid, mid = msg["chat"]["id"], msg["message_id"]

    upsert_user(uid, un, cb["from"].get("first_name") or "")
    await answer_cb(cb["id"])

    if data == "menu_back":
        await edit(cid, mid, t("menu"), kb=main_menu(is_admin(uid, un))); return

    if data == "menu_help":
        await send(uid, t("help")); return

    if data == "menu_new":
        await send(uid, t("send_nft")); return

    if data == "menu_bonus":
        await handle_bonus(uid); return

    if data == "menu_my":
        with db() as c:
            rows = c.execute("SELECT * FROM offers WHERE owner_id=? ORDER BY created_at DESC LIMIT 10", (uid,)).fetchall()
        if not rows: await send(uid, t("no_offers")); return
        txt = "\n".join(f"• <code>{r['offer_id']}</code> — <b>{r['status']}</b>" for r in rows)
        await send(uid, f"📄 <b>Offers:</b>\n\n{txt}"); return

    if data.startswith("allow:") or data.startswith("deny:"):
        if not is_admin(uid, un): return
        action, target = data.split(":"); target = int(target)
        if action == "allow":
            set_access(target, "allowed")
            add_log(uid, "access_allow", str(target))
            try: await send(target, t("access_allowed"))
            except Exception: pass
            await edit(cid, mid, t("allowed_ok", uid=target))
        else:
            set_access(target, "denied")
            await edit(cid, mid, t("denied_ok", uid=target))
        return

    # ---- ADM ----
    if data == "adm_menu":
        if not is_admin(uid, un): return
        await edit(cid, mid, t("admin_panel"), kb=admin_menu(is_owner(uid, un))); return

    if data == "adm_flags":
        if not is_admin(uid, un): return
        await edit(cid, mid, t("flags_title"), kb=flags_menu()); return

    if data.startswith("adm_flag:"):
        if not is_admin(uid, un): return
        name = data.split(":", 1)[1]
        toggle_flag(name)
        await edit(cid, mid, t("flags_title"), kb=flags_menu()); return

    if data == "adm_stats":
        if not is_admin(uid, un): return
        s = stats()
        await send(uid, t("stats", **s)); return

    if data == "adm_admins":
        if not is_admin(uid, un): return
        txt = "\n".join(f"• <code>{a['user_id']}</code> @{a['username'] or '—'} — <b>{a['role']}</b>" for a in list_admins())
        await send(uid, t("admins_list", list=txt, owner=OWNER_USERNAME)); return

    if data == "adm_whitelist":
        if not is_admin(uid, un): return
        rows = list_allowed()
        if not rows: await send(uid, t("whitelist_empty")); return
        txt = "\n".join(f"• <code>{r['user_id']}</code> @{r['username'] or '—'}" for r in rows)
        await send(uid, t("whitelist", list=txt)); return

    if data == "adm_pending":
        if not is_admin(uid, un): return
        rows = list_pending()
        if not rows: await send(uid, t("no_requests")); return
        for r in rows:
            kb = ikb([[btn(t("btn_allow"), f"allow:{r['user_id']}"), btn(t("btn_deny"), f"deny:{r['user_id']}")]])
            await send(uid, t("new_request", uid=r["user_id"], un=r["username"] or "—", fn=r["first_name"] or "—"), kb=kb)
        return

    if data == "adm_blocks":
        if not is_admin(uid, un): return
        rows = list_blocked()
        if not rows: await send(uid, t("blocked_list_empty")); return
        txt = "\n".join(f"• <code>{r['user_id']}</code> @{r['username'] or '—'}" for r in rows)
        await send(uid, t("blocked_list", list=txt)); return

    if data == "adm_broadcast":
        if not is_admin(uid, un): return
        set_state(uid, "bcast_text")
        await send(uid, t("broadcast_ask")); return

    if data == "adm_settings":
        if not is_admin(uid, un): return
        ttl = get_setting("ttl", str(ESCROW_TTL_SEC))
        lim = get_setting("max_url_per_day", str(MAX_URL_PER_DAY))
        kb = ikb([
            [btn(t("ttl_btn", ttl=ttl), "adm_set_ttl")],
            [btn(t("limit_btn", lim=lim), "adm_set_limit")],
            [btn(t("lang_btn", lang=TEXTS[lang()]["lang_uk"]), "adm_lang_menu")],
            [btn(t("btn_back"), "adm_menu")],
        ])
        await edit(cid, mid, t("settings"), kb=kb); return

    if data == "adm_set_ttl":
        if not is_admin(uid, un): return
        set_state(uid, "set_ttl"); await send(uid, t("ttl_ask")); return

    if data == "adm_set_limit":
        if not is_admin(uid, un): return
        set_state(uid, "set_limit"); await send(uid, t("limit_ask")); return

    if data == "adm_lang_menu":
        if not is_admin(uid, un): return
        kb = ikb([
            [btn("🇺🇦 Українська", "adm_set_lang:uk")],
            [btn("🇷🇺 Русский", "adm_set_lang:ru")],
            [btn("🇬🇧 English", "adm_set_lang:en")],
            [btn(t("btn_back"), "adm_settings")],
        ])
        await edit(cid, mid, t("lang_title"), kb=kb); return

    if data.startswith("adm_set_lang:"):
        if not is_admin(uid, un): return
        new_l = data.split(":", 1)[1]
        if new_l not in TEXTS: return
        set_setting("lang", new_l)
        add_log(uid, "lang_changed", new_l)
        await edit(cid, mid, t("lang_changed", lang=TEXTS[new_l][f"lang_{new_l}"]),
                   kb=ikb([[btn(t("btn_back"), "adm_settings")]])); return

    if data == "adm_logs":
        if not is_admin(uid, un): return
        rows = get_logs(30)
        if not rows: await send(uid, t("logs_empty")); return
        txt = "\n".join(
            f"<code>{datetime.fromtimestamp(r['ts']).strftime('%m-%d %H:%M')}</code> "
            f"<code>{r['user_id']}</code> {r['action']} {r['details']}" for r in rows)
        await send(uid, t("logs", list=txt)); return

    if data == "adm_add_admin":
        if not is_owner(uid, un): return
        set_state(uid, "add_admin"); await send(uid, t("admin_ask")); return

    if data == "adm_rm_admin":
        if not is_owner(uid, un): return
        set_state(uid, "rm_admin"); await send(uid, t("admin_rm_ask")); return

# ===================== FSM HANDLER =====================
async def resolve_target(text):
    text = text.strip()
    if text.startswith("@") or not text.lstrip("-").isdigit():
        u = get_user_by_username(text); return u["user_id"] if u else None
    try: return int(text)
    except ValueError: return None

async def handle_state(uid, un, text, st):
    s = st["state"]

    if s == "add_admin":
        clear_state(uid)
        if not is_owner(uid, un): return
        t_ = await resolve_target(text)
        if t_ is None: await send(uid, t("user_not_found")); return
        if is_owner(t_): await send(uid, t("this_owner")); return
        if not get_user(t_): upsert_user(t_, "", "")
        set_role(t_, "admin"); await send(uid, t("admin_added", uid=t_)); return

    if s == "rm_admin":
        clear_state(uid)
        if not is_owner(uid, un): return
        t_ = await resolve_target(text)
        if t_ is None: await send(uid, t("user_not_found")); return
        if is_owner(t_): await send(uid, t("owner_cant_remove")); return
        set_role(t_, "user"); await send(uid, t("admin_removed", uid=t_)); return

    if s == "bcast_text":
        set_state(uid, "bcast_confirm", text=text)
        await send(uid, t("broadcast_confirm", text=text)); return

    if s == "bcast_confirm":
        if text.strip().lower() != "yes":
            clear_state(uid); await send(uid, t("broadcast_cancel")); return
        bt = st["data"]["text"]; clear_state(uid)
        with db() as c:
            users = c.execute("SELECT user_id FROM users WHERE is_blocked=0").fetchall()
        sent = failed = 0
        for (tu,) in users:
            try: await send(tu, t("broadcast_header", text=bt)); sent += 1
            except Exception: failed += 1
            await asyncio.sleep(0.05)
        await send(uid, t("broadcast_sent", sent=sent, failed=failed)); return

    if s == "set_ttl":
        clear_state(uid)
        if not is_admin(uid, un): return
        try: v = int(text.strip()); assert v >= 60
        except Exception: await send(uid, t("ttl_bad")); return
        set_setting("ttl", v); await send(uid, t("ttl_ok", v=v)); return

    if s == "set_limit":
        clear_state(uid)
        if not is_admin(uid, un): return
        try: v = int(text.strip()); assert v >= 1
        except Exception: await send(uid, t("limit_bad")); return
        set_setting("max_url_per_day", v); await send(uid, t("limit_ok", v=v)); return

    if s == "announce":
        clear_state(uid)
        if not is_admin(uid, un): return
        if text.strip().lower() == "off":
            set_setting("announce_text", "")
            await send(uid, t("announce_off")); return
        set_setting("announce_text", text)
        await send(uid, t("announce_set")); return

    clear_state(uid)

# ===================== POLLING =====================
async def poller():
    offset = 0
    while True:
        try:
            async with session.get(f"{TG_API}/getUpdates",
                                   params={"offset": offset, "timeout": 25}) as r:
                data = await r.json()
            for u in data.get("result", []):
                offset = u["update_id"] + 1
                try:
                    if "message" in u: await handle_message(u["message"])
                    elif "callback_query" in u: await handle_callback(u["callback_query"])
                except Exception as e:
                    print("handler err:", e)
        except Exception as e:
            print("poller err:", e)
            await asyncio.sleep(3)

async def main():
    global session
    db_init()
    session = aiohttp.ClientSession()
    print("Bot started")
    await poller()

if __name__ == "__main__":
    asyncio.run(main())
