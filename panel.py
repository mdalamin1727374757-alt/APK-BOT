"""Button-only Owner Settings: every owner command can be run without typing it."""
import hashlib, shutil
import limits
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message, Update
import secrets, time
import ai, apphandlers, backup, config, control, core, slots
from aiogram.exceptions import TelegramBadRequest
from db import q
from keyboards import kb

pn = Router()
owner = F.from_user.id == config.OWNER_ID
private = F.message.chat.type == "private"

# One place for every owner setting. Each section lists rows of buttons.
# ("cmd", label, question) runs a command (question None = at once); ("@callback", label) opens a screen;
# ("flag:key", label) is an on/off switch.
SECTIONS = {
    "premium": ("💎 Token ও Premium", [
        ("@premium", "বর্তমান Token ও Plan দেখুন"),
        ("freetokens", "Free token ঠিক করুন", "প্রত্যেক user মোট কত free token পাবে? (বন্ধ করতে off)"),
        ("give", "User-কে বেশি token", "User ID আর token লিখুন, যেমন: 123456789 50000"),
        ("addplan", "Plan যোগ/বদল", "নাম stars দিন token (token 0 = অসীম), যেমন: month 100 30 500000"),
        ("delplan", "Plan মুছুন", "Plan-এর নাম লিখুন"),
        ("setplan", "বিনামূল্যে Plan দিন", "ID premium|vip|free দিন"),
        ("paid", "Payment লিখে রাখুন", "userID টাকা TrxID"),
        ("payments", "হাতে লেখা Payment", None), ("subscriptions", "Subscription তালিকা", None),
        ("reply", "Support উত্তর", "ID বার্তা")]),
    "users": ("👥 User, অনুমতি ও সীমা", [
        ("users", "User তালিকা", None), ("access", "অনুমতি বদলান", "User ID লিখুন"),
        ("ban", "Ban", "User ID"), ("unban", "Unban", "User ID"),
        ("admin", "Admin যোগ/বাদ", "add ID অথবা del ID"), ("deluser", "User মুছুন", "User ID"),
        ("quota", "একজনের দৈনিক সীমা", "User ID আর দৈনিক token, যেমন: 123456789 500000 (0 = আনলিমিটেড)"),
        ("perm", "একজনের Feature বন্ধ/চালু", "User ID, feature, on/off লিখুন, যেমন: 123456789 ai_builder off\nFeature: " + ", ".join(core.FEATURES)),
        ("user", "User খোঁজা", "User ID"),
        ("coupon", "Coupon বানান", "CODE token কতজন, যেমন: EID50 5000 20"),
        ("rate", "bKash/Nagad দর", "প্রতি ১ টাকায় কত token?"),
        ("refbonus", "Refer বোনাস", "প্রতি refer-এ কত token (0 = বন্ধ)"),
        ("dailyall", "সবার দৈনিক সীমা", "দৈনিক token সংখ্যা (0 = আনলিমিটেড)"),
        ("@limits", "অন্যান্য সীমা")]),
    "ai": ("🤖 AI সেটিংস", [
        ("orders", "📜 আমার নির্দেশ", None), ("@settings", "আমার টাস্ক Token"), ("@o:prov", "AI ক্রম"), ("@models", "AI Model"), ("flag:team", "কোড পরীক্ষক AI"),
        ("standard", "Quality ফাইল দেখুন", None), ("setstandard", "Quality ফাইল বদলান", "নতুন .md ফাইলটি পাঠান")]),
    "build": ("🧱 Build ও App", [
        ("@jobs:all", "Build Queue"), ("buildrepo", "GitHub repo", "username/repository"),
        ("keystore", "Keystore", None), ("unity", "📦 Unity স্ক্রিপ্ট", None),
        ("playkey", "Play Store signing", None), ("aab", "Play Store ফাইল (AAB)", "Project ID"),
        ("publish", "APK publish", "আগে APK ফাইলটি পাঠান"),
        ("approval", "Build অনুমোদন", "on অথবা off"), ("demo", "Demo mode", "on অথবা off"),
        ("tadmin", "Template ম্যানেজ", "ID public|premium|private|delete"),
        ("@workers", "একসাথে কয়টি Build"), ("@aabusers", "📦 User-দের AAB ফাইল")]),
    "bot": ("📣 বট ও মেনু", [
        ("broadcast", "সবাইকে মেসেজ", "বার্তা লিখুন"), ("@groups", "গ্রুপ সেটিংস"),
        ("addbutton", "Button যোগ", "নাম | লেখা-বা-লিংক"), ("delbutton", "Button মুছুন", "Button-এর নাম"),
        ("movebutton", "Button সরান", "নাম এবং অবস্থান"), ("export", "Menu export", None),
        ("import", "Menu import", "spec.json ফাইলটি পাঠান"), ("reset", "Menu reset", None)]),
    "security": ("🔒 নিরাপত্তা", [
        ("flag:private", "শুধু আমি/Admin"), ("flag:maintenance", "Maintenance"),
        ("flag:noreport", "দৈনিক রিপোর্ট বন্ধ"),
        ("flag:noweb", "ওয়েব লিংক বন্ধ"),
        ("ratings", "অ্যাপ রেটিং", None),
        ("@kills", "Feature বন্ধ/চালু"), ("audit", "Audit log", None)]),
    "data": ("💾 Backup ও Data", [
        ("backup", "Backup নিন", None), ("backups", "Backup তালিকা", None), ("pin", "Pin", "backup-এর নাম"),
        ("restore", "Restore", "নাম (প্রয়োগ করতে নাম yes)"),
        ("@bkget", "⬇️ Backup ফাইল নামান"), ("@bkput", "⬆️ Backup ফেরান"), ("@bkdel", "🗑 Backup মুছুন"),
        ("cleanup", "পুরোনো version মুছুন", "রাখার সংখ্যা (যেমন 3)"),
        ("retention", "পুরোনো হিসাব মুছুন", "দিন (কমপক্ষে 35)"), ("@wipe", "⚠️ সব Data মুছুন")]),
    "report": ("📈 Monitor ও রিপোর্ট", [
        ("@monitor", "Monitor"), ("@crashes", "Crash Report"), ("@usage", "API ব্যবহার"),
        ("system", "Server অবস্থা", None),
        ("@stats", "Statistics"), ("analytics", "Analytics", None)]),
}
COMMANDS = {item[0]: item[2] for _, items in SECTIONS.values() for item in items if len(item) == 3}
MODELS = {p[0]: p[3] for p in config.PROVIDERS}
cancel = [("বাতিল", "owner")]
# Commands that need several values are asked one at a time: (question, "n" number | list of choices | None text)
UID, ONOFF = ("User ID লিখুন", "n"), ("চালু না বন্ধ?", ["on", "off"])
STEPS = {
    "give": [UID, ("কত token দেবেন?", "n")],
    "addplan": [("Plan-এর নাম? (এক শব্দ, যেমন month)", None), ("দাম কত Stars?", "n"),
                ("কত দিন চলবে?", "n"), ("কত token? (0 = অসীম)", "n")],
    "setplan": [UID, ("কোন plan?", ["free", "premium", "vip"]), ("কত দিন?", "n")],
    "paid": [UID, ("কত টাকা?", "n"), ("TrxID লিখুন", None)],
    "reply": [UID, ("বার্তাটি লিখুন", "text")],
    "admin": [("যোগ না বাদ?", ["add", "del"]), UID],
    "quota": [UID, ("দৈনিক কত token? (0 = আনলিমিটেড)", "n")],
    "perm": [UID, ("কোন feature?", list(core.FEATURES)), ONOFF],
    "coupon": [("Coupon code? (যেমন EID50)", None), ("কত token?", "n"), ("কতজন নিতে পারবে?", "n")],
    "addbutton": [("Button-এর নাম?", "text"), ("Button চাপলে কী লেখা বা লিংক দেখাবে?", "text")],
}

