"""Idea / code / ZIP -> preview -> approve -> APK."""
import secrets
import asyncio, hashlib, json
import html
import base64, io
from PIL import Image
import apktemplate, images
import re
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from slots import PrioritySlot
import apkbuild, appwriter, config, core, limits, localapk
from db import q

router = Router()
drafts, tasks = {}, {}
slot = PrioritySlot()

def doc(data, name):
    return BufferedInputFile(data, name)

def save(uid, name, source, pid=None):
    if pid is None:
        pid = q("INSERT INTO projects(owner,name,version) VALUES(?,?,0) RETURNING id", uid, name)[0][0]
    ver = q("UPDATE projects SET version=version+1 WHERE id=? RETURNING version", pid)[0][0]
    folder = config.DATA_DIR / "projects" / str(pid)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"v{ver}.zip").write_bytes(source)
    return pid, ver

def package_name(pid):
    """A random package per project, so a new app never collides with one already on the phone.
    It is saved, so later builds of the same project install as updates."""
    q("INSERT OR IGNORE INTO prefs VALUES(?,?)", f"pkg:{pid}", f"com.appbuilder.a{secrets.token_hex(5)}")
    q("UPDATE prefs SET value=? WHERE key=? AND value=''", f"com.appbuilder.a{secrets.token_hex(5)}", f"pkg:{pid}")
    return q("SELECT value FROM prefs WHERE key=?", f"pkg:{pid}")[0][0]

def package_line(package):
    """Caption line with the package name; Telegram copies <code> text on tap."""
    return f"\nPackage: <code>{html.escape(package)}</code>" if package else ""

async def show_icon(m, name, package, icon):
    """The icon as a picture, with its size; a failure here never stops the APK."""
    try:
        icon = icon or base64.b64decode(apktemplate.ICON)
        w, h = Image.open(io.BytesIO(icon)).size
        await m.answer_photo(doc(icon, "icon.png"), parse_mode="HTML",
                             caption=f"{html.escape(name)}\nIcon: {w}×{h} px{package_line(package)}")
    except Exception as e:
        print(f"icon preview: {type(e).__name__}")

def source_package(source):
    """The applicationId a native Gradle project really builds with ('' if it cannot be read)."""
    try:
        files = apkbuild.read_zip(source) if isinstance(source, bytes) else source
        for path in ("app/build.gradle", "app/build.gradle.kts"):
            if path in files:
                text = files[path].decode() if isinstance(files[path], bytes) else files[path]
                found = re.search(r"""applicationId\s*=?\s*["']([\w.]+)["']""", text)
                return found.group(1) if found else ""
    except Exception:
        pass
    return ""

def keep_pictures(pid, ver, assets):
    """An edit keeps the pictures of the previous version."""
    path = config.DATA_DIR / "projects" / str(pid) / f"v{ver}.zip"
    if not path.exists():
        return assets
    prefix = "app/src/main/assets/"
    old = {n[len(prefix):]: b for n, b in apkbuild.read_zip(path.read_bytes()).items() if n.startswith(prefix)}
    return {**assets, **{n: old[n] for n in images.slots(assets) if n in old}}

async def offer(m, uid, name, assets=None, source=None, pid=None):
    """Store a new version and ask for approval before building."""
    if assets is not None:
        if pid is None:
            pid = q("INSERT INTO projects(owner,name,version) VALUES(?,?,0) RETURNING id", uid, name)[0][0]
        ver = q("SELECT version FROM projects WHERE id=?", pid)[0][0] + 1
        assets = await images.fill(keep_pictures(pid, ver - 1, assets))
        source = apkbuild.android_project(assets, name, pid, ver)
    pid, ver = save(uid, name, source, pid)
    drafts[uid] = (pid, name, source)
    if assets is None:
        from keyboards import kb
        await m.answer(f"Project #{pid} v{ver}: APK বানাব?", reply_markup=kb([("✅ APK বানান", "apk"), ("বাতিল", "home")]))

@router.callback_query(F.data == "apk")
async def make_apk(c: CallbackQuery):
    await c.answer()
    await run_build(c.from_user.id, c.message)

