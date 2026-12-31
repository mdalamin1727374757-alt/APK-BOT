"""Design tools, team access, approval, demo, analytics, QR, screenshot-to-app."""
import base64, io, json
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from PIL import Image, ImageDraw
import ai, apkbuild, apphandlers, appwriter, config, core, flow, limits, studio
import project_tools as tools
from db import q
from keyboards import kb

x3 = Router()
owner = F.from_user.id == config.OWNER_ID
COMPONENTS = {"card": "একটি card list", "tabs": "নিচে tab navigation", "search": "একটি search box", "modal": "একটি popup dialog"}

def setp(key, value):
    q("INSERT OR REPLACE INTO prefs VALUES(?,?)", key, value)

def mine(uid, pid):
    return pid.isdigit() and apphandlers.own_project(uid, pid)

def assets_of(owner_id, pid):
    data = tools.source_files(owner_id, str(pid))
    prefix = "app/src/main/assets/"
    return {n.removeprefix(prefix): t.encode() for n, t in (data[1] if data else {}).items() if n.startswith(prefix)}

# ---------- design ----------
@x3.message(Command("design"))
async def design(m: Message, command: CommandObject, bot: Bot):
    a = (command.args or "").split()
    if len(a) != 2 or a[1] not in ("export", "import") or not mine(m.from_user.id, a[0]):
        return await m.answer("/design ID export  অথবা design.json-এ reply করে /design ID import")
    pid = int(a[0])
    if a[1] == "export":
        return await m.answer_document(BufferedInputFile(json.dumps(studio.look(pid)).encode(), "design.json"))
    d = m.reply_to_message and m.reply_to_message.document
    if not d or (d.file_size or 0) > 10_000:
        return await m.answer("design.json-এ reply করুন।")
    try:
        data = json.loads((await bot.download(d)).read())
        ok = {"theme": ("light", "dark"), "font": tuple(studio.FONTS), "splash": ("on", "off"), "shape": ("round", "square")}
        clean = {k: v for k, v in data.items() if k in ok and v in ok[k]}
        color = str(data.get("color", ""))
        if len(color) == 7 and color[0] == "#" and all(ch in "0123456789abcdefABCDEF" for ch in color[1:]):
            clean["color"] = color
        setp(f"look:{pid}", json.dumps(clean))
        await m.answer("Design যোগ হয়েছে।")
    except (ValueError, AttributeError, TypeError):
        await m.answer("ফাইলটি সঠিক নয়।")

@x3.message(Command("buttons"))
async def shape(m: Message, command: CommandObject):
    a = (command.args or "").split()
    if len(a) != 2 or a[1] not in ("round", "square") or not mine(m.from_user.id, a[0]):
        return await m.answer("/buttons ID round|square")
    setp(f"look:{int(a[0])}", json.dumps({**studio.look(int(a[0])), "shape": a[1]}))
    await m.answer("সেভ হয়েছে।")

@x3.message(Command("component"))
async def component(m: Message, command: CommandObject):
    a = (command.args or "").split()
    if len(a) != 2 or a[1] not in COMPONENTS or not mine(m.from_user.id, a[0]):
        return await m.answer("Component: " + ", ".join(COMPONENTS) + "\n/component ID নাম")
    await m.answer(f"যোগ করতে পাঠান:\n/edit {a[0]} {COMPONENTS[a[1]]} যোগ করো")

@x3.message(Command("config"))
async def config_editor(m: Message, command: CommandObject):
    pid = (command.args or "").strip()
    if not mine(m.from_user.id, pid):
        return await m.answer("/config অ্যাপID")
    look = studio.look(int(pid))
    await m.answer(f"Theme: {look.get('theme', 'light')}\nSplash: {look.get('splash', 'off')}\nSigning: {tools.pref(f'sign:{pid}') or 'shared'}\n"
                   f"Version: {tools.pref(f'ver:{pid}') or '1.0'}\nPackage: {tools.pref(f'pkg:{pid}') or f'com.appbuilder.p{pid}'}\n"
                   "Version/package: /version, /package", reply_markup=kb(
        [("Theme বদলান", f"cf:theme:{pid}"), ("Splash বদলান", f"cf:splash:{pid}")], [("Signing বদলান", f"cf:sign:{pid}")]))

