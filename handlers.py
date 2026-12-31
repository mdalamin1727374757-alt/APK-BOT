import io, json, os, secrets, zipfile
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, ChatMemberUpdated, Message
import re, apkimport
import agents, ai, apkbuild, apphandlers, appwriter, backup, config, core, flow, limits, vault, zipscan
from db import q
from keyboards import kb, main_menu, settings_menu

r = Router()
pending, busy = {}, set()
BANNER = ("এটি একটি AI ও কাস্টম অ্যাপ বানানোর Telegram Bot — যেখানে নির্দেশ দিয়ে AI Apps ও যেকোনো "
          "সাধারণ অ্যাপ (APK, ZIP, Source Code) তৈরি করা যায়।\n\n"
          "এই সংস্করণে: আইডিয়া লিখুন, অথবা কোড বা ZIP পাঠান।")

@r.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    core.user(m.from_user.id)
    await m.answer(BANNER, reply_markup=main_menu(m.from_user.id == config.OWNER_ID))

@r.callback_query(F.data == "home")
async def home(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text(BANNER, reply_markup=main_menu(c.from_user.id == config.OWNER_ID))

def token_screen(uid):
    u = core.user(uid)
    limit = "নেই (মালিক)" if uid == config.OWNER_ID else u["daily"] or "আনলিমিটেড"
    return (f"প্রতি টাস্কে Token: {u['tokens']}\nআজ ব্যবহার: {core.used_today(uid)} (সীমা: {limit})\n"
            "নিজের সংখ্যা: নিচের বাটন চাপুন বা লিখুন /tokens 100000")

@r.callback_query(F.data == "settings")
async def settings(c: CallbackQuery):
    await c.message.edit_text(token_screen(c.from_user.id), reply_markup=settings_menu())

def set_tokens(uid, n):
    """The owner may set any number; others stay under the owner's per-task cap, which protects the API bill."""
    core.user(uid)
    top = 10 ** 12 if uid == config.OWNER_ID else limits.get("task_max")
    q("UPDATE users SET tokens=? WHERE id=?", max(500, min(n, top)), uid)
    return core.user(uid)["tokens"]

def number_of(text):
    """'6000', '32k', '1m' or Bangla digits."""
    found = re.fullmatch(r"\s*(\d[\d,]{0,14})\s*([kKmM]?)\s*", text or "")
    return found and int(found[1].replace(",", "")) * {"": 1, "k": 1000, "m": 1000000}[found[2].lower()]

@r.callback_query(F.data.startswith("tok:"))
async def tok(c: CallbackQuery, state: FSMContext):
    if c.data == "tok:ask":
        await state.set_state("tokask")
        await c.answer()
        return await c.message.answer("কত token চান? শুধু সংখ্যা লিখুন, যেমন 100000 বা 500k")
    got = set_tokens(c.from_user.id, int(c.data[4:]))
    await c.answer(f"সেভ হয়েছে: {got}")
    try:
        await c.message.edit_text(token_screen(c.from_user.id), reply_markup=settings_menu())
    except TelegramBadRequest:      # same value pressed again: nothing to change
        pass

async def save_tokens(m, wanted):
    got = set_tokens(m.from_user.id, wanted)
    note = f"\nমালিকের ঠিক করা সর্বোচ্চ সীমা {got}।" if got < wanted else ""
    await m.answer(f"Token limit: {got}{note}")

@r.message(StateFilter("tokask"), F.text, ~F.text.startswith("/"))
async def tok_typed(m: Message, state: FSMContext):
    wanted = number_of(m.text)
    if not wanted:
        return await m.answer("শুধু সংখ্যা লিখুন, যেমন 100000")
    await state.clear()
    await save_tokens(m, wanted)

@r.message(Command("tokens"))
async def tokens(m: Message, command: CommandObject):
    wanted = number_of(command.args)
    if not wanted:
        return await m.answer("ব্যবহার: /tokens 100000 বা /tokens 500k")
    await save_tokens(m, wanted)

@r.callback_query(F.data.startswith("build:"))
async def build(c: CallbackQuery, state: FSMContext):
    feature = "ai_builder" if c.data.endswith("ai") else "general_builder"
    if not core.allowed(c.from_user.id, c.message.chat.id, feature):
        return await c.answer("অনুমতি নেই", show_alert=True)
    await state.update_data(feature=feature)
    await state.set_state("describe")
    await c.message.answer("কেমন অ্যাপ চান লিখুন।")
    await c.answer()

@r.callback_query(F.data == "zip")
async def zip_help(c: CallbackQuery):
    await c.message.answer("ZIP, .html বা কোড ফাইল পাঠান (সর্বোচ্চ 20 MB)।")
    await c.answer()

CODE = (".html", ".txt", ".js", ".py", ".java", ".kt", ".css", ".json", ".dart")

async def convert(m, state, code):
    """Other code is rewritten as a mobile web app."""
    await flow.ask_name(m, state, request="Rebuild this code as a mobile app:\n" + code[:60000])

async def new_version(m, bot):
    """Caption: an optional "নাম: ..." line, then what to change."""
    uid = m.from_user.id
    if (m.document.file_size or 0) > 20_000_000:
        return await m.answer("20 MB-এর মধ্যে APK দিন।")
    try:
        pid, assets = apkimport.read((await bot.download(m.document)).read())
        project = apphandlers.own_project(uid, pid) if pid else None
        if pid and q("SELECT 1 FROM projects WHERE id=?", pid) and not project:
            return await m.answer("এটি অন্য user-এর project।")
        name, changes = project[1] if project else m.document.file_name.rsplit(".", 1)[0], []
        for line in (m.caption or "").splitlines():
            found = re.match(r"\s*(?:নাম|name)\s*[:ঃ-]\s*(.+)", line, re.I)
            if found:
                name = found[1].strip()[:30]
            else:
                changes.append(line)
        if changes := "\n".join(changes).strip():
            if not core.allowed(uid, m.chat.id, "general_builder"):
                return await m.answer("অনুমতি নেই")
            icon = assets.pop("app-icon.png", None)
            assets = await appwriter.write_app(
                f"Change: {changes}. Keep everything else.", max(core.user(uid)["tokens"], 8000), limits.get("max_files"),
                m.answer, lambda n: core.add_usage(uid, n), lambda n: core.within_quota(uid, n), existing=assets)
            if icon:
                assets["app-icon.png"] = icon
        if project:
            q("UPDATE projects SET name=? WHERE id=?", name, pid)
        await apphandlers.offer(m, uid, name, assets=assets, pid=pid if project else None)
        await apphandlers.run_build(uid, m)
    except Exception as e:
        await m.answer(f"ব্যর্থ: {e}")

@r.message(F.document, F.chat.type == "private")
async def document(m: Message, bot: Bot, state: FSMContext):
    d, uid = m.document, m.from_user.id
    name = (d.file_name or "").lower()
    if not core.allowed(uid, m.chat.id, "zip"):
        return await m.answer("অনুমতি নেই")
    if name.endswith(".apk"):
        return await new_version(m, bot)
    if not name.endswith((".zip",) + CODE) or (d.file_size or 0) > 20_000_000:
        return await m.answer("20 MB-এর মধ্যে ZIP বা কোড ফাইল দিন।")
    data = (await bot.download(d)).read()
    import reports
    if await reports.malware(data):
        core.audit(uid, "malware_blocked", "", d.file_name)
        return await m.answer("⛔ ফাইলটিতে malware পাওয়া গেছে, নেওয়া হলো না।")
    title = d.file_name.rsplit(".", 1)[0]
    try:
        if name.endswith(".html"):
            return await flow.ask_name(m, state, assets={"index.html": data})
        if not name.endswith(".zip"):
            return await convert(m, state, data.decode("utf-8", "ignore"))
        rep = zipscan.scan(data)
        await m.answer_document(BufferedInputFile(json.dumps(rep, ensure_ascii=False, indent=2).encode(), "scan_report.json"),
                                caption=f"{rep['read']}/{rep['files']} ফাইল পড়া হয়েছে।")
        if rep["skipped"]:
            return await m.answer("কিছু ফাইল পড়া যায়নি (report দেখুন)। ঠিক করে ZIP আবার পাঠান।")
        if rep["warnings"]:
            await m.answer("সতর্কতা: ZIP-এ গোপন key থাকতে পারে। APK-তে থাকলে অন্যরা বের করতে পারবে।")
        files = apkbuild.read_zip(data)
        kind, assets = apkbuild.find_project(files)
        if kind == "gradle":
            if apkbuild.configured() and uid == config.OWNER_ID:
                return await apphandlers.offer(m, uid, title, source=data)
            code = "".join(f"\n=== {n}\n" + b.decode("utf-8", "ignore") for n, b in files.items()
                           if n.endswith((".java", ".kt", ".js", ".html", ".css")) or n.endswith("strings.xml"))
            await m.answer("এটি native Android project। আমি একই কাজের web-ভিত্তিক অ্যাপ নতুন করে লিখে APK বানাব, "
                           "তাই হুবহু একই হবে না; server বা native ফিচার বাদ পড়তে পারে।")
            return await convert(m, state, code)
        if kind == "web":
            if appwriter.missing(assets):
                await m.answer("কিছু ফাইল নেই, লিখে দিচ্ছি...")
                assets = await appwriter.write_app(
                    "Create only the missing files: " + ", ".join(appwriter.missing(assets)),
                    max(core.user(uid)["tokens"], 8000), limits.get("max_files"), m.answer,
                    lambda n: core.add_usage(uid, n), lambda n: core.within_quota(uid, n), existing=assets)
            return await flow.ask_name(m, state, assets=assets)
        code = "".join(f"\n=== {n}\n" + b.decode("utf-8", "ignore") for n, b in files.items() if n.lower().endswith(CODE))
        if len(code) > 60000:
            return await m.answer("প্রজেক্টটি রূপান্তরের জন্য অনেক বড়। Android (Gradle) বা index.html প্রজেক্ট দিন।")
        await convert(m, state, code)
    except Exception as e:
        await m.answer(f"ব্যর্থ: {e}")

# ---------- API keys (owner, private chat only) ----------
def key_menu():
    rows, lines = [], []
    for name, env_key in [(p[0], p[2]) for p in config.PROVIDERS] + [("GitHub", "")]:
        saved = bool(q("SELECT 1 FROM secrets WHERE name=?", name))
        lines.append(f"{name}: " + ("✅ বটে সেভ করা" if saved else "✅ Render থেকে" if env_key else "❌ নেই"))
        rows.append([(f"➕ {name} বসান", f"kset:{name}"), ("🗑 মুছুন", f"kdel:{name}")])
    rows.insert(0, [("🔑 যেকোনো AI key বসান", "kset:auto")])
    rows.append([("🧪 AI key পরীক্ষা করুন", "keytest")])
    rows.append([("📦 GitHub repo বসান", "run:buildrepo")])
    rows.append([("⬅️ পেছনে", "owner")])
    return "\n".join(lines), kb(*rows)

@r.callback_query(F.data == "keys", F.from_user.id == config.OWNER_ID, F.message.chat.type == "private")
async def keys(c: CallbackQuery, state: FSMContext):
    await state.clear()
    text, markup = key_menu()
    await c.message.edit_text(text, reply_markup=markup)

@r.callback_query(F.data.startswith("kset:"), F.from_user.id == config.OWNER_ID, F.message.chat.type == "private")
async def key_ask(c: CallbackQuery, state: FSMContext):
    name = c.data[5:]
    await state.set_state("setkey")
    await state.update_data(provider=name)
    await c.message.answer(f"{'যেকোনো AI' if name == 'auto' else name} API key পাঠান। সেভ করার পর মেসেজটি মুছে দেব।",
                           reply_markup=kb([("বাতিল", "owner")]))
    await c.answer()

@r.callback_query(F.data.startswith("kdel:"), F.from_user.id == config.OWNER_ID, F.message.chat.type == "private")
async def key_delete(c: CallbackQuery):
    name = c.data[5:]
    vault.delete(name)
    core.audit(c.from_user.id, "apikey_delete", name, "")
    text, markup = key_menu()
    await c.answer("বটে সেভ করা key মোছা হয়েছে")
    await c.message.answer(text, reply_markup=markup)

@r.message(StateFilter("setkey"), F.text, ~F.text.startswith("/"),
           F.from_user.id == config.OWNER_ID, F.chat.type == "private")
async def key_save(m: Message, state: FSMContext):
    value = m.text.strip()
    try:
        await m.delete()
    except Exception:
        await m.answer("মেসেজটি নিজে মুছে ফেলুন।")
    if len(value) < 20 or len(value.split()) != 1:
        return await m.answer("এটি API key বলে মনে হচ্ছে না। আবার পাঠান।", reply_markup=kb([("বাতিল", "owner")]))
    name = (await state.get_data()).get("provider")
    if name is None:
        return      # saved step already used by an earlier message
    vault.put(name, value)
    core.audit(m.from_user.id, "apikey_set", name, "(hidden)")
    await state.clear()
    text, markup = key_menu()
    await m.answer(text, reply_markup=markup)
    if name == "GitHub":
        import play
        await play.autosetup(m)

# ---------- Limits (owner) ----------
is_owner = F.from_user.id == config.OWNER_ID

@r.callback_query(F.data == "limits", is_owner)
async def limit_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    text = "\n".join(f"{label}: {limits.get(k)}" for k, label in limits.NAMES.items())
    rows = [[(f"✏️ {label.split(' (')[0]}", f"lim:{k}")] for k, label in limits.NAMES.items()]
    await c.message.edit_text(text, reply_markup=kb(*rows, [("⬅️ পেছনে", "g:users")]))

@r.callback_query(F.data.startswith("lim:"), is_owner)
async def limit_ask(c: CallbackQuery, state: FSMContext):
    await state.set_state("setlimit")
    await state.update_data(key=c.data[4:])
    await c.message.answer(f"{limits.NAMES[c.data[4:]]}: নতুন সংখ্যা লিখুন।", reply_markup=kb([("বাতিল", "owner")]))
    await c.answer()

@r.message(StateFilter("setlimit"), F.text.regexp(r"^\d{1,15}$"), is_owner)
async def limit_save(m: Message, state: FSMContext):
    key, n = (await state.get_data()).get("key"), int(m.text)
    if key is None:
        return      # saved step already used by an earlier message
    low = {"max_users": 0, "daily_default": 0, "task_max": 500, "max_files": 1}.get(key, 0)
    await state.clear()
    n = max(low, n)
    await confirm(m, f"{limits.NAMES[key]} = {n}", "INSERT OR REPLACE INTO settings VALUES(?,?)", (key, n), limits.get(key))

@r.message(Command("users"), is_owner)
async def users(m: Message):
    rows = q("SELECT id,role,daily FROM users WHERE id!=? LIMIT 50", config.OWNER_ID)
    await m.answer("\n".join(f"{i} ({role}): {core.used_today(i)}/{d}" for i, role, d in rows) or "কোনো user নেই")

@r.message(Command("dailyall", "deluser"), is_owner)
async def bulk(m: Message, command: CommandObject):
    if not (command.args or "").isdigit():
        return await m.answer("ব্যবহার: /dailyall 20000 অথবা /deluser ID")
    n = int(command.args)
    sql = "UPDATE users SET daily=?" if command.command == "dailyall" else "DELETE FROM users WHERE id=?"
    await confirm(m, f"{command.command} {n}", sql, (n,), "")

@r.message(F.text, ~F.text.startswith("/"), F.chat.type == "private")
async def text(m: Message, state: FSMContext):
    """Any message is an app request."""
    if not core.allowed(m.from_user.id, m.chat.id, "general_builder"):
        return await m.answer("অনুমতি নেই")
    if re.search(r"বদল|পাল্ট|change|edit|এডিট|error|এরর|চালু হচ্ছে না|কাজ করছে না|ঠিক কর|(লাল|নীল|সবুজ|হলুদ|কালো|সাদা)\s*(করো|কর|করে)", m.text, re.I):
        last = q("SELECT id,name FROM projects WHERE owner=? ORDER BY id DESC LIMIT 1", m.from_user.id)
        if last:
            await state.update_data(change=m.text, request=m.text)
            return await m.answer(f"'{last[0][1]}' অ্যাপটাই বদলাব, নাকি নতুন বানাব?", reply_markup=kb(
                [("✏️ এটাই বদলাও", f"chg:{last[0][0]}")], [("🆕 নতুন অ্যাপ", "chgnew")]))
    await flow.ask_name(m, state, request=m.text)

@r.callback_query(F.data.startswith("chg:"))
async def change_last(c: CallbackQuery, state: FSMContext):
    wish = (await state.get_data()).get("change")
    await c.answer()
    if not wish:
        return await c.message.answer("আবার লিখে পাঠান।")
    await state.clear()
    mine = c.message.model_copy(update={"from_user": c.from_user})
    await apphandlers.reuse(mine, CommandObject(command="edit", args=f"{c.data[4:]} {wish}"))

@r.callback_query(F.data == "chgnew")
async def change_new(c: CallbackQuery, state: FSMContext):
    wish = (await state.get_data()).get("request")
    await c.answer()
    if not wish:
        return await c.message.answer("আবার লিখে পাঠান।")
    await flow.ask_name(c.message.model_copy(update={"from_user": c.from_user}), state, request=wish)

# ---------- Owner ----------
owner = F.from_user.id == config.OWNER_ID
HELP = ("Owner Panel\n/admin add|del ID\n/perm ID feature on|off\n/kill feature on|off\n"
        "/chatperm feature on|off (গ্রুপে)\n/quota ID tokens\n/audit\n/chats\n"
        "/providers\n/ban ID, /unban ID\n/maintenance on|off\n/broadcast বার্তা\n/buildrepo user/repo\n/stats\n/addbutton, /delbutton, /movebutton\n/export\n/import\n/reset\n/cancel\n/projects\n/edit ID ...\n/rebuild ID [v]\n/backup\n/backups\n/pin name\n/restore name [yes]\n\nFeatures: " + ", ".join(core.FEATURES))

async def confirm(m, action, sql, args, old):
    key = secrets.token_hex(6)
    pending[key] = (action, sql, args, old)
    await m.answer(f"নিশ্চিত করুন: {action}", reply_markup=kb([("✅ Confirm", f"ok:{key}"), ("বাতিল", "home")]))

@r.callback_query(F.data.startswith("ok:"), owner)
async def ok(c: CallbackQuery):
    item = pending.pop(c.data[3:], None)
    if not item:
        return await c.answer("মেয়াদ শেষ", show_alert=True)
    action, sql, args, old = item
    q(sql, *args)
    core.audit(c.from_user.id, action, old, args)
    await c.message.edit_text("সম্পন্ন: " + action)

@r.message(Command("admin", "perm", "kill", "chatperm", "quota"), owner)
async def change(m: Message, command: CommandObject):
    cmd, a = command.command, (command.args or "").split()
    try:
        if cmd == "admin":
            uid, role = int(a[1]), {"add": "admin", "del": "user"}[a[0]]
            old = core.user(uid)["role"]
            sql, args = "UPDATE users SET role=? WHERE id=?", (role, uid)
        elif cmd == "quota":
            uid, n = int(a[0]), int(a[1])
            if not 0 <= n < 10**18:
                raise ValueError
            old = core.user(uid)["daily"]
            sql, args = "UPDATE users SET daily=? WHERE id=?", (n, uid)
        else:
            if cmd == "perm":
                scope, sid, a = "user", int(a[0]), a[1:]
            else:
                scope, sid = ("kill", 0) if cmd == "kill" else ("chat", m.chat.id)
            feature, value = a[0], {"on": 1, "off": 0}[a[1]]
            if feature not in core.FEATURES:
                raise ValueError
            # "/kill chat on" means: the kill switch is on, so the feature is blocked
            if cmd == "kill":
                value = 1 - value
            old = core.rule(scope, sid, feature)
            sql, args = "INSERT OR REPLACE INTO perms VALUES(?,?,?,?)", (scope, sid, feature, value)
    except (ValueError, IndexError, KeyError):
        return await m.answer(HELP)
    await confirm(m, f"{cmd} {command.args}", sql, args, old)

@r.message(Command("audit", "chats", "backup", "backups", "pin", "restore"), owner)
async def ops(m: Message, command: CommandObject):
    cmd, a = command.command, (command.args or "").split()
    try:
        if cmd == "audit":
            out = "\n".join(map(str, q("SELECT time,actor,action,old,new FROM audit ORDER BY n DESC LIMIT 15")))
        elif cmd == "chats":
            out = "\n".join(map(str, q("SELECT id,title,status FROM chats")))
        elif cmd == "backup":
            out = backup.create("manual")
        elif cmd == "backups":
            out = "\n".join(b["name"] + (" 📌" if b["pinned"] else "") for b in backup.index()[-30:])
        elif cmd == "pin":
            out = "pinned" if backup.pin(a[0]) else "পাওয়া যায়নি"
        else:
            apply = a[1:] == ["yes"]
            rep = backup.restore(a[0], apply)
            if apply:
                core.audit(m.from_user.id, "restore", "", a[0])
            out = f"{'Restored' if apply else 'Dry-run'}: {rep}"
    except Exception as e:
        out = f"ব্যর্থ: {type(e).__name__}: {e}"
    await m.answer(out[:4000] or "খালি")

@r.my_chat_member()
async def membership(e: ChatMemberUpdated):
    if e.chat.type != "private":
        status = "inactive" if e.new_chat_member.status in ("left", "kicked") else "active"
        q("INSERT OR REPLACE INTO chats VALUES(?,?,?)", e.chat.id, e.chat.title, status)