def ask_step(cmd, i):
    question, kind = STEPS[cmd][i]
    choices = [(c, f"pv:{c}") for c in kind] if isinstance(kind, list) else []
    return question, kb(*[choices[n:n + 2] for n in range(0, len(choices), 2)], cancel)

async def take(value, message, user, state, bot, dispatcher):
    data = await state.get_data()
    cmd, values = data.get("cmd"), data.get("values")
    if cmd not in STEPS or values is None:
        return
    kind = STEPS[cmd][len(values)][1]
    bad = (kind == "n" and not value.isdigit()) or (isinstance(kind, list) and value not in kind) \
        or (kind is None and len(value.split()) != 1) or not value
    if bad:
        return await message.answer("ঠিকভাবে লিখুন। " + ask_step(cmd, len(values))[0], reply_markup=ask_step(cmd, len(values))[1])
    values = [*values, value]
    if len(values) < len(STEPS[cmd]):
        await state.update_data(values=values)
        text, keys = ask_step(cmd, len(values))
        return await message.answer(text, reply_markup=keys)
    await state.clear()
    joined = (" | " if cmd == "addbutton" else " ").join(values)
    await replay(dispatcher, bot, message, user, f"/{cmd} {joined}")

@pn.message(StateFilter("pstep"), F.text, ~F.text.startswith("/"), owner)
async def step_text(m: Message, state: FSMContext, bot: Bot, dispatcher: Dispatcher):
    await take(m.text.strip(), m, m.from_user, state, bot, dispatcher)