@x3.callback_query(F.data.regexp(r"^cf:(theme|splash|sign):\d+$"))
async def toggle(c: CallbackQuery):
    _, key, pid = c.data.split(":")
    if not mine(c.from_user.id, pid):
        return await c.answer("অনুমতি নেই")
    if key == "sign":
        new = "shared" if tools.pref(f"sign:{pid}") == "own" else "own"
        setp(f"sign:{pid}", new)
    else:
        first, second = ("light", "dark") if key == "theme" else ("off", "on")
        look = studio.look(int(pid))
        new = second if look.get(key, first) == first else first
        setp(f"look:{pid}", json.dumps({**look, key: new}))
    await c.answer(f"{key}: {new}", show_alert=True)

@x3.message(Command("preview"))
async def preview(m: Message, command: CommandObject):
    pid = (command.args or "").strip()
    project = mine(m.from_user.id, pid)
    assets = assets_of(m.from_user.id, pid) if project else {}
    if "index.html" not in assets:
        return await m.answer("/preview অ্যাপID")
    page = appwriter.preview(studio.styled(assets, int(pid), project[1]))
    await m.answer_document(BufferedInputFile(page, "preview.html"), caption="Browser-এ খুলুন")

def make_icon(name, color="#2a9d5c"):
    img = Image.new("RGB", (192, 192), color)
    ImageDraw.Draw(img).text((96, 96), (name.strip() or "A")[0].upper(), fill="white", anchor="mm", font_size=110)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()

@x3.message(Command("icon"))
async def icon(m: Message, command: CommandObject):
    pid = (command.args or "").strip()
    project = mine(m.from_user.id, pid)
    assets = assets_of(m.from_user.id, pid) if project else {}
    if "index.html" not in assets:
        return await m.answer("/icon অ্যাপID")
    assets["app-icon.png"] = make_icon(project[1], studio.look(int(pid)).get("color", "#2a9d5c"))
    await apphandlers.offer(m, m.from_user.id, project[1], assets=assets, pid=int(pid))
    await m.answer("নতুন icon বসেছে। 'আমার অ্যাপ' থেকে APK নিন।")

# ---------- reports ----------
@x3.message(Command("perms"))
async def permissions(m: Message, command: CommandObject):
    data = tools.source_files(m.from_user.id, (command.args or "").strip())
    if not data:
        return await m.answer("/perms অ্যাপID")
    code = "\n".join(data[1].values())
    used = [label for word, label in (("getUserMedia", "camera/microphone"), ("geolocation", "location"),
            ("fetch(", "internet"), ('type="file"', "file বাছাই"), ("localStorage", "ফোনে data রাখা")) if word in code]
    await m.answer("APK permission: INTERNET\nকোডে ব্যবহার: " + (", ".join(used) or "বিশেষ কিছু নেই")
                   + "\nCamera/microphone/location এই APK-তে কাজ করবে না।")

@x3.message(Command("testrun", "tests"))
async def test_history(m: Message, command: CommandObject):
    uid, pid = m.from_user.id, (command.args or "").strip()
    data = tools.source_files(uid, pid)
    if not data:
        return await m.answer("/testrun অ্যাপID, তারপর /tests অ্যাপID")
    history = json.loads(tools.pref(f"tests:{pid}") or "[]")
    if command.command == "testrun":
        issues = studio.check(data[1])
        history = (history + [f"{str(core.now())[:16]}: {len(issues)} সমস্যা {', '.join(issues)}"])[-10:]
        setp(f"tests:{pid}", json.dumps(history))
    await m.answer("\n".join(history)[:4000] or "কোনো test নেই")

# ---------- team ----------
@x3.message(Command("collab"))
async def collab(m: Message, command: CommandObject):
    a = (command.args or "").split()
    if len(a) != 3 or not mine(m.from_user.id, a[0]) or not a[1].isdigit() or a[2] not in ("view", "edit", "off"):
        return await m.answer("/collab অ্যাপID userID view|edit|off")
    setp(f"team:{int(a[0])}:{a[1]}", a[2])
    await m.answer("সেভ হয়েছে। সে /team অ্যাপID দিয়ে ব্যবহার করবে।")

