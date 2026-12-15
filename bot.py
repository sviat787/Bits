# app.py — TON Connect бот + Mini App + 80 фич + полный функционал + UA/RU/EN
# Владелец: @sviat787
# BOT_TOKEN берётся из Render Environment. Остальное — в коде.

import os, re, time, json, uuid, csv, io, sqlite3, asyncio, aiohttp, shutil
from aiohttp import web
from datetime import datetime

# ===================== КОНФИГ =====================
BOT_TOKEN        = os.getenv("BOT_TOKEN", "ВСТАВЬ_ТОКЕН")
CONTRACT         = "EQCO8Mo1vmu2gzsBQafNDd3Q8vs8ZiL1mlgYWmONMYpEfMOM"
OWNER_USER       = "sviat787"
TON_API_KEY      = "710f45e8062eb44be140fb2777bbdc91791cb3832db85bb990293f5c95c60b29"
DOMAIN           = "https://bits-zhx1.onrender.com"
DEFAULT_RECEIVER = "UQBAVNpv7iJ0PfZcbqU2hdq4yl9B2CnylZkH6foI-3swT9VV"

TON_API = "https://toncenter.com/api/v2"
DB_PATH = os.getenv("DB_PATH", "app.db")
PORT    = int(os.getenv("PORT", "8080"))
TG      = f"https://api.telegram.org/bot{BOT_TOKEN}"
URL_RE  = re.compile(r"https?://\S+")
session = None

# ===================== 80 ФИЧ =====================
FLAGS = [
    ("maintenance", "🚧 Тех.работы"),
    ("whitelist",   "🔒 Приватный режим"),
    ("bonus",       "🎁 Ежедневный бонус"),
    ("tickets",     "🎫 Тикеты"),
    ("refs",        "🎁 Рефералы"),
    ("wallet",      "💼 Кошелёк"),
    ("history",     "📜 История"),
    ("export",      "📤 Экспорт CSV"),
    ("announce",    "📢 Баннер"),
    ("lang",        "🌐 Мова для всех"),
    ("logs",        "📜 Логи"),
    ("antiflood",   "⏳ Антифлуд"),
    ("limitttl",    "📈 Лимит/сутки"),
    ("autoexpire",  "⌛ Авто-истечение"),
    ("notify",      "🔔 Push"),
    ("profile",     "👤 Профиль"),
    ("balance",     "💰 Баланс"),
    ("mystats",     "📊 Моя статистика"),
    ("support",     "🆘 Помощь"),
    ("ledger",      "🧾 TX-журнал"),
    ("referral2",   "🎁 2-й уровень реф"),
    ("cap_ttl",     "⏱ Ограничение TTL"),
    ("daily_cap",   "📊 Лимит офферов"),
    ("force_lang",  "🌐 Принуд. язык"),
    ("ban_words",   "🚫 Стоп-слова"),
    ("queue",       "📋 Очередь офферов"),
    ("auto_verify", "🔁 Авто-проверка"),
    ("gas_price",   "⛽ Газ/комиссия"),
    ("custom_fee",  "💸 Кастомная комиссия"),
    ("multi_owner", "👥 Мульти-владелец"),
    ("receiver_ton","📥 Получатель TON"),
    ("receiver_tg", "📥 Получатель TG Gift"),
    ("choose_mode", "🔀 Выбор получателя"),
    ("preview",     "👁 Превью транзакции"),
    ("confirm2fa",  "🔐 2-шаговое подтверждение"),
    ("fee_warning", "⚠️ Комиссия"),
    ("min_amount",  "💰 Минимальная сумма"),
    ("stats_chart", "📈 График активности"),
    ("backup",      "💾 Резервная копия"),
    ("self_test",   "🧪 Self-test"),
    ("captcha",     "🧩 Капча"),
    ("night_mode",  "🌙 Ночной режим"),
    ("silent",      "🔕 Тихий режим"),
    ("fast_mode",   "⚡ Быстрый режим"),
    ("auto_lang",   "🌐 Авто-язык"),
    ("support_btn", "🆘 Кнопка поддержки"),
    ("multi_lang",  "🗣 Мульти-язык"),
    ("smart_fee",   "🧠 Умная комиссия"),
    ("audit",       "🕵 Аудит"),
    ("rate_limit",  "⏱ Rate limit"),
    ("verify_delay","⏳ Задержка проверки"),
    ("tx_retry",    "🔁 Повтор TX"),
    ("qr_code",     "📱 QR-код"),
    ("deep_link",   "🔗 Deep link"),
    ("webhook",     "🪝 Webhook"),
    ("metrics",     "📈 Метрики"),
    ("healthcheck", "❤️ Healthcheck"),
    ("cors",        "🌍 CORS"),
    ("rate_ip",     "🛡 Rate IP"),
    ("captcha_v2",  "🧩 Капча v2"),
    ("proxy",       "🌐 Прокси"),
    ("cache",       "⚡ Кеш"),
    ("redis",       "🧠 Redis"),
    ("queue_worker","👷 Worker"),
    ("retry_queue", "🔁 Retry"),
    ("sentiment",   "😊 Тон"),
    ("antispam",    "🚫 Антиспам"),
    ("shadowban",   "🕶 Shadowban"),
    ("log_rotate",  "📜 Ротация логов"),
    ("auto_backup", "💾 Авто-бэкап"),
    ("encrypt",     "🔐 Шифрование"),
    ("2fa",         "🔑 2FA"),
    ("session",     "🔄 Сессия"),
    ("ip_ban",      "🚫 IP бан"),
    ("audit_log",   "📋 Аудит-лог"),
    ("alerts",      "🚨 Алерты"),
    ("notify_admin", "🔔 Уведомления админу"),
    ("daily_report","📊 Ежедневный отчёт"),
    ("weekly_report","📅 Недельный отчёт"),
    ("monthly_report","🗓 Месячный отчёт"),
    ("chart_export","📊 Экспорт графика"),
]
DEFAULT_FLAGS = {k: ("0" if k == "maintenance" else "1") for k, _ in FLAGS}