@pn.callback_query(StateFilter("pstep"), F.data.startswith("pv:"), owner, private)
async def step_choice(c: CallbackQuery, state: FSMContext, bot: Bot, dispatcher: Dispatcher):
    await c.answer()
    await take(c.data[3:], c.message, c.from_user, state, bot, dispatcher)

def main_panel():
    buttons = [(title, f"g:{key}") for key, (title, _) in SECTIONS.items()]
    return kb([("🔑 API Keys (Gemini, Groq, OpenAI, OpenRouter, GitHub)", "keys")],
              *[buttons[i:i + 2] for i in range(0, len(buttons), 2)], [("⬅️ Menu", "home")])

def section_menu(key):
    buttons = []
    for item in SECTIONS[key][1]:
        target, label = item[0], item[1]
        if target.startswith("flag:"):
            state = "চালু" if control.flag(target[5:]) == "1" else "বন্ধ"
            buttons.append((f"{label}: {state}", target))
        elif target == "@aabusers":
            state = "চালু ✅" if limits.get("aab_users") else "বন্ধ ❌"
            buttons.append((f"{label}: {state}", "aabusers"))
        else:
            buttons.append((label, target[1:] if target.startswith("@") else f"run:{target}"))
    return kb(*[buttons[i:i + 2] for i in range(0, len(buttons), 2)], [("⬅️ Owner Settings", "owner")])

@pn.callback_query(F.data == "aabusers", owner, private)
async def toggle_aab(c: CallbackQuery):
    old = limits.get("aab_users")
    q("INSERT OR REPLACE INTO settings VALUES('aab_users',?)", 1 - old)
    core.audit(c.from_user.id, "aab_users", old, 1 - old)
    await c.message.edit_reply_markup(reply_markup=section_menu("build"))
    await c.answer("User-রা এখন AAB পাবে" if not old else "User-রা আর AAB পাবে না")

@pn.callback_query(F.data == "owner", owner, private)
async def panel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text("⚙️ Owner Settings\nবিভাগ বেছে নিন:", reply_markup=main_panel())
    await c.answer()

@pn.callback_query(F.data.startswith("g:"), owner, private)
async def group(c: CallbackQuery, state: FSMContext):
    await state.clear()
    key = c.data[2:]
    if key not in SECTIONS:          # button from an older message
        return await c.answer("মেনুটি পুরোনো, Owner Settings আবার খুলুন", show_alert=True)
    await c.message.edit_text(SECTIONS[key][0], reply_markup=section_menu(key))
    await c.answer()

async def replay(dispatcher, bot, message, user, text, reply=None):
    """Feed the command back in as if the owner had typed it, so all its own checks still apply."""
    fake = message.model_copy(update={"from_user": user, "text": text, "entities": None,
                                      "document": None, "reply_to_message": reply})
    await dispatcher.feed_update(bot, Update(update_id=0, message=fake))

@pn.callback_query(F.data.startswith("run:"), owner, private)
async def run(c: CallbackQuery, state: FSMContext, bot: Bot, dispatcher: Dispatcher):
    cmd = c.data[4:]
    await c.answer()
    await state.clear()
    if COMMANDS[cmd] is None:
        return await replay(dispatcher, bot, c.message, c.from_user, f"/{cmd}")
    if cmd in STEPS:
        await state.set_state("pstep")
        await state.update_data(cmd=cmd, values=[])
        text, keys = ask_step(cmd, 0)
        return await c.message.answer(text, reply_markup=keys)
    await state.set_state("pfile" if cmd in ("import", "publish", "setstandard") else "pargs")
    await state.update_data(cmd=cmd)
    await c.message.answer(COMMANDS[cmd], reply_markup=kb(cancel))