@x3.message(Command("team"))
async def team(m: Message, command: CommandObject):
    uid, a = m.from_user.id, (command.args or "").split(maxsplit=1)
    role = tools.pref(f"team:{int(a[0])}:{uid}") if a and a[0].isdigit() else ""
    row = q("SELECT owner,name,version FROM projects WHERE id=?", int(a[0])) if role in ("view", "edit") else []
    if not row:
        return await m.answer("/team অ্যাপID (APK)\n/team অ্যাপID কী বদলাবেন (edit অনুমতি লাগবে)")
    (boss, name, version), pid = row[0], int(a[0])
    path = config.DATA_DIR / "projects" / str(pid) / f"v{version}.zip"
    if len(a) == 1:
        if not path.exists():
            return await m.answer("ফাইলটি আর নেই।")
        apphandlers.drafts[uid] = (pid, name, path.read_bytes())
        return await apphandlers.run_build(uid, m)
    old = assets_of(boss, pid)
    if role != "edit" or "index.html" not in old:
        return await m.answer("edit অনুমতি নেই।")
    try:
        assets = await appwriter.write_app(f"Change: {a[1]}. Keep everything else.", max(core.user(uid)["tokens"], 6000),
                                           limits.get("max_files"), m.answer, lambda n: core.add_usage(uid, n),
                                           lambda n: core.within_quota(uid, n), existing=old)
        apphandlers.save(boss, name, apkbuild.android_project(assets, name, pid, version + 1), pid)
        await m.answer("পরিবর্তন সেভ হয়েছে।")
    except Exception as e:
        await m.answer(f"ব্যর্থ: {e}")

# ---------- owner ----------
@x3.message(Command("approval", "demo"), owner)
async def switches(m: Message, command: CommandObject):
    if command.args not in ("on", "off"):
        return await m.answer(f"/{command.command} on|off")
    setp(command.command, command.args)
    await m.answer("সেভ হয়েছে।")

@x3.callback_query(F.data.regexp(r"^ap:\d+:\d+:\d+$"), owner)
async def approve(c: CallbackQuery, bot: Bot):
    _, uid, pid, ver = c.data.split(":")
    setp(f"ok:{pid}:{ver}", "1")
    await c.message.edit_text("অনুমোদিত")
    await bot.send_message(int(uid), f"অ্যাপ #{pid} অনুমোদিত হয়েছে। 'আমার অ্যাপ' থেকে APK নিন।")

@x3.message(Command("cleanup"), owner)
async def cleanup(m: Message, command: CommandObject):
    a = (command.args or "").split()
    if not a or not a[0].isdigit() or int(a[0]) < 2:
        return await m.answer("/cleanup N: প্রতি অ্যাপের শেষ N version রাখে (N ≥ 2)")
    old = [f for pid, ver in q("SELECT id,version FROM projects")
           for f in (config.DATA_DIR / "projects" / str(pid)).glob("v*.zip") if int(f.stem[1:]) <= ver - int(a[0])]
    if a[1:] != ["yes"]:
        return await m.answer(f"{len(old)}টি পুরোনো version মুছবে। নিশ্চিত: /cleanup {a[0]} yes")
    for f in old:
        f.unlink(missing_ok=True)
    await m.answer(f"মোছা হয়েছে: {len(old)}")

@x3.message(Command("analytics"), owner)
async def analytics(m: Message):
    days = q("SELECT day,COUNT(*) FROM builds GROUP BY day ORDER BY day DESC LIMIT 7")
    top = q("SELECT user,COUNT(*) c FROM builds GROUP BY user ORDER BY c DESC LIMIT 5")
    await m.answer("দৈনিক build:\n" + "\n".join(f"{d}: {n}" for d, n in days)
                   + "\nসেরা user:\n" + "\n".join(f"{u}: {n}" for u, n in top))

@x3.message(Command("access"), owner)
async def access(m: Message, command: CommandObject):
    uid = (command.args or "").strip()
    if not uid.isdigit():
        return await m.answer("/access userID")
    await m.answer(f"{uid}-এর অনুমতি (চাপলে বদলাবে):", reply_markup=access_menu(int(uid)))