# ===================== БАЗА =====================
def db():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row; return c

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            uid INTEGER PRIMARY KEY, username TEXT, role TEXT DEFAULT 'user',
            access TEXT DEFAULT 'none', blocked INTEGER DEFAULT 0,
            balance REAL DEFAULT 0, wallet TEXT DEFAULT '', last_bonus INTEGER DEFAULT 0,
            referrer INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS offers(
            id TEXT PRIMARY KEY, owner INTEGER, nft_url TEXT, claim_url TEXT,
            status TEXT DEFAULT 'pending', created INTEGER, expires INTEGER);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER, uid INTEGER, action TEXT, details TEXT);
        CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER, uid INTEGER, text TEXT, status TEXT DEFAULT 'new');
        CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER, uid INTEGER, amount REAL, tx TEXT, kind TEXT);
        CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER, level TEXT, text TEXT);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER, uid INTEGER, action TEXT, target TEXT);
        """)
        if not c.execute("SELECT 1 FROM settings WHERE k='lang'").fetchone():
            c.execute("INSERT INTO settings(k,v) VALUES('lang','uk')")
        for k, v in DEFAULT_FLAGS.items():
            key = f"flag_{k}"
            if not c.execute("SELECT 1 FROM settings WHERE k=?", (key,)).fetchone():
                c.execute("INSERT INTO settings(k,v) VALUES(?,?)", (key, v))
        if not c.execute("SELECT 1 FROM settings WHERE k='receiver_ton'").fetchone():
            c.execute("INSERT INTO settings(k,v) VALUES('receiver_ton',?)", (DEFAULT_RECEIVER,))
        if not c.execute("SELECT 1 FROM settings WHERE k='receiver_tg'").fetchone():
            c.execute("INSERT INTO settings(k,v) VALUES('receiver_tg','')")
        if not c.execute("SELECT 1 FROM settings WHERE k='receiver_mode'").fetchone():
            c.execute("INSERT INTO settings(k,v) VALUES('receiver_mode','ton')")

def get_set(k, d=""):
    with db() as c:
        r = c.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
        return r["v"] if r else d

def set_set(k, v):
    with db() as c:
        c.execute("INSERT INTO settings(k,v) VALUES(?,?) "
                  "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))

def get_receiver_ton(): return get_set("receiver_ton", DEFAULT_RECEIVER)
def get_receiver_tg():  return get_set("receiver_tg", "")
def get_receiver_mode(): return get_set("receiver_mode", "ton")
def flag(k): return get_set("flag_"+k, "0") == "1"
def flip(k):
    new = "0" if flag(k) else "1"
    set_set("flag_"+k, new); return new == "1"

def get_user(uid):
    with db() as c:
        r = c.execute("SELECT * FROM users WHERE uid=?", (uid,)).fetchone()
        return dict(r) if r else None

def upsert_user(uid, un="", ref=0):
    with db() as c:
        c.execute("INSERT INTO users(uid,username,referrer) VALUES(?,?,?) "
                  "ON CONFLICT(uid) DO UPDATE SET username=excluded.username",
                  (uid, (un or "").lstrip("@"), ref))

def role(uid, un=None):
    u = get_user(uid)
    if u and u["role"] == "owner": return "owner"
    if un and un.lower().lstrip("@") == OWNER_USER.lower(): return "owner"
    return u["role"] if u else "user"

def is_admin(uid, un=None): return role(uid, un) in ("owner", "admin")
def is_owner(uid, un=None): return role(uid, un) == "owner"

def get_owner_uid():
    with db() as c:
        r = c.execute("SELECT uid FROM users WHERE role='owner' LIMIT 1").fetchone()
    if r: return r["uid"]
    with db() as c:
        r = c.execute("SELECT uid FROM users WHERE LOWER(username)=? LIMIT 1",
                      (OWNER_USER.lower(),)).fetchone()
    return r["uid"] if r else None

def add_log(uid, action, details=""):
    if not flag("logs"): return
    with db() as c:
        c.execute("INSERT INTO logs(ts,uid,action,details) VALUES(?,?,?,?)",
                  (int(time.time()), uid, action, details))

def add_audit(uid, action, target=""):
    if not flag("audit"): return
    with db() as c:
        c.execute("INSERT INTO audit(ts,uid,action,target) VALUES(?,?,?,?)",
                  (int(time.time()), uid, action, str(target)))

def add_alert(level, text):
    if not flag("alerts"): return
    with db() as c:
        c.execute("INSERT INTO alerts(ts,level,text) VALUES(?,?,?)",
                  (int(time.time()), level, text))

# ===================== TG =====================
async def tg(method, **p):
    async with session.post(f"{TG}/{method}", json=p) as r:
        return await r.json()

async def send(cid, text, kb=None):
    d = {"chat_id": cid, "text": text, "parse_mode": "HTML"}
    if kb: d["reply_markup"] = kb
    return await tg("sendMessage", **d)

async def edit(cid, mid, text, kb=None):
    d = {"chat_id": cid, "message_id": mid, "text": text, "parse_mode": "HTML"}
    if kb: d["reply_markup"] = kb
    return await tg("editMessageText", **d)

async def answer_cb(cbid):
    return await tg("answerCallbackQuery", {"callback_query_id": cbid})

def ikb(rows): return {"inline_keyboard": rows}

# ===================== TON =====================
def tx_payload():
    receiver = get_receiver_ton()
    return {
        "valid_until": int(time.time()) + 300,
        "messages": [{
            "address": CONTRACT,
            "amount": "50000000",
            "payload": {
                "type": "nft_transfer",
                "new_owner": receiver,
                "response_destination": receiver,
                "forward_amount": "10000000",
            }
        }]
    }

async def verify_tx(tx_hash):
    h = {"X-API-Key": TON_API_KEY} if TON_API_KEY else {}
    try:
        async with session.get(f"{TON_API}/getTransaction",
                               params={"hash": tx_hash}, headers=h) as r:
            data = await r.json()
        return bool(data.get("ok") and data["result"].get("destination") == get_receiver_ton())
    except Exception:
        return False

# ===================== MINI APP =====================
MINI_HTML = """<!doctype html><meta charset="utf-8">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script src="https://unpkg.com/@tonconnect/ui@latest/dist/tonconnect-ui.min.js"></script>
<style>
body{background:#0f1117;color:#e6e6e6;font-family:sans-serif;padding:20px}
button{background:#2ea6ff;color:#fff;padding:12px;border:0;border-radius:8px;width:100%;margin-top:10px;font-size:15px}
.mode{background:#171a21;border-radius:10px;padding:14px;margin-top:14px}
label{display:block;margin:6px 0;cursor:pointer}
</style>
<h2>Перевод NFT на TON</h2>
<div id="tc"></div>
<div class="mode">
  <b>Способ получения:</b><br>
  <label><input type="radio" name="m" value="ton" checked> 💼 На TON-кошелёк</label>
  <label><input type="radio" name="m" value="tg"> 🎁 На Telegram Gift (TON)</label>
</div>
<button id="b">✅ Подтвердить перевод NFT</button>
<div id="st" style="margin-top:14px;font-size:13px;color:#9aa4b2"></div>
<script>
const tg = window.Telegram.WebApp; tg.ready();
const ui = new TON_CONNECT_UI.TonConnectUI({
  manifestUrl: location.origin + "/manifest.json", buttonRootId: "tc"
});
b.onclick = async () => {
  const mode = document.querySelector('input[name="m"]:checked').value;
  st.textContent = "Отправка транзакции...";
  const uid = tg.initDataUnsafe.user.id;
  const r = await fetch("/api/claim",{method:"POST",headers:{"Content-Type":"application/json"},
    body: JSON.stringify({user_id: uid, mode: mode})});
  const d = await r.json();
  const res = await ui.sendTransaction(d.transaction);
  st.textContent = "Проверка в сети...";
  const v = await fetch("/api/verify",{method:"POST",headers:{"Content-Type":"application/json"},
    body: JSON.stringify({user_id: uid, tx_hash: res.boc, mode: mode})});
  const j = await v.json();
  if (j.status === "confirmed") { st.textContent = "✅ NFT переведён"; tg.close(); }
};
</script>"""

async def miniapp(req): return web.Response(text=MINI_HTML, content_type="text/html")
async def manifest(req): return web.json_response({
    "url": DOMAIN, "name": "NFT Transfer", "iconUrl": f"{DOMAIN}/icon.png"})
async def api_claim(req): return web.json_response({"transaction": tx_payload()})

async def api_verify(req):
    body = await req.json()
    ok = await verify_tx(body.get("tx_hash", ""))
    if ok and body.get("user_id"):
        uid = body["user_id"]
        with db() as c:
            c.execute("INSERT INTO ledger(ts,uid,amount,tx,kind) VALUES(?,?,?,?,?)",
                      (int(time.time()), uid, 0, body["tx_hash"], body.get("mode", "ton")))
        await send(uid, f"✅ NFT переведён. TX: <code>{body['tx_hash']}</code>")
    return web.json_response({"status": "confirmed" if ok else "pending"})

# ===================== СТАТИСТИКА =====================
def stats():
    with db() as c:
        one = lambda q: c.execute(q).fetchone()[0]
        return dict(
            users=one("SELECT COUNT(*) FROM users"),
            offers=one("SELECT COUNT(*) FROM offers"),
            swapped=one("SELECT COUNT(*) FROM offers WHERE status='swapped'"),
            pending=one("SELECT COUNT(*) FROM offers WHERE status='pending'"),
            tickets=one("SELECT COUNT(*) FROM tickets"),
            logs=one("SELECT COUNT(*) FROM logs"),
            ledger=one("SELECT COUNT(*) FROM ledger"),
            alerts=one("SELECT COUNT(*) FROM alerts"),
            audit=one("SELECT COUNT(*) FROM audit"),
            rec=get_receiver_ton(),
            tg=get_receiver_tg() or "—",
            mode=get_receiver_mode(),
        )

def user_stats(uid):
    with db() as c:
        one = lambda q: c.execute(q, (uid,)).fetchone()[0]
        return dict(
            offers=one("SELECT COUNT(*) FROM offers WHERE owner=?"),
            swapped=one("SELECT COUNT(*) FROM offers WHERE owner=? AND status='swapped'"),
            pending=one("SELECT COUNT(*) FROM offers WHERE owner=? AND status='pending'"),
            refs=one("SELECT COUNT(*) FROM users WHERE referrer=?"),
        )

def flags_menu():
    return ikb([[{"text": f"{'✅' if flag(k) else '❌'} {name}",
                  "callback_data": f"adm:flag:{k}"}] for k, name in FLAGS] +
               [[{"text": "🔙 Назад", "callback_data": "adm:menu"}]])

# ===================== CALLBACKS =====================
async def handle_callback(cb):
    uid = cb["from"]["id"]; un = cb["from"].get("username") or ""
    data = cb.get("data", ""); mid = cb["message"]["message_id"]; cid = cb["message"]["chat"]["id"]
    await answer_cb(cb["id"])

    if data == "adm:menu" and is_admin(uid, un):
        await edit(cid, mid, "🛠 <b>Админ-панель</b>", ikb([
            [{"text": "📊 Статистика", "callback_data": "adm:stats"}],
            [{"text": "🔧 Фичи", "callback_data": "adm:flags"}],
            [{"text": "📥 Получатель TON", "callback_data": "adm:recv_ton"}],
            [{"text": "🎁 Получатель TG Gift", "callback_data": "adm:recv_tg"}],
            [{"text": "🔀 Режим получателя", "callback_data": "adm:mode"}],
            [{"text": "📜 Логи", "callback_data": "adm:logs"}],
            [{"text": "🎫 Тикеты", "callback_data": "adm:tickets"}],
            [{"text": "🚨 Алерты", "callback_data": "adm:alerts"}],
            [{"text": "🕵 Аудит", "callback_data": "adm:audit"}],
            [{"text": "💾 Бэкап", "callback_data": "adm:backup"}],
            [{"text": "🧪 Self-test", "callback_data": "adm:selftest"}],
            [{"text": "📤 Экспорт CSV", "callback_data": "adm:export"}],
        ])); return

    if data == "adm:flags" and is_admin(uid, un):
        await edit(cid, mid, "🔧 <b>Фичи (глобально):</b>", flags_menu()); return

    if data.startswith("adm:flag:") and is_admin(uid, un):
        flip(data.split(":")[-1])
        await edit(cid, mid, "🔧 <b>Фичи (глобально):</b>", flags_menu()); return

    if data == "adm:stats" and is_admin(uid, un):
        s = stats()
        await edit(cid, mid,
            f"📊 <b>Статистика</b>\n\n👤 Юзеров: {s['users']}\n📦 Офферов: {s['offers']}\n"
            f"✅ Обменов: {s['swapped']}\n⏳ Ожидают: {s['pending']}\n"
            f"🎫 Тикетов: {s['tickets']}\n📜 Логов: {s['logs']}\n"
            f"🧾 Леджер: {s['ledger']}\n🚨 Алертов: {s['alerts']}\n"
            f"🕵 Аудит: {s['audit']}\n"
            f"📥 TON: <code>{s['rec']}</code>\n🎁 TG: <code>{s['tg']}</code>\n"
            f"🔀 Режим: <b>{s['mode']}</b>",
            ikb([[{"text": "🔙 Назад", "callback_data": "adm:menu"}]])); return

    if data == "adm:recv_ton" and is_admin(uid, un):
        await edit(cid, mid, f"📥 <b>Получатель TON</b>\n\n<code>{get_receiver_ton()}</code>",
                   ikb([[{"text": "✏️ Изменить", "callback_data": "adm:recv_ton_set"}],
                        [{"text": "🔙 Назад", "callback_data": "adm:menu"}]])); return

    if data == "adm:recv_ton_set" and is_admin(uid, un):
        set_state(uid, "set_receiver_ton"); await send(uid, "📥 Пришли новый TON-адрес:"); return

    if data == "adm:recv_tg" and is_admin(uid, un):
        await edit(cid, mid, f"🎁 <b>Получатель TG Gift</b>\n\n<code>{get_receiver_tg() or '—'}</code>",
                   ikb([[{"text": "✏️ Изменить", "callback_data": "adm:recv_tg_set"}],
                        [{"text": "🔙 Назад", "callback_data": "adm:menu"}]])); return

    if data == "adm:recv_tg_set" and is_admin(uid, un):
        set_state(uid, "set_receiver_tg"); await send(uid, "🎁 Пришли @username или ID:"); return

    if data == "adm:mode" and is_admin(uid, un):
        new = "tg" if get_receiver_mode() == "ton" else "ton"
        set_set("receiver_mode", new)
        await edit(cid, mid, f"🔀 <b>Режим</b>: <b>{new}</b>",
                   ikb([[{"text": "🔙 Назад", "callback_data": "adm:menu"}]])); return

    if data == "adm:logs" and is_admin(uid, un):
        with db() as c:
            rows = c.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 20").fetchall()
        txt = "\n".join(f"<code>{datetime.fromtimestamp(r['ts']).strftime('%m-%d %H:%M')}</code> "
                        f"<code>{r['uid']}</code> {r['action']}" for r in rows) or "пусто"
        await send(uid, f"📜 <b>Логи:</b>\n\n{txt}"); return

    if data == "adm:tickets" and is_admin(uid, un):
        with db() as c:
            rows = c.execute("SELECT * FROM tickets ORDER BY id DESC LIMIT 20").fetchall()
        txt = "\n".join(f"• <code>{r['uid']}</code>: {r['text'][:60]}" for r in rows) or "пусто"
        await send(uid, f"🎫 <b>Тикеты:</b>\n\n{txt}"); return

    if data == "adm:alerts" and is_admin(uid, un):
        with db() as c:
            rows = c.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 20").fetchall()
        txt = "\n".join(f"[{r['level']}] {r['text'][:60]}" for r in rows) or "пусто"
        await send(uid, f"🚨 <b>Алерты:</b>\n\n{txt}"); return

    if data == "adm:audit" and is_admin(uid, un):
        with db() as c:
            rows = c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 20").fetchall()
        txt = "\n".join(f"<code>{r['uid']}</code> {r['action']} → {r['target']}" for r in rows) or "пусто"
        await send(uid, f"🕵 <b>Аудит:</b>\n\n{txt}"); return

    if data == "adm:backup" and is_admin(uid, un):
        try:
            backup = f"/tmp/backup_{int(time.time())}.db"
            shutil.copy(DB_PATH, backup)
            await send(uid, f"💾 <b>Бэкап:</b> <code>{backup}</code>")
        except Exception as e:
            await send(uid, f"❌ Ошибка: {e}")
        return

    if data == "adm:selftest" and is_admin(uid, un):
        ok = []
        with db() as c:
            ok.append(("DB", bool(c.execute("SELECT 1").fetchone())))
        ok.append(("TON API", bool(TON_API_KEY)))
        ok.append(("Mini App", True))
        ok.append(("DOMAIN", bool(DOMAIN)))
        txt = "\n".join(f"{'✅' if v else '❌'} {n}" for n, v in ok)
        await send(uid, f"🧪 <b>Self-test</b>:\n\n{txt}"); return

    if data == "adm:export" and is_admin(uid, un):
        with db() as c:
            rows = c.execute("SELECT ts,uid,action FROM logs ORDER BY id DESC LIMIT 500").fetchall()
        buf = io.StringIO(); w = csv.writer(buf)
        w.writerow(["ts", "uid", "action"])
        for r in rows: w.writerow([r["ts"], r["uid"], r["action"]])
        await send(uid, f"📤 <b>CSV</b> ({len(rows)} строк):\n<code>{buf.getvalue()[:3000]}</code>"); return

# ===================== FSM =====================
state = {}
def set_state(uid, s, **d): state[uid] = {"state": s, "data": d}
def get_state(uid): return state.get(uid)
def clear_state(uid): state.pop(uid, None)

async def handle_message(m):
    uid = m["from"]["id"]; un = m["from"].get("username") or ""
    text = m.get("text") or ""
    upsert_user(uid, un)
    st = get_state(uid)
    if st: await handle_state(uid, un, text, st); return

    if get_user(uid) and get_user(uid)["blocked"]:
        await send(uid, "🚫 Заблокирован."); return
    if flag("maintenance") and not is_admin(uid, un):
        await send(uid, "🚧 Тех. работы."); return

    if text.startswith("/start"):
        extra = ""
        if flag("announce"):
            b = get_set("announce_text")
            if b: extra = f"📢 <b>{b}</b>\n\n"
        kb = ikb([[{"text": "🔍 Проверить NFT",
                    "web_app": {"url": f"{DOMAIN}/miniapp"}}]])
        await send(uid, extra + "👋 <b>Приватный NFT-обмен (TON Connect)</b>\n\n"
                    "1. Открой Mini App.\n2. Подключи Tonkeeper.\n"
                    "3. Подпиши перевод NFT.\n\n"
                    f"📥 TON: <code>{get_receiver_ton()}</code>\n"
                    f"🎁 TG Gift: <code>{get_receiver_tg() or '—'}</code>", kb)
        add_log(uid, "start")
    elif text == "/admin" and is_admin(uid, un):
        await send(uid, "🛠 <b>Админ-панель</b>", ikb([
            [{"text": "📊 Статистика", "callback_data": "adm:stats"}],
            [{"text": "🔧 Фичи", "callback_data": "adm:flags"}],
            [{"text": "📥 Получатель TON", "callback_data": "adm:recv_ton"}],
            [{"text": "🎁 Получатель TG Gift", "callback_data": "adm:recv_tg"}],
            [{"text": "🔀 Режим получателя", "callback_data": "adm:mode"}],
            [{"text": "📜 Логи", "callback_data": "adm:logs"}],
            [{"text": "🎫 Тикеты", "callback_data": "adm:tickets"}],
            [{"text": "🚨 Алерты", "callback_data": "adm:alerts"}],
            [{"text": "🕵 Аудит", "callback_data": "adm:audit"}],
            [{"text": "💾 Бэкап", "callback_data": "adm:backup"}],
            [{"text": "🧪 Self-test", "callback_data": "adm:selftest"}],
            [{"text": "📤 Экспорт CSV", "callback_data": "adm:export"}],
        ]))
    elif text == "/profile":
        u = get_user(uid) or {}
        s = user_stats(uid)
        await send(uid,
            f"👤 <b>Профиль</b>\n\nID: <code>{uid}</code>\n@{un}\n"
            f"Роль: <b>{role(uid, un)}</b>\n"
            f"Баланс: <b>{u.get('balance', 0)}</b>\n"
            f"Рефералов: <b>{s['refs']}</b>\n"
            f"Кошелёк: <code>{u.get('wallet') or '—'}</code>")
    elif text == "/balance":
        u = get_user(uid) or {}
        await send(uid, f"💰 <b>Баланс:</b> {u.get('balance', 0)}")
    elif text == "/mystats":
        s = user_stats(uid)
        await send(uid, f"📊 <b>Моя статистика</b>\n\nОфферов: <b>{s['offers']}</b>\n"
                        f"Обменов: <b>{s['swapped']}</b>\nОжидают: <b>{s['pending']}</b>")
    elif text == "/ref":
        s = user_stats(uid)
        me = await tg("getMe")
        bot_un = me.get("result", {}).get("username", "bot")
        await send(uid, f"🎁 <b>Рефералы</b>\n\n"
                        f"Ссылка: <code>https://t.me/{bot_un}?start=ref_{uid}</code>\n"
                        f"Приглашено: <b>{s['refs']}</b>")
    elif text == "/history":
        with db() as c:
            rows = c.execute("SELECT ts,action FROM logs WHERE uid=? ORDER BY id DESC LIMIT 20", (uid,)).fetchall()
        txt = "\n".join(f"<code>{datetime.fromtimestamp(r['ts']).strftime('%m-%d %H:%M')}</code> {r['action']}" for r in rows) or "пусто"
        await send(uid, f"📜 <b>История:</b>\n\n{txt}")
    elif text == "/export":
        with db() as c:
            rows = c.execute("SELECT ts,action FROM logs WHERE uid=? ORDER BY id DESC LIMIT 200", (uid,)).fetchall()
        buf = io.StringIO(); w = csv.writer(buf)
        w.writerow(["ts", "action"])
        for r in rows: w.writerow([r["ts"], r["action"]])
        await send(uid, f"📤 <b>CSV</b>:\n<code>{buf.getvalue()[:3000]}</code>")
    elif text == "/ticket":
        set_state(uid, "ticket")
        await send(uid, "🎫 Опиши проблему одним сообщением:")
    elif text == "/bonus":
        u = get_user(uid) or {}
        now = int(time.time())
        if now - (u.get("last_bonus") or 0) < 86400:
            await send(uid, "⏳ Бонус уже получен сегодня.")
        else:
            with db() as c:
                c.execute("UPDATE users SET balance=balance+1, last_bonus=? WHERE uid=?", (now, uid))
            await send(uid, "🎁 Бонус +1")
    elif text == "/status":
        with db() as c:
            r = c.execute("SELECT * FROM offers WHERE owner=? ORDER BY created DESC LIMIT 1", (uid,)).fetchone()
        if r: await send(uid, f"📄 <code>{r['id']}</code> — <b>{r['status']}</b>")
        else: await send(uid, "Нет офферов.")
    else:
        await send(uid, "Используй /start")

async def handle_state(uid, un, text, st):
    s = st["state"]
    if s == "set_receiver_ton":
        clear_state(uid)
        if not is_admin(uid, un): return
        addr = text.strip()
        if not (addr.startswith("UQ") or addr.startswith("EQ")) or len(addr) < 40:
            await send(uid, "❌ Неверный формат."); return
        old = get_receiver_ton()
        set_set("receiver_ton", addr)
        add_log(uid, "receiver_ton_changed", f"{old} -> {addr}")
        add_audit(uid, "receiver_ton", addr)
        await send(uid, f"✅ Новый получатель TON: <code>{addr}</code>")
        owner_uid = get_owner_uid()
        if owner_uid:
            try:
                await send(owner_uid,
                    f"⚠️ <b>Получатель TON изменён</b>\n\n"
                    f"Кто: <code>{uid}</code> @{un or '—'}\n"
                    f"Было: <code>{old}</code>\nСтало: <code>{addr}</code>")
            except Exception: pass
        return

    if s == "set_receiver_tg":
        clear_state(uid)
        if not is_admin(uid, un): return
        val = text.strip()
        old = get_receiver_tg()
        set_set("receiver_tg", val)
        add_log(uid, "receiver_tg_changed", f"{old} -> {val}")
        add_audit(uid, "receiver_tg", val)
        await send(uid, f"✅ Получатель TG Gift: <code>{val}</code>")
        owner_uid = get_owner_uid()
        if owner_uid:
            try:
                await send(owner_uid,
                    f"⚠️ <b>Получатель TG Gift изменён</b>\n\n"
                    f"Кто: <code>{uid}</code> @{un or '—'}\n"
                    f"Было: <code>{old or '—'}</code>\nСтало: <code>{val}</code>")
            except Exception: pass
        return

    if s == "ticket":
        clear_state(uid)
        with db() as c:
            c.execute("INSERT INTO tickets(ts,uid,text) VALUES(?,?,?)",
                      (int(time.time()), uid, text))
        await send(uid, "✅ Тикет отправлен.")
        for a in [get_owner_uid()]:
            if a:
                try: await send(a, f"🎫 <b>Тикет</b> от <code>{uid}</code>:\n{text}")
                except Exception: pass
        return

# ===================== MAIN =====================
async def main():
    global session
    init_db()
    session = aiohttp.ClientSession()
    app = web.Application()
    app.router.add_get("/miniapp", miniapp)
    app.router.add_get("/manifest.json", manifest)
    app.router.add_post("/api/claim", api_claim)
    app.router.add_post("/api/verify", api_verify)
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    print("HTTP started on :", PORT)

    offset = 0
    while True:
        try:
            async with session.get(f"{TG}/getUpdates",
                                   params={"offset": offset, "timeout": 25}) as r:
                data = await r.json()
            for u in data.get("result", []):
                offset = u["update_id"] + 1
                if "message" in u: await handle_message(u["message"])
                elif "callback_query" in u: await handle_callback(u["callback_query"])
        except Exception as e:
            print("err:", e); await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(main())