async def run_build(uid, m, job_id=None):
    if not core.allowed(uid, m.chat.id, "apk"):
        return await m.answer("APK বানানোর অনুমতি নেই। Owner-কে /perm দিয়ে চালু করতে বলুন।")
    if uid not in drafts or uid in tasks:
        return await m.answer("কোনো draft নেই, অথবা আগের build চলছে।")
    import pro
    if not job_id and (reason := pro.build_block(uid)):   # a resumed job was already counted
        return await m.answer(reason)
    import jobs, member
    pid, name, source = drafts.pop(uid)
    priority = {"vip": 2, "premium": 1}.get(member.plan(uid)[0], 0) + 3 * (uid == config.OWNER_ID)
    if not job_id:
        q("INSERT INTO builds VALUES(?,?)", str(core.now().date()), uid)
        ver = q("SELECT version FROM projects WHERE id=?", pid)[0][0]
        job_id = jobs.queue.enqueue(uid, "apk", {"pid": pid, "ver": ver, "name": name, "chat": m.chat.id},
                                    str(pid), priority)
    tasks[uid] = jobs.running[job_id] = asyncio.current_task()
    status, error, interrupted = "failed", None, False
    try:
        if slot.locked():
            await m.answer(f"Queue-তে রাখা হলো। আপনার আগে প্রায় {len(tasks) - 1}টি কাজ।")
        await slot.acquire(priority)
        try:
            jobs.queue.mark(job_id, "running")
            files = apkbuild.read_zip(source)
            if "check_js.py" in files:  # web app: built right here, no GitHub
                prefix = "app/src/main/assets/"
                assets = {n[len(prefix):]: b for n, b in files.items() if n.startswith(prefix)}
                import project_tools as tools
                ver = q("SELECT version FROM projects WHERE id=?", pid)
                ver = ver[0][0] if ver else 0
                if uid != config.OWNER_ID and tools.pref("approval") == "on" and tools.pref(f"ok:{pid}:{ver}") != "1":
                    from keyboards import kb
                    await m.bot.send_message(config.OWNER_ID, f"User {uid}, অ্যাপ #{pid} ({name}) build চায়।",
                                             reply_markup=kb([("✅ অনুমোদন", f"ap:{uid}:{pid}:{ver}")]))
                    status = "waiting_approval"
                    return await m.answer("Owner-এর অনুমোদনের অপেক্ষায়।")
                await m.answer("APK বানাচ্ছি...")
                import project_tools as tools
                import studio
                assets = studio.styled(assets, pid, name)
                if tools.pref("demo") == "on" and uid != config.OWNER_ID and member.plan(uid)[0] == "free":
                    assets = {**assets, "index.html": assets["index.html"] +
                              b'<div style="position:fixed;top:0;right:0;background:#c00;color:#fff;padding:2px 8px;z-index:99998">DEMO</div>'}
                options = (name, pid, package_name(pid), tools.pref(f"sign:{pid}") == "own", tools.pref(f"ver:{pid}"))
                key = hashlib.sha256(repr(("shell3", sorted(assets.items()), options)).encode() + config.MASTER_KEY).hexdigest()
                cached = config.DATA_DIR / "cache" / f"{key}.apk"
                if cached.exists():
                    apk = cached.read_bytes()
                else:
                    if errors := await appwriter.browser_errors(assets):
                        raise ValueError("ব্রাউজার টেস্টে অ্যাপে ভুল পাওয়া গেছে: " + "; ".join(e for _, e in errors))
                    apk = await asyncio.to_thread(localapk.build, assets, *options)
                    cached.parent.mkdir(parents=True, exist_ok=True)
                    cached.write_bytes(apk)
                digest = hashlib.sha256(apk).hexdigest()
                await show_icon(m, name, options[2], assets.get("app-icon.png"))
                await m.answer_document(doc(apk, f"app{pid}.apk"), caption=f"APK তৈরি{package_line(options[2])}\nSHA-256: {digest}", reply_markup=__import__("reports").app_buttons(pid),
                                        parse_mode="HTML")
                if uid == config.OWNER_ID or limits.get("aab_users"):     # the AAB follows, without holding the build slot
                    import play
                    play.start_bundle(m, pid, uid)
                core.audit(uid, "build", pid, digest[:12])
                status = "success"
                return
            if uid != config.OWNER_ID or not apkbuild.configured():
                report = {"apk_ready": False, "reason": "native Android (Gradle) source needs the GitHub builder"}
                return await m.answer_document(doc(json.dumps(report).encode(), "build_report.json"),
                                               caption="এটি native Android source। এই সার্ভারে compile করা যায় না, তাই APK "
                                                       "তৈরি হয়নি। আইডিয়া লিখুন বা index.html-এর প্রজেক্ট দিন।")
            for attempt in range(1, 7):
                await m.answer(f"Build চলছে (চেষ্টা {attempt}/6), কয়েক মিনিট লাগতে পারে।")
                extra = {}
                apk, log = await apkbuild.build(source, extra=extra, progress=m.answer)
                if apk and len(apk) > 49_000_000:
                    return await m.answer("APK 50 MB-এর বড়, তাই Telegram-এ পাঠানো যাচ্ছে না। GitHub-এর Actions পেজ থেকে নামান।")
                if apk:
                    await m.answer_document(doc(apk, f"app{pid}.apk"), caption="Debug APK তৈরি" + package_line(source_package(source)),
                                            parse_mode="HTML")
                    for filename, blob in extra.items():
                        if len(blob) <= 49_000_000:
                            await m.answer_document(doc(blob, filename), caption="আপনার key দিয়ে signed release" + package_line(source_package(source)),
                                                    parse_mode="HTML")
                    status = "success"
                    return
                if "MALWARE_FOUND\n" in log:
                    return await m.answer("⛔ Malware scan-এ সমস্যা পাওয়া গেছে। APK বানানো হয়নি।")
                if attempt < 6:
                    if not core.within_quota(uid, 8000):
                        break
                    source, used = await apkbuild.fix_project(source, log, 8000)
                    core.add_usage(uid, used)
                    save(uid, name, source, pid)
            report = {"apk_ready": False, "log": log}
            await m.answer_document(doc(json.dumps(report, ensure_ascii=False).encode(), "build_report.json"),
                                    caption="Build ব্যর্থ। APK তৈরি হয়নি।")
        finally:
            slot.release()
    except asyncio.CancelledError:
        interrupted = True
        raise
    except Exception as e:
        error = e
        await m.answer(f"ব্যর্থ: {e}")
    finally:
        tasks.pop(uid, None)
        jobs.running.pop(job_id, None)
        if job_id in jobs.cancelled:
            jobs.cancelled.discard(job_id)
        elif not interrupted:     # on shutdown it stays 'running' and is resumed at next start
            jobs.queue.mark(job_id, status, error)