def access_menu(uid):
    return kb(*[[(f"{'✅' if core.allowed(uid, uid, f) else '⛔'} {f}", f"ac:{uid}:{f}")] for f in core.FEATURES])

@x3.callback_query(F.data.regexp(r"^ac:\d+:\w+$"), owner)
async def access_toggle(c: CallbackQuery):
    _, uid, feature = c.data.split(":")
    if feature in core.FEATURES:
        value = 0 if core.allowed(int(uid), int(uid), feature) else 1
        q("INSERT OR REPLACE INTO perms VALUES('user',?,?,?)", int(uid), feature, value)
        core.audit(c.from_user.id, "perm", uid, f"{feature}={value}")
        await c.message.edit_reply_markup(reply_markup=access_menu(int(uid)))
    await c.answer()

# ---------- QR sharing ----------
@x3.message(Command("qr"))
async def qr(m: Message, command: CommandObject, bot: Bot):
    pid = (command.args or "").strip()
    if not mine(m.from_user.id, pid):
        return await m.answer("/qr অ্যাপID (যে কেউ link থেকে APK নিতে পারবে; বন্ধ: /unqr)")
    import qrcode
    setp(f"public:{int(pid)}", "1")
    link = f"https://t.me/{(await bot.me()).username}?start=app_{int(pid)}"
    out = io.BytesIO()
    qrcode.make(link).save(out, "PNG")
    await m.answer_photo(BufferedInputFile(out.getvalue(), "qr.png"), caption=link)

@x3.message(Command("unqr"))
async def unqr(m: Message, command: CommandObject):
    pid = (command.args or "").strip()
    if mine(m.from_user.id, pid):
        setp(f"public:{int(pid)}", "0")
    await m.answer("বন্ধ হয়েছে")

@x3.message(CommandStart(deep_link=True, magic=F.args.regexp(r"^app_\d+$")))
async def shared_app(m: Message, command: CommandObject):
    pid = int(command.args[4:])
    row = q("SELECT name,version FROM projects WHERE id=?", pid) if tools.pref(f"public:{pid}") == "1" else []
    path = config.DATA_DIR / "projects" / str(pid) / f"v{row[0][1]}.zip" if row else None
    if not path or not path.exists():
        return await m.answer("লিংকটি আর চালু নেই।")
    apphandlers.drafts[m.from_user.id] = (pid, row[0][0], path.read_bytes())
    await apphandlers.run_build(m.from_user.id, m)

# ---------- picture to app or game ----------
PICTURE_PROMPT = (
    "Look at the picture and write a precise build specification. If it shows a game, give: genre, goal, rules, "
    "touch controls, camera view, screen layout, enemies or obstacles, scoring, levels, colours and art mood. "
    "Specify an original game that plays the same way: new name, new characters and new art drawn in code. "
    "Do not copy characters, logos, brand names or artwork. A 3D scene becomes a simple 2D or 2.5D mobile game. "
    "If it is not a game, describe the app screen: layout, colours, texts, controls and behaviour. "
    "Reply in the language of the user's caption, or Bengali if there is none.")

@x3.message(StateFilter(None, "consult"), F.photo | F.document.mime_type.startswith("image/"), F.chat.type == "private")
async def screenshot(m: Message, state: FSMContext, bot: Bot):
    uid = m.from_user.id
    if not core.allowed(uid, m.chat.id, "general_builder") or not core.within_quota(uid, 3000):
        return await m.answer("অনুমতি বা token নেই। Premium নিতে /buy")
    item = m.photo[-1] if m.photo else m.document
    mime = "image/jpeg" if m.photo else m.document.mime_type
    await m.answer("ছবিটি দেখছি...")
    try:
        data = base64.b64encode((await bot.download(item)).read()).decode()
        text, used = await ai.ask(PICTURE_PROMPT, [
            {"type": "text", "text": m.caption or "Build something like this."},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}], 4000)
    except Exception as e:
        return await m.answer(f"ছবি বোঝা গেল না: {e}")
    core.add_usage(uid, min(used, 5000))
    await flow.ask_name(m, state, request=text + flow.FROM_PICTURE)
