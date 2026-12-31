"""Crash reports and API usage for the owner; optional ClamAV scan of uploads."""
import asyncio, json, logging, os, re, secrets, shutil, tempfile, time, traceback
from datetime import timedelta
from pathlib import Path
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiohttp import web
from aiogram.types import BufferedInputFile, CallbackQuery, Message
import config, core, wallet
from db import q
from keyboards import kb, main_menu

rp = Router()
owner = F.from_user.id == config.OWNER_ID
back = [("⬅️ পেছনে", "g:report")]

def _table():
    q("CREATE TABLE IF NOT EXISTS crashes(n INTEGER PRIMARY KEY, time REAL, kind TEXT, detail TEXT)")

def record_crash(error):
    _table()
    trace = "".join(traceback.format_exception(type(error), error, error.__traceback__))[-1500:]
    token = config.BOT_TOKEN
    if token:
        trace = trace.replace(token, "[token]")
    q("INSERT INTO crashes(time,kind,detail) VALUES(?,?,?)", time.time(), type(error).__name__, trace)
    q("DELETE FROM crashes WHERE n <= (SELECT MAX(n) FROM crashes) - 100")

def crash_text():
    _table()
    rows = q("SELECT time,kind,detail FROM crashes ORDER BY n DESC LIMIT 5")
    return "\n\n".join(f"{time.strftime('%m-%d %H:%M', time.gmtime(t))} UTC {k}\n{d[-500:]}" for t, k, d in rows) or "কোনো crash নেই"

def usage_text():
    day = str(core.now().date())
    total = lambda like: q("SELECT COALESCE(SUM(tokens),0) FROM usage WHERE day LIKE ?", like)[0][0]
    top = q("SELECT user,SUM(tokens) t FROM usage WHERE day LIKE ? GROUP BY user ORDER BY t DESC LIMIT 10", day[:7] + "%")
    apis = q("SELECT name,ok,fail FROM ai_stats")
    return (f"আজ: {total(day)} token\nএই মাস: {total(day[:7] + '%')} token\n\nAPI (সফল/ব্যর্থ):\n"
            + ("\n".join(f"{n}: {ok}/{fail}" for n, ok, fail in apis) or "এখনো কোনো call নেই")
            + "\n\nএই মাসে সবচেয়ে বেশি ব্যবহার:\n" + ("\n".join(f"{u}: {t}" for u, t in top) or "কেউ নেই"))

def day_text(day):
    """Numbers for one day (UTC date as text)."""
    _table()
    one = lambda sql, *a: q(sql, *a)[0][0]
    start = time.mktime(time.strptime(day, "%Y-%m-%d")) - time.timezone
    return (f"📊 {day} (UTC)-এর রিপোর্ট\n"
            f"মোট user: {one('SELECT COUNT(*) FROM users')}\n"
            f"Build: {one('SELECT COUNT(*) FROM builds WHERE day=?', day)}\n"
            f"Token খরচ: {one('SELECT COALESCE(SUM(tokens),0) FROM usage WHERE day LIKE ?', day)}\n"
            f"Error: {one('SELECT COUNT(*) FROM crashes WHERE time>=? AND time<?', start, start + 86400)}")

async def send_daily(bot):
    """Once a day: yesterday's report and an encrypted backup file to the owner. Safe across restarts."""
    import backup, control
    today = core.now().date()
    if control.flag("noreport") == "1" or control.flag("reported") == str(today):
        return False
    name = backup.create("daily")
    sent = await bot.send_document(config.OWNER_ID, BufferedInputFile((config.BACKUP_DIR / name).read_bytes(), name),
                                   caption=day_text(str(today - timedelta(days=1))))
    if sent and not nearly_empty():      # never let an empty database replace a good pinned backup
        await bot.pin_chat_message(config.OWNER_ID, sent.message_id, disable_notification=True)
    control.set_flag("reported", str(today))
    return True

def grant(uid, n):
    wallet._set(f"grant:{uid}", int(wallet._get(f"grant:{uid}", "0")) + n)