@router.message(Command("buildrepo"), F.from_user.id == config.OWNER_ID, F.chat.type == "private")
async def buildrepo(m: Message, command: CommandObject):
    import vault
    repo = (command.args or "").strip()
    if repo.count("/") != 1 or " " in repo:
        return await m.answer("ব্যবহার: /buildrepo username/repository")
    vault.put("repo", repo)
    try:
        await apkbuild.setup_repo()
    except Exception as e:
        return await m.answer(f"ব্যর্থ: {e}")
    core.audit(m.from_user.id, "buildrepo", "", repo)
    await m.answer("Build repository প্রস্তুত।")

def own_project(uid, pid):
    rows = q("SELECT owner,name,version FROM projects WHERE id=?", pid)
    return rows[0] if rows and uid in (rows[0][0], config.OWNER_ID) else None

@router.message(Command("projects"))
async def projects(m: Message):
    rows = q("SELECT id,name,version FROM projects WHERE owner=? ORDER BY id DESC LIMIT 20", m.from_user.id)
    await m.answer("\n".join(f"#{i} {n} (v{v})" for i, n, v in rows) or "কোনো project নেই")

@router.message(Command("rebuild", "edit"))
async def reuse(m: Message, command: CommandObject):
    uid, args = m.from_user.id, (command.args or "").split(maxsplit=1)
    project = own_project(uid, args[0]) if args else None
    if not project:
        return await m.answer("/rebuild ID [version]\n/edit ID কী বদলাবেন")
    pid, (_, name, ver) = int(args[0]), project
    folder = config.DATA_DIR / "projects" / str(pid)
    try:
        if command.command == "rebuild":
            old = int(args[1]) if len(args) > 1 else ver
            drafts[uid] = (pid, name, (folder / f"v{old}.zip").read_bytes())
            from keyboards import kb
            return await m.answer(f"v{old} build করব?", reply_markup=kb([("✅ APK বানান", "apk")]))
        files = apkbuild.read_zip((folder / f"v{ver}.zip").read_bytes())
        prefix = "app/src/main/assets/"
        old = {n[len(prefix):]: b for n, b in files.items() if n.startswith(prefix)}
        if "index.html" not in old or len(args) < 2 or not core.allowed(uid, m.chat.id, "general_builder"):
            return await m.answer("এই project বা অনুরোধে edit করা যাবে না।")
        assets = await appwriter.write_app(
            f"Change: {args[1]}. Keep everything else.{images.RULE}", max(core.user(uid)["tokens"], 8000), limits.get("max_files"),
            m.answer, lambda n: core.add_usage(uid, n), lambda n: core.within_quota(uid, n),
            existing={k: v for k, v in old.items() if k != "app-icon.png" and not images.NAME.fullmatch(k)})
        if "app-icon.png" in old:
            assets["app-icon.png"] = old["app-icon.png"]
        await offer(m, uid, name, assets=assets, pid=pid)
        await run_build(uid, m)
    except Exception as e:
        await m.answer(f"ব্যর্থ: {e}")