@pn.message(StateFilter("pfile"), F.document, owner)
async def got_file(m: Message, state: FSMContext, bot: Bot, dispatcher: Dispatcher):
    cmd = (await state.get_data()).get("cmd")
    if cmd is None:
        return      # saved step already used by an earlier message
    if cmd in ("import", "setstandard"):
        await state.clear()
        return await replay(dispatcher, bot, m, m.from_user, f"/{cmd}", m)
    await state.update_data(file=m)
    await state.set_state("pargs")
    await m.answer("কোন channel? (@channel অথবা chat ID)", reply_markup=kb(cancel))

@pn.message(StateFilter("pargs"), F.text, ~F.text.startswith("/"), owner)
async def got_args(m: Message, state: FSMContext, bot: Bot, dispatcher: Dispatcher):
    data = await state.get_data()
    if "cmd" not in data:
        return      # saved step already used by an earlier message
    await state.clear()
    await replay(dispatcher, bot, m, m.from_user, f"/{data['cmd']} {m.text.strip()}", data.get("file"))

@pn.callback_query(F.data.startswith("flag:"), owner, private)
async def toggle(c: CallbackQuery):
    key = c.data[5:]
    control.set_flag(key, "0" if control.flag(key) == "1" else "1")
    core.audit(c.from_user.id, key, "", control.flag(key))
    section = next(k for k, (_, items) in SECTIONS.items() if any(i[0] == c.data for i in items))
    await c.message.edit_reply_markup(reply_markup=section_menu(section))
    await c.answer()

def kill_menu():
    return kb(*[[(f"{'⛔' if core.rule('kill', 0, f) is False else '✅'} {f}", f"kill:{f}")] for f in core.FEATURES],
              [("⬅️ পেছনে", "g:security")])

@pn.callback_query(F.data.regexp(r"^(kills|kill:\w+)$"), owner, private)
async def kills(c: CallbackQuery):
    feature = c.data[5:]
    if feature in core.FEATURES:
        allow = 1 if core.rule("kill", 0, feature) is False else 0
        q("INSERT OR REPLACE INTO perms VALUES('kill',0,?,?)", feature, allow)
        core.audit(c.from_user.id, "kill", feature, allow)
    await c.message.edit_text("⛔ = owner ছাড়া সবার জন্য বন্ধ", reply_markup=kill_menu())
    await c.answer()

@pn.callback_query(F.data == "models", owner, private)
async def models(c: CallbackQuery, state: FSMContext):
    await state.clear()
    lines = [f"{n}: {control.flag(f'model:{n}') or d}" for n, d in MODELS.items()]
    await c.message.edit_text("\n".join(lines), reply_markup=kb(
        *[[(f"✏️ {n}", f"model:{n}")] for n in MODELS], [("⬅️ পেছনে", "g:ai")]))

@pn.callback_query(F.data.startswith("model:"), owner, private)
async def model_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state("pmodel")
    await state.update_data(name=c.data[6:])
    await c.message.answer("Model-এর নাম লিখুন (আগেরটায় ফিরতে: default)", reply_markup=kb(cancel))
    await c.answer()

@pn.message(StateFilter("pmodel"), F.text, ~F.text.startswith("/"), owner)
async def model_save(m: Message, state: FSMContext):
    name, value = (await state.get_data()).get("name"), m.text.strip()
    if name is None:
        return      # saved step already used by an earlier message
    await state.clear()
    control.set_flag(f"model:{name}", "" if value == "default" else value[:80])
    await m.answer("সেভ হয়েছে", reply_markup=main_panel())

@pn.callback_query(F.data == "bkget", owner, private)
async def backup_get(c: CallbackQuery):
    await c.answer()
    name = backup.create("manual")
    await c.message.answer_document(BufferedInputFile((config.BACKUP_DIR / name).read_bytes(), name),
                                    caption="ফাইলটি রেখে দিন। একই Bot Token দিয়েই ফেরানো যাবে।")

@pn.callback_query(F.data == "bkput", owner, private)
async def backup_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state("pbackup")
    await c.message.answer("আগে নামানো .enc ফাইলটি পাঠান। বর্তমান data-র সাথে মিশিয়ে ফেরানো হবে।",
                           reply_markup=kb(cancel))
    await c.answer()