def redeem(uid, code):
    code = code.strip().upper()
    tokens, left = (int(x) for x in wallet._get(f"coupon:{code}", "0|0").split("|"))
    if not wallet.enabled() or left < 1:
        return "কুপনটি চলছে না।"
    if wallet._get(f"coupon:{code}:{uid}"):
        return "এই কুপন আপনি আগেই নিয়েছেন।"
    wallet._set(f"coupon:{code}", f"{tokens}|{left - 1}")
    wallet._set(f"coupon:{code}:{uid}", 1)
    grant(uid, tokens)
    return f"{tokens} token যোগ হয়েছে।"

def refer(new, by):
    """Both get the bonus, only for someone who has not used the bot yet."""
    bonus = int(wallet._get("ref_tokens", "0") or 0)
    used = q("SELECT 1 FROM usage WHERE user=? UNION SELECT 1 FROM projects WHERE owner=?", new, new)
    if (not bonus or not wallet.enabled() or new == by or used or wallet._get(f"referred:{new}")
            or not q("SELECT 1 FROM users WHERE id=?", by)):
        return 0
    wallet._set(f"referred:{new}", by)
    grant(new, bonus)
    grant(by, bonus)
    return bonus

@rp.message(CommandStart(deep_link=True), F.chat.type == "private")
async def start_link(m: Message, command: CommandObject):
    a = command.args or ""
    core.user(m.from_user.id)
    bonus = refer(m.from_user.id, int(a[4:])) if a.startswith("ref_") and a[4:].isdigit() else 0
    await m.answer(f"স্বাগতম! {bonus} token বোনাস পেয়েছেন।" if bonus else "স্বাগতম!",
                   reply_markup=main_menu(m.from_user.id == config.OWNER_ID))

@rp.message(Command("refer"), F.chat.type == "private")
async def my_link(m: Message, bot: Bot):
    me = await bot.me()
    await m.answer(f"আপনার লিংক: https://t.me/{me.username}?start=ref_{m.from_user.id}")

@rp.message(Command("redeem"), F.chat.type == "private")
async def redeem_command(m: Message, command: CommandObject):
    await m.answer(redeem(m.from_user.id, command.args) if command.args else "/redeem CODE")

@rp.message(Command("coupon"), owner)
async def make_coupon(m: Message, command: CommandObject):
    a = (command.args or "").split()
    if len(a) != 3 or not (a[1].isdigit() and a[2].isdigit()):
        return await m.answer("/coupon CODE token কতজন")
    wallet._set(f"coupon:{a[0].upper()}", f"{a[1]}|{a[2]}")
    note = "" if wallet.enabled() else "\n⚠️ আগে /freetokens চালু করুন, নাহলে কুপন চলবে না।"
    await m.answer(f"কুপন তৈরি: {a[0].upper()}\nUser লিখবে: /redeem {a[0].upper()}{note}")

@rp.message(Command("refbonus"), owner)
async def ref_bonus(m: Message, command: CommandObject):
    if not (command.args or "").isdigit():
        return await m.answer("/refbonus token")
    wallet._set("ref_tokens", command.args)
    await m.answer("সেভ হয়েছে। User /refer লিখে লিংক পাবে।")

@rp.message(Command("user"), owner)
async def find_user(m: Message, command: CommandObject):
    a = (command.args or "").strip()
    if not a.isdigit() or not q("SELECT 1 FROM users WHERE id=?", int(a)):
        return await m.answer("এই ID-র কোনো user নেই।")
    uid = int(a)
    one = lambda sql: q(sql, uid)[0][0]
    await m.answer(f"User {uid} ({core.user(uid)['role']})\n{wallet.describe(uid)}\n"
                   f"মোট token খরচ: {one('SELECT COALESCE(SUM(tokens),0) FROM usage WHERE user=?')}\n"
                   f"Project: {one('SELECT COUNT(*) FROM projects WHERE owner=?')}\n"
                   f"Build: {one('SELECT COUNT(*) FROM builds WHERE user=?')}")

