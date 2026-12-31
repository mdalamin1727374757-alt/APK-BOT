"""Template library: save, browse by category, search, preview, use, import/export, premium."""
import base64, json
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
import apkbuild, appwriter, config, flow, member
import project_tools as tools
from db import con, q
from keyboards import kb

tp = Router()
con.execute("CREATE TABLE IF NOT EXISTS tmpl(id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER, "
            "category TEXT, name TEXT, files TEXT, access TEXT DEFAULT 'private')")

def add(owner, category, name, assets):
    data = json.dumps({n: base64.b64encode(b).decode() for n, b in assets.items()})
    return q("INSERT INTO tmpl(owner,category,name,files) VALUES(?,?,?,?) RETURNING id",
             owner, category[:30], name[:40], data)[0][0]

def load(uid, tid):
    """(name, category, assets) if the user may use it, else a reason string."""
    row = q("SELECT owner,name,category,files,access FROM tmpl WHERE id=?", tid)
    if not row:
        return "পাওয়া যায়নি"
    owner, name, category, files, access = row[0]
    if uid not in (owner, config.OWNER_ID):
        if access == "private":
            return "পাওয়া যায়নি"
        if access == "premium" and member.plan(uid)[0] == "free":
            return "এটি Premium template"
    return name, category, {n: base64.b64decode(b) for n, b in json.loads(files).items()}

@tp.message(Command("tsave"))
async def save(m: Message, command: CommandObject):
    a = (command.args or "").split(maxsplit=2)
    data = tools.source_files(m.from_user.id, a[0]) if len(a) == 3 else None
    if not data:
        return await m.answer("/tsave অ্যাপID category নাম")
    prefix = "app/src/main/assets/"
    assets = {n.removeprefix(prefix): t.encode() for n, t in data[1].items() if n.startswith(prefix)}
    if "index.html" not in assets:
        return await m.answer("এই project template করা যাবে না।")
    await m.answer(f"Template #{add(m.from_user.id, a[1], a[2], assets)} সেভ হয়েছে।")

@tp.message(Command("templates", "mytemplates"))
async def browse(m: Message, command: CommandObject):
    uid, word = m.from_user.id, (command.args or "").strip()
    where = "owner=?" if command.command == "mytemplates" else "(access!='private' OR owner=?)"
    rows = q(f"SELECT id,category,name,access FROM tmpl WHERE {where} AND instr(lower(category||' '||name),lower(?))>0 "
             "ORDER BY category,name LIMIT 20", uid, word)
    if not rows:
        return await m.answer("কোনো template নেই। /tsave দিয়ে বানান।")
    await m.answer("Template (category বা নাম লিখে খুঁজুন):", reply_markup=kb(
        *[[(f"{'⭐ ' if x == 'premium' else ''}{c}: {n}", f"tm:view:{i}")] for i, c, n, x in rows]))

@tp.callback_query(F.data.regexp(r"^tm:(view|preview|use):\d+$"))
async def one(c: CallbackQuery, state: FSMContext):
    _, action, tid = c.data.split(":")
    item = load(c.from_user.id, int(tid))
    if isinstance(item, str):
        return await c.answer(item, show_alert=True)
    name, category, assets = item
    await c.answer()
    if action == "view":
        await c.message.answer(f"#{tid} {name} ({category})", reply_markup=kb(
            [("👁 Preview", f"tm:preview:{tid}"), ("✅ ব্যবহার", f"tm:use:{tid}")]))
    elif action == "preview":
        await c.message.answer_document(BufferedInputFile(appwriter.preview(assets), "preview.html"))
    else:
        await flow.ask_name(c.message, state, assets=assets)

@tp.message(Command("texport"))
async def export(m: Message, command: CommandObject):
    arg = (command.args or "").strip()
    item = load(m.from_user.id, int(arg)) if arg.isdigit() else "/texport ID"
    if isinstance(item, str):
        return await m.answer(item)
    name, category, assets = item
    data = {"name": name, "category": category, "files": {n: base64.b64encode(b).decode() for n, b in assets.items()}}
    await m.answer_document(BufferedInputFile(json.dumps(data).encode(), "template.json"),
                            caption="Import: এই ফাইলে reply করে /timport")

@tp.message(Command("timport"))
async def import_template(m: Message, bot: Bot):
    d = m.reply_to_message and m.reply_to_message.document
    if not d or (d.file_size or 0) > 2_000_000:
        return await m.answer("template.json-এ reply করে /timport লিখুন।")
    try:
        data = json.loads((await bot.download(d)).read())
        assets = {n: base64.b64decode(b) for n, b in data["files"].items() if appwriter.safe(n)}
        assert "index.html" in assets
        tid = add(m.from_user.id, str(data["category"]), str(data["name"]), assets)
    except Exception:
        return await m.answer("ফাইলটি সঠিক নয়।")
    await m.answer(f"Template #{tid} যোগ হয়েছে।")

@tp.message(Command("tadmin"), F.from_user.id == config.OWNER_ID)
async def admin(m: Message, command: CommandObject):
    a = (command.args or "").split()
    if len(a) != 2 or not a[0].isdigit() or a[1] not in ("public", "premium", "private", "delete"):
        return await m.answer("/tadmin ID public|premium|private|delete")
    if a[1] == "delete":
        q("DELETE FROM tmpl WHERE id=?", int(a[0]))
    else:
        q("UPDATE tmpl SET access=? WHERE id=?", a[1], int(a[0]))
    await m.answer("সম্পন্ন")