@pn.message(StateFilter("pbackup"), F.document, owner)
async def backup_put(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    try:
        blob = (await bot.download(m.document)).read()
        name = f"{core.now():%Y%m%d-%H%M%S-%f}-upload.enc"
        config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        (config.BACKUP_DIR / name).write_bytes(blob)
        backup.save_index(backup.index() + [{"name": name, "time": core.now().isoformat(), "pinned": False,
                                             "sha256": hashlib.sha256(blob).hexdigest()}])
        report = backup.restore(name, True)
    except Exception as e:
        return await m.answer(f"ফেরানো যায়নি: {type(e).__name__}")
    core.audit(m.from_user.id, "restore", "", name)
    await m.answer(f"ফেরানো হয়েছে: {report}")

def delete_backups(name=None):
    """Delete one backup, or all of them when name is None. Returns how many."""
    items = backup.index()
    gone = [x for x in items if name in (None, x["name"])]
    for x in gone:
        (config.BACKUP_DIR / x["name"]).unlink(missing_ok=True)
    backup.save_index([x for x in items if x not in gone])
    return len(gone)

def delete_menu():
    names = [x["name"] for x in backup.index()][-30:][::-1]
    return kb(*[[(f"🗑 {n[:15]} {'📌' if x else ''}", f"bkd:{n}")] for n, x in
                ((n, next(i for i in backup.index() if i["name"] == n)["pinned"]) for n in names)],
              [("❌ সব Backup মুছুন", "bkd:*")], [("⬅️ পেছনে", "g:data")])

@pn.callback_query(F.data == "bkdel", owner, private)
async def delete_list(c: CallbackQuery):
    await c.message.edit_text(f"মোট backup: {len(backup.index())}। কোনটি মুছবেন?", reply_markup=delete_menu())
    await c.answer()

@pn.callback_query(F.data.startswith("bkd:"), owner, private)
async def delete_confirm(c: CallbackQuery):
    name = c.data[4:]
    await c.message.edit_text(f"{'সব backup' if name == '*' else name} স্থায়ীভাবে মুছবেন?",
                              reply_markup=kb([("হ্যাঁ, মুছুন", f"bky:{name}")], [("না", "bkdel")]))
    await c.answer()

@pn.callback_query(F.data.startswith("bky:"), owner, private)
async def delete_yes(c: CallbackQuery):
    name = c.data[4:]
    count = delete_backups(None if name == "*" else name)
    core.audit(c.from_user.id, "backup_delete", "", name)
    await c.message.edit_text(f"{count}টি backup মুছে ফেলা হয়েছে।", reply_markup=delete_menu())
    await c.answer()

def wipe_all(keep_keys):
    """Erase everything, local backups included. With keep_keys only the AI keys stay. .env is not touched."""
    tables = [r[0] for r in q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    saved = q("SELECT sql FROM sqlite_master WHERE type='trigger'")
    for name in [r[0] for r in q("SELECT name FROM sqlite_master WHERE type='trigger'")]:
        q(f"DROP TRIGGER {name}")   # the audit log refuses deletes while these exist
    for table in tables:
        if keep_keys and table == "secrets":
            names = [p[0] for p in config.PROVIDERS]
            q(f"DELETE FROM secrets WHERE name NOT IN ({','.join('?' * len(names))})", *names)
        else:
            q(f"DELETE FROM {table}")
    for (sql,) in saved:
        q(sql)
    q("VACUUM")
    for folder in (config.DATA_DIR / "projects", config.DATA_DIR / "cache", config.DATA_DIR / "wip", config.BACKUP_DIR):
        shutil.rmtree(folder, ignore_errors=True)
    apphandlers.drafts.clear()

wipe_asked = {}          # one-time code of the latest confirmation -> when it was asked

@pn.callback_query(F.data == "wipe", owner, private)
async def wipe_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    code = secrets.token_hex(4)
    wipe_asked.clear()
    wipe_asked[code] = time.monotonic()
    await c.message.edit_text("⚠️ সব data মুছবেন?\n\nশুধু AI key থাকবে। User, অ্যাপ প্রজেক্ট, ইতিহাস, সেটিংস, backup, "
                              "GitHub token ও APK signing key চিরতরে মুছে যাবে।",
                              reply_markup=kb([("✅ হ্যাঁ, সব মুছুন", f"wp:{code}"), ("❌ না", "owner")]))
    await c.answer()

@pn.callback_query(F.data.startswith("wp:"), owner, private)
async def wipe_do(c: CallbackQuery):
    asked = wipe_asked.pop(c.data[3:], None)          # an old or already used button does nothing
    if asked is None or time.monotonic() - asked > 120:
        return await c.answer("সময় শেষ। আবার 'সব Data মুছুন' চাপুন।", show_alert=True)
    await c.answer()
    for task in list(apphandlers.tasks.values()):
        task.cancel()
    wipe_all(True)
    await c.message.edit_text("সব data মুছে ফেলা হয়েছে। AI key রাখা আছে।", reply_markup=main_panel())

def group_menu(cid):
    buttons = [(f"{'⛔' if core.rule('chat', cid, f) is False else '✅'} {f}", f"gp:{cid}:{f}") for f in core.FEATURES]
    return kb(*[buttons[i:i + 2] for i in range(0, len(buttons), 2)],
              [("✏️ গ্রুপের AI নির্দেশনা", f"gai:{cid}")], [("⬅️ পেছনে", "groups")])

@pn.callback_query(F.data == "groups", owner, private)
async def groups(c: CallbackQuery, state: FSMContext):
    await state.clear()
    rows = q("SELECT id,title,status FROM chats LIMIT 50")
    await c.message.edit_text("গ্রুপ বেছে নিন:" if rows else "বট এখনো কোনো গ্রুপে যোগ হয়নি।", reply_markup=kb(
        *[[(f"{title} ({status})", f"grp:{cid}")] for cid, title, status in rows], [("⬅️ পেছনে", "g:bot")]))
    await c.answer()

@pn.callback_query(F.data.regexp(r"^(grp:-?\d+|gp:-?\d+:\w+)$"), owner, private)
async def group_settings(c: CallbackQuery):
    parts = c.data.split(":")
    cid = int(parts[1])
    if parts[0] == "gp" and parts[2] in core.FEATURES:
        allow = 1 if core.rule("chat", cid, parts[2]) is False else 0
        q("INSERT OR REPLACE INTO perms VALUES('chat',?,?,?)", cid, parts[2], allow)
        core.audit(c.from_user.id, "chatperm", str(cid), f"{parts[2]}={allow}")
    await c.message.edit_text("এই গ্রুপে কী চালু থাকবে:", reply_markup=group_menu(cid))
    await c.answer()

@pn.callback_query(F.data.regexp(r"^gai:-?\d+$"), owner, private)
async def group_ai_ask(c: CallbackQuery, state: FSMContext):
    cid = int(c.data[4:])
    await state.set_state("pgroupai")
    await state.update_data(cid=cid)
    now = control.flag(f"chat:{cid}") or "নেই"
    await c.message.answer(f"এখনকার নির্দেশনা: {now}\n\nনতুনটি লিখুন (মুছতে: default)", reply_markup=kb(cancel))
    await c.answer()

@pn.message(StateFilter("pgroupai"), F.text, ~F.text.startswith("/"), owner, F.chat.type == "private")
async def group_ai_save(m: Message, state: FSMContext):
    cid, value = (await state.get_data()).get("cid"), m.text.strip()
    if cid is None:
        return      # saved step already used by an earlier message
    await state.clear()
    control.set_flag(f"chat:{cid}", "" if value == "default" else value[:1000])
    await m.answer("সেভ হয়েছে", reply_markup=group_menu(cid))

@pn.callback_query(F.data.regexp(r"^(workers|wk:[1-8])$"), owner, private)
async def workers(c: CallbackQuery):
    if c.data.startswith("wk:"):
        control.set_flag("workers", c.data[3:])
        core.audit(c.from_user.id, "workers", "", c.data[3:])
    buttons = [(str(n), f"wk:{n}") for n in range(1, 9)]
    await c.answer()
    try:
        await c.message.edit_text(f"একসাথে build: {slots.PrioritySlot().size}", reply_markup=kb(
            buttons[:4], buttons[4:], [("⬅️ পেছনে", "g:build")]))
    except TelegramBadRequest:   # the same number tapped again
        pass

@pn.callback_query(F.data == "keytest", owner, private)
async def key_test(c: CallbackQuery):
    await c.answer("পরীক্ষা চলছে...")
    await c.message.answer(await ai.check(), reply_markup=kb([("⬅️ API Keys", "keys")]))