@rp.message(Command("trx"), F.chat.type == "private")
async def send_trx(m: Message, command: CommandObject, bot: Bot):
    trx = (command.args or "").strip().upper()
    if not (6 <= len(trx) <= 30 and trx.isalnum()):
        return await m.answer("পেমেন্টের পর লিখুন: /trx ট্রানজ্যাকশনID")
    if wallet._get(f"trx:{trx}"):
        return await m.answer("এই ID আগেই জমা হয়েছে।")
    wallet._set(f"trx:{trx}", f"{m.from_user.id}|wait")
    if await match(trx, bot):
        return
    await bot.send_message(config.OWNER_ID, f"💰 পেমেন্ট যাচাই করুন\nUser: {m.from_user.id}\nTrxID: {trx}", reply_markup=kb(
        [(f"✅ {n}k token", f"trx:{trx}:{n * 1000}") for n in (10, 50, 200)], [("❌ বাতিল", f"trx:{trx}:0")]))
    await m.answer("জমা হয়েছে। মালিক যাচাই করলে জানানো হবে।")

@rp.callback_query(F.data.startswith("trx:"), owner)
async def decide_trx(c: CallbackQuery, bot: Bot):
    _, trx, tokens = c.data.split(":")
    uid, state = (wallet._get(f"trx:{trx}") or "0|none").split("|")
    if state != "wait":
        return await c.answer("এটার সিদ্ধান্ত আগেই হয়েছে।", show_alert=True)
    if int(tokens) and not wallet.enabled():
        return await c.answer("আগে /freetokens চালু করুন।", show_alert=True)
    wallet._set(f"trx:{trx}", f"{uid}|done")
    if int(tokens):
        grant(int(uid), int(tokens))
    await c.message.edit_text(f"TrxID {trx}: " + (f"{tokens} token দেওয়া হয়েছে।" if int(tokens) else "বাতিল।"))
    await bot.send_message(int(uid), f"আপনার পেমেন্টে {tokens} token যোগ হয়েছে।" if int(tokens) else "পেমেন্টটি যাচাই করা যায়নি।")

def web_link(uid, pid):
    """A secret address where this app runs in a browser. '' if the project is not the user's or no address is set."""
    base = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
    if not base or wallet._get("noweb") == "1" or not q("SELECT 1 FROM projects WHERE id=? AND owner=?", pid, uid):
        return ""
    token = wallet._get(f"webof:{pid}")
    if not token:
        token = secrets.token_urlsafe(16)
        wallet._set(f"webof:{pid}", token)
        wallet._set(f"web:{token}", f"{uid}|{pid}")
    return f"{base}/app/{token}"

async def web_page(request):
    import appwriter, extra30
    saved = wallet._get(f"web:{request.match_info['token']}")
    if not saved or wallet._get("noweb") == "1":
        raise web.HTTPNotFound()
    uid, pid = (int(x) for x in saved.split("|"))
    assets = extra30.assets_of(uid, pid)
    if "index.html" not in assets:
        raise web.HTTPNotFound()
    return web.Response(body=appwriter.preview(assets), content_type="text/html", charset="utf-8",
                        headers={"Content-Security-Policy": "sandbox allow-scripts allow-same-origin",
                                 "X-Robots-Tag": "noindex"})

def app_buttons(pid):
    return kb([(f"{n}⭐", f"rate:{pid}:{n}") for n in range(1, 6)], [("🔗 ওয়েব লিংক", f"weblink:{pid}"), ("📤 শেয়ার", f"share:{pid}")])

@rp.callback_query(F.data.startswith("weblink:"))
async def send_link(c: CallbackQuery):
    link = web_link(c.from_user.id, int(c.data.split(":")[1]))
    await c.answer()
    await c.message.answer(link or "এই অ্যাপের ওয়েব লিংক এখন দেওয়া যাচ্ছে না।")

