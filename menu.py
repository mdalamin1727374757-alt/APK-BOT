"""Simple user menu and My Apps. Owner settings live in panel.py."""
import shutil
from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
import apphandlers, config, control, extras
from db import q
from keyboards import kb

mn = Router()
owner = F.from_user.id == config.OWNER_ID
HELP = ("১. 'অ্যাপ বানান' চাপুন বা সরাসরি লিখুন কী অ্যাপ চান।\n২. অ্যাপের নাম দিন।\n"
        "৩. লোগো পাঠান (না চাইলে বাদ দিন)।\nতারপর APK পাবেন। সব কমান্ড: /tutorial। .html বা web ZIP পাঠালেও হবে।\nhttps:// লিংক বা voice পাঠালেও অ্যাপ হবে।\n/myplan, /history, /search নাম, /share অ্যাপID user-ID, /deps অ্যাপID, /suggest অ্যাপID, /package অ্যাপID নাম, /signing অ্যাপID own, /support সমস্যা।")

@mn.callback_query(F.data == "new")
async def new_app(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("কী অ্যাপ বানাতে চান লিখুন, অথবা ফাইল পাঠান।",
                           reply_markup=kb([("AI অ্যাপের template", "build:ai")]))
    await c.answer()

@mn.callback_query(F.data == "help")
async def help_button(c: CallbackQuery):
    await c.message.answer(HELP)
    await c.answer()

@mn.message(Command("help"))
async def help_command(m: Message):
    await m.answer(HELP)

def app_list(uid, page=0):
    rows = q("SELECT id,name FROM projects WHERE owner=? ORDER BY id DESC LIMIT 9 OFFSET ?", uid, page * 8)
    text = "আপনার অ্যাপ:" if rows else "এখনো কোনো অ্যাপ নেই।"
    nav = ([("⬅️ আগের", f"page:{page - 1}")] if page else []) + ([("পরের ➡️", f"page:{page + 1}")] if len(rows) > 8 else [])
    buttons = [[(f"#{i} {n}", f"app:{i}")] for i, n in rows[:8]]
    return text, kb(*buttons, *([nav] if nav else []), [("⬅️ Menu", "home")])

@mn.message(Command("apps"))
async def apps_command(m: Message):
    text, markup = app_list(m.from_user.id)
    await m.answer(text, reply_markup=markup)

@mn.message(Command("tutorial"))
async def tutorial(m: Message):
    await m.answer("১) /start → অ্যাপ বানান\n২) নাম ও লোগো দিন\n৩) APK ইনস্টল করুন\n৪) বদলাতে /edit ID কী বদলাবেন\n"
                   "৫) চেহারা: /theme, /color, /font, /splash\n৬) পরীক্ষা: /check ID, দলিল: /docs ID\n"
                   "Template: /templates, /tsave\nDesign: /config, /preview, /icon, /buttons, /design, /component\nটিম ও শেয়ার: /collab, /team, /qr\nReport: /perms, /testrun, /tests\nআরও: /version, /translate, /optimize, /refactor, /changelog, /timeline")

@mn.callback_query(F.data.regexp(r"^(apps|page:\d+)$"))
async def apps(c: CallbackQuery):
    page = int(c.data[5:]) if c.data.startswith("page:") else 0
    text, markup = app_list(c.from_user.id, page)
    await c.message.answer(text, reply_markup=markup)
    await c.answer()

@mn.callback_query(F.data.regexp(r"^(app|get|ren|del|delyes|dup|ver):\d+$"))
async def one_app(c: CallbackQuery, state: FSMContext):
    action, pid = c.data.split(":")
    pid, uid = int(pid), c.from_user.id
    project = apphandlers.own_project(uid, pid)
    if not project:
        return await c.answer("পাওয়া যায়নি", show_alert=True)
    _, name, version = project
    folder = config.DATA_DIR / "projects" / str(pid)
    await c.answer()
    if action == "app":
        await c.message.answer(f"{name} (v{version})", reply_markup=kb(
            [("📥 APK নিন", f"get:{pid}")], [("✏️ নাম বদলান", f"ren:{pid}"), ("🗑 মুছুন", f"del:{pid}")],
            [("📄 কপি", f"dup:{pid}"), ("⏪ আগের version", f"ver:{pid}")], [("⬅️ তালিকা", "apps")]))
    elif action == "get":
        source = folder / f"v{version}.zip"
        if not source.exists():
            return await c.message.answer("ফাইলটি আর নেই (server restart হলে মুছে যায়)।")
        apphandlers.drafts[uid] = (pid, name, source.read_bytes())
        await apphandlers.run_build(uid, c.message)
    elif action == "dup":
        source = folder / f"v{version}.zip"
        if source.exists():
            apphandlers.save(uid, f"{name} copy", source.read_bytes())
            await c.message.answer("কপি তৈরি হয়েছে।")
    elif action == "ver":
        old = [v for v in range(version - 1, 0, -1) if (folder / f"v{v}.zip").exists()][:10]
        if not old:
            return await c.message.answer("আগের কোনো version নেই।")
        await c.message.answer("কোন version-এ ফিরবেন?", reply_markup=kb(*[[(f"v{v}", f"back:{pid}:{v}")] for v in old]))
    elif action == "ren":
        await state.set_state("rename")
        await state.set_data({"pid": pid})
        await c.message.answer("নতুন নাম লিখুন।", reply_markup=kb([("বাতিল", "home")]))
    elif action == "del":
        await c.message.answer(f"{name} মুছে ফেলবেন?", reply_markup=kb([("হ্যাঁ, মুছুন", f"delyes:{pid}"), ("না", "apps")]))
    else:
        q("DELETE FROM projects WHERE id=?", pid)
        q("DELETE FROM prefs WHERE key IN (?,?)", f"pkg:{pid}", f"sign:{pid}")
        q("DELETE FROM prefs WHERE key IN (?,?)", f"look:{pid}", f"ver:{pid}")
        q("DELETE FROM prefs WHERE key=? OR key=? OR key LIKE ?", f"public:{pid}", f"tests:{pid}", f"team:{pid}:%")
        q("DELETE FROM prefs WHERE key LIKE ?", f"ok:{pid}:%")  # ids can be reused
        shutil.rmtree(folder, ignore_errors=True)
        await c.message.answer("মুছে ফেলা হয়েছে।")

@mn.callback_query(F.data.regexp(r"^back:\d+:\d+$"))
async def rollback(c: CallbackQuery):
    pid, version = map(int, c.data.split(":")[1:])
    project = apphandlers.own_project(c.from_user.id, pid)
    source = config.DATA_DIR / "projects" / str(pid) / f"v{version}.zip"
    await c.answer()
    if project and source.exists():
        _, new = apphandlers.save(c.from_user.id, project[1], source.read_bytes(), pid)
        await c.message.answer(f"v{version} ফিরিয়ে আনা হয়েছে (এখন v{new})। 'APK নিন' চাপুন।")

@mn.message(StateFilter("rename"), F.text, ~F.text.startswith("/"))
async def rename(m: Message, state: FSMContext):
    pid = (await state.get_data()).get("pid")
    if pid is None:
        return      # saved step already used by an earlier message
    await state.clear()
    if apphandlers.own_project(m.from_user.id, pid):
        q("UPDATE projects SET name=? WHERE id=?", m.text.strip()[:30], pid)
        await m.answer("নাম বদলেছে। 'APK নিন' চাপলে নতুন নামে পাবেন।")

@mn.callback_query(F.data == "o:prov", owner)
async def provider_screen(c: CallbackQuery):
    await c.answer()
    text, markup = control.provider_menu()
    await c.message.answer(text, reply_markup=markup)