@rp.callback_query(F.data.startswith("rate:"))
async def rate(c: CallbackQuery, bot: Bot):
    _, pid, stars = c.data.split(":")
    if not q("SELECT 1 FROM projects WHERE id=? AND owner=?", int(pid), c.from_user.id):
        return await c.answer("এটা আপনার অ্যাপ নয়।")
    first = not wallet._get(f"rate:{pid}")
    wallet._set(f"rate:{pid}", stars)
    await c.answer("ধন্যবাদ!")
    if first and int(stars) <= 2:
        await bot.send_message(config.OWNER_ID, f"⚠️ কম রেটিং: অ্যাপ {pid}, {stars}⭐ (user {c.from_user.id})")

@rp.message(Command("ratings"), owner)
async def ratings(m: Message):
    rows = [int(v) for (v,) in q("SELECT value FROM prefs WHERE key LIKE 'rate:%'")]
    await m.answer(f"মোট রেটিং: {len(rows)}\nগড়: {sum(rows) / len(rows):.1f}⭐" if rows else "এখনো কোনো রেটিং নেই।")

def share_code(uid, pid):
    if not q("SELECT 1 FROM projects WHERE id=? AND owner=?", pid, uid):
        return ""
    code = wallet._get(f"shareof:{pid}")
    if not code:
        code = secrets.token_hex(4)
        wallet._set(f"shareof:{pid}", code)
        wallet._set(f"share:{code}", f"{uid}|{pid}")
    return code

@rp.callback_query(F.data.startswith("share:"))
async def share(c: CallbackQuery):
    code = share_code(c.from_user.id, int(c.data.split(":")[1]))
    await c.answer()
    await c.message.answer(f"যাকে দেবেন সে বটে লিখবে:\n/copy {code}" if code else "এটা আপনার অ্যাপ নয়।")

@rp.message(Command("copy"), F.chat.type == "private")
async def copy_app(m: Message, command: CommandObject):
    import apphandlers, extra30
    saved = wallet._get(f"share:{(command.args or '').strip().lower()}")
    if not saved:
        return await m.answer("/copy কোড (কোডটি ভুল হলে কাজ করবে না)")
    uid, pid = (int(x) for x in saved.split("|"))
    assets = extra30.assets_of(uid, pid)
    if not assets:
        return await m.answer("অ্যাপটি আর পাওয়া যাচ্ছে না।")
    name = q("SELECT name FROM projects WHERE id=?", pid)[0][0]
    await apphandlers.offer(m, m.from_user.id, name, assets=assets)

TUTORIAL = {
    "bn": "🎓 ৩ ধাপে অ্যাপ\n১) \"অ্যাপ বানান\" চাপুন বা লিখুন কী চান\n২) নাম আর আইকন দিন\n৩) অনুমোদন দিয়ে APK ইনস্টল করুন\nবদলাতে চাইলে শুধু লিখুন, যেমন: রং লাল করো",
    "en": "🎓 An app in 3 steps\n1) Tap \"Make app\" or just type what you want\n2) Give a name and icon\n3) Approve, then install the APK\nTo change it, just type the change.",
}
ENGLISH = {"📱 অ্যাপ বানান": "📱 Make app", "📂 আমার অ্যাপ": "📂 My apps", "❓ সাহায্য": "❓ Help",
           "বাতিল": "Cancel", "✏️ এটাই বদলাও": "✏️ Change this one", "🆕 নতুন অ্যাপ": "🆕 New app",
           "🔗 ওয়েব লিংক": "🔗 Web link", "📤 শেয়ার": "📤 Share"}

def english(uid):
    return wallet._get(f"lang:{uid}") == "English"

@rp.message(Command("tutorial"), F.chat.type == "private")
async def tutorial(m: Message):
    await m.answer(TUTORIAL["en" if english(m.from_user.id) else "bn"])

async def translate_buttons(make_request, bot, method):
    """Outgoing messages: English button labels for users who chose /lang en."""
    keys, chat = getattr(method, "reply_markup", None), getattr(method, "chat_id", None)
    if chat and english(chat):
        change = {}
        buttons = [b for row in getattr(keys, "inline_keyboard", None) or [] for b in row]
        field = "caption" if getattr(method, "caption", None) else "text"
        body = getattr(method, field, None)
        texts = ([body] if isinstance(body, str) else []) + [b.text for b in buttons]
        words = await to_english(texts)
        if isinstance(body, str):
            change[field] = words[body]
        if buttons:
            change["reply_markup"] = keys.model_copy(update={"inline_keyboard": [
                [b.model_copy(update={"text": words[b.text]}) for b in row] for row in keys.inline_keyboard]})
        method = method.model_copy(update=change)
    return await make_request(bot, method)

async def to_english(texts):
    """{original: English}. Unknown ones are asked from the AI once; on any problem the original stays."""
    import ai, hashlib
    done, ask = {}, []
    for t in dict.fromkeys(texts):
        saved = ENGLISH.get(t) or wallet._get("en:" + hashlib.sha256(t.encode()).hexdigest())
        if saved or not re.search("[\u0980-\u09ff]", t) or len(t) > 1500:
            done[t] = saved or t
        else:
            ask.append(t)
    if ask:
        try:
            reply, _ = await asyncio.wait_for(ai.ask(
                "Translate each Bangla string of this JSON array to English. Keep commands, numbers, HTML tags and emoji. "
                "Reply with only a JSON array of the same length.", json.dumps(ask, ensure_ascii=False), 3000), 30)
            out = json.loads(reply[reply.index("["):reply.rindex("]") + 1])
            if len(out) == len(ask):
                for t, e in zip(ask, out):
                    if isinstance(e, str) and e:
                        wallet._set("en:" + hashlib.sha256(t.encode()).hexdigest(), e[:1900])
                        done[t] = e
        except Exception:
            logging.warning("translation skipped", exc_info=True)
    return {t: done.get(t, t) for t in texts}

def nearly_empty():
    return q("SELECT COUNT(*) FROM users")[0][0] <= 1 and not q("SELECT 1 FROM projects LIMIT 1")

async def auto_restore(bot):
    """After a server reset: bring the data back from the backup pinned in the owner's chat."""
    import backup, hashlib
    if not nearly_empty():
        return False
    doc = getattr((await bot.get_chat(config.OWNER_ID)).pinned_message, "document", None)
    if not doc or not doc.file_name.endswith("-daily.enc"):
        return False
    data = (await bot.download(doc)).read()
    name = os.path.basename(doc.file_name)
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    (config.BACKUP_DIR / name).write_bytes(data)
    backup.save_index([b for b in backup.index() if b["name"] != name] + [
        {"name": name, "time": core.now().isoformat(), "pinned": False, "sha256": hashlib.sha256(data).hexdigest()}])
    backup.restore(name, apply=True)
    await bot.send_message(config.OWNER_ID, "♻️ সার্ভার রিসেট হয়েছিল, pin করা backup থেকে data ফেরানো হয়েছে।")
    return True

def _remote(run):
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=15) as pg:
        pg.execute("CREATE TABLE IF NOT EXISTS bot_state(id int PRIMARY KEY, data bytea, saved timestamptz)")
        return run(pg)

async def cloud_save():
    """Put an encrypted copy of the data in Postgres. An empty database never overwrites it."""
    import backup
    if not os.getenv("DATABASE_URL") or nearly_empty():
        return False
    name = backup.create("cloud")
    blob = (config.BACKUP_DIR / name).read_bytes()
    await asyncio.to_thread(_remote, lambda pg: pg.execute("INSERT INTO bot_state VALUES(1,%s,now()) ON CONFLICT(id) DO UPDATE "
                                  "SET data=excluded.data, saved=excluded.saved", (blob,)))     # off the main loop: the bot stays responsive
    (config.BACKUP_DIR / name).unlink()
    backup.save_index([b for b in backup.index() if b["name"] != name])
    return True

def cloud_restore():
    if not os.getenv("DATABASE_URL") or not nearly_empty():
        return False
    row = _remote(lambda pg: pg.execute("SELECT data FROM bot_state WHERE id=1").fetchone())
    if not row:
        return False
    restore_blob(bytes(row[0]), "cloud-restore.enc")
    return True

def restore_blob(data, name):
    import backup, hashlib
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    (config.BACKUP_DIR / name).write_bytes(data)
    backup.save_index([b for b in backup.index() if b["name"] != name] + [
        {"name": name, "time": core.now().isoformat(), "pinned": False, "sha256": hashlib.sha256(data).hexdigest()}])
    backup.restore(name, apply=True)

async def cloud_loop():
    try:
        cloud_restore()
    except Exception:
        logging.exception("cloud restore failed")
    while os.getenv("DATABASE_URL"):
        await asyncio.sleep(600)
        try:
            await cloud_save()
        except Exception:
            logging.exception("cloud save failed")

# 2: bKash / Nagad: the owner forwards the payment SMS, the user's TrxID is matched with it
def read_sms(text):
    trx = re.search(r"(?:TrxID|TxnID|Txn ID)\s*[:\-]?\s*([A-Z0-9]{6,30})", text, re.I)
    money = re.search(r"(?:received|Amount)\D{0,20}?(?:Tk|BDT)\.?\s*([\d,]+(?:\.\d+)?)", text, re.I)
    if trx and money:
        return trx[1].upper(), int(float(money[1].replace(",", "")))
    return None

async def match(trx, bot):
    """Give tokens when both the owner's SMS and the user's TrxID are in. Each TrxID pays once."""
    taka, rate = int(wallet._get(f"sms:{trx}", "0") or 0), int(wallet._get("rate", "0") or 0)
    uid, state = (wallet._get(f"trx:{trx}") or "0|none").split("|")
    if not (taka and rate and state == "wait" and wallet.enabled()):
        return False
    wallet._set(f"trx:{trx}", f"{uid}|done")
    grant(int(uid), taka * rate)
    await bot.send_message(int(uid), f"পেমেন্ট মিলেছে: {taka} টাকা, {taka * rate} token যোগ হলো।")
    await bot.send_message(config.OWNER_ID, f"✅ {trx}: {taka} টাকা, user {uid}, {taka * rate} token")
    return True

@rp.message(owner, F.chat.type == "private", F.text.regexp(r"(?is)(?=.*(TrxID|TxnID|Txn ID))(?=.*(Tk|BDT))"))
async def payment_sms(m: Message, bot: Bot):
    found = read_sms(m.text)
    if not found:
        return await m.answer("এটা টাকা পাওয়ার SMS বলে বোঝা গেল না।")
    trx, taka = found
    wallet._set(f"sms:{trx}", taka)
    if not await match(trx, bot):
        await m.answer(f"SMS রাখা হলো: {trx}, {taka} টাকা। User /trx {trx} পাঠালে মিলবে। (/rate আর /freetokens চালু থাকতে হবে)")

@rp.message(Command("rate"), owner)
async def set_rate(m: Message, command: CommandObject):
    if not (command.args or "").isdigit():
        return await m.answer("/rate প্রতি ১ টাকায় কত token")
    wallet._set("rate", command.args)
    await m.answer(f"১ টাকা = {command.args} token")

ORDER_KEYS = kb([("➕ নির্দেশ যোগ করুন", "ord:add"), ("👁 দেখুন", "ord:show")],
                [("↩ শেষেরটা মুছুন", "ord:pop"), ("🗑 সব মুছুন", "ord:ask")], [("⬅️ Owner Settings", "owner")])
DONE_KEYS = kb([("✅ শেষ", "ord:done")])

def order_status():
    import ai
    used = len("\n".join(ai.orders()))
    return f"📜 আমার নির্দেশ\n{len(ai.orders())}টি অংশ, {used}/{ai.ORDERS_MAX} অক্ষর"

def add_order(text):
    """Save one more piece. Returns False when it would pass the limit."""
    import ai
    items = [*ai.orders(), text.strip()]
    if len("\n".join(items)) > ai.ORDERS_MAX:
        return False
    wallet._set("orders", json.dumps(items, ensure_ascii=False))
    return True

@rp.message(Command("orders"), owner)
async def orders_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(order_status(), reply_markup=ORDER_KEYS)

@rp.callback_query(F.data.startswith("ord:"), owner)
async def orders_button(c: CallbackQuery, state: FSMContext):
    import ai
    what = c.data[4:]
    await c.answer()
    if what == "add":
        await state.set_state("orders")
        return await c.message.answer("নির্দেশ লিখে পাঠান। লম্বা হলে কয়েকটা মেসেজে বা .txt ফাইলে দিন। শেষ হলে ✅ চাপুন।",
                                      reply_markup=DONE_KEYS)
    if what == "show":
        text = "\n\n".join(ai.orders())
        if not text:
            return await c.message.answer("এখনো কোনো নির্দেশ নেই।")
        return await c.message.answer_document(BufferedInputFile(text.encode(), "orders.txt"))
    if what == "ask":
        return await c.message.answer("সব নির্দেশ মুছে যাবে। নিশ্চিত?", reply_markup=kb(
            [("হ্যাঁ, মুছুন", "ord:clear"), ("না", "ord:done")]))
    if what == "pop":
        wallet._set("orders", json.dumps(ai.orders()[:-1], ensure_ascii=False))
    if what == "clear":
        wallet._set("orders", "[]")
    await state.clear()
    await c.message.answer(order_status(), reply_markup=ORDER_KEYS)

async def keep(m, text):
    if not add_order(text):
        return await m.answer("৫০,০০০ অক্ষরের সীমা পেরিয়ে যাবে, তাই এই অংশ রাখা হলো না।", reply_markup=DONE_KEYS)
    await m.answer(order_status() + "\nআরও পাঠান, বা ✅ চাপুন।", reply_markup=DONE_KEYS)

@rp.message(StateFilter("orders"), F.text, ~F.text.startswith("/"), owner)
async def order_text(m: Message):
    await keep(m, m.text)

@rp.message(StateFilter("orders"), F.document, owner)
async def order_file(m: Message, bot: Bot):
    if not (m.document.file_name or "").lower().endswith((".txt", ".md")) or m.document.file_size > 300_000:
        return await m.answer(".txt বা .md ফাইল দিন (৫০,০০০ অক্ষরের মধ্যে)।")
    await keep(m, (await bot.download(m.document)).read().decode("utf-8", "ignore"))

def failures():
    return q("SELECT COALESCE(SUM(fail),0) FROM ai_stats")[0][0]

async def report_loop(bot):
    try:
        await auto_restore(bot)
    except Exception:
        logging.exception("auto restore failed")
    seen = failures()
    while True:
        try:
            now = failures()
            if now - seen >= 10:
                await bot.send_message(config.OWNER_ID, f"⚠️ গত ১ ঘণ্টায় AI call {now - seen} বার ব্যর্থ। API key-র limit দেখুন।")
            seen = now
            await send_daily(bot)
        except Exception:
            logging.exception("daily report failed")
        await asyncio.sleep(3600)

async def malware(data):
    """True = infected, False = clean, None = ClamAV is not installed or could not scan."""
    exe = shutil.which("clamscan")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "upload.bin"
        path.write_bytes(data)
        process = await asyncio.create_subprocess_exec(exe, "--no-summary", str(path),
                                                       stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        try:
            code = await asyncio.wait_for(process.wait(), 180)
        except asyncio.TimeoutError:
            process.kill()
            return None
    return {0: False, 1: True}.get(code)

@rp.callback_query(F.data == "crashes", owner)
async def crashes(c: CallbackQuery):
    await c.message.answer(crash_text()[:4000], reply_markup=kb(back))
    await c.answer()

@rp.callback_query(F.data == "usage", owner)
async def usage(c: CallbackQuery):
    await c.message.answer(usage_text()[:4000], reply_markup=kb(back))
    await c.answer()
