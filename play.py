"""Play Store bundle (signed .aab) through the private GitHub builder. Owner only."""
import asyncio, base64, os
import aiohttp
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from nacl import encoding, public
import apkbuild, config, core, studio, vault
from pro import new_keystore
from apphandlers import package_name, q

pl = Router()
owner = (F.from_user.id == config.OWNER_ID, F.chat.type == "private")
lock = asyncio.Lock()

async def has_secret(s, base, name):
    async with s.get(f"{base}/actions/secrets/{name}") as r:
        if r.status not in (200, 404):
            raise RuntimeError(f"GitHub HTTP {r.status}: token-এ Secrets (Read and write) permission দিন")
        return r.status == 200

@pl.message(Command("playkey"), *owner)
async def playkey(m: Message):
    await autosetup(m)

async def setup_key(m):
    try:
        await apkbuild.setup_repo()          # also installs the current workflow
        s, base = apkbuild._github()
        async with s:
            if await has_secret(s, base, "KEYSTORE_B64") and await has_secret(s, base, "KEYSTORE_PASSWORD"):
                await m.answer("Signing key আগে থেকেই আছে, বদলানো হয়নি।")
                return True
            if not vault.get("keystore"):     # same key as /keystore
                b64, pw = new_keystore()
                vault.put("keystore", b64)
                vault.put("keystore_pass", pw)
            data, password = base64.b64decode(vault.get("keystore")), vault.get("keystore_pass")
            # the owner gets the backup first, so GitHub never holds the only copy
            await m.answer_document(BufferedInputFile(data, "upload-key.p12"),
                                    caption=f"Upload key। নিরাপদে রাখুন, কাউকে দেবেন না।\nAlias: app\nPassword: {password}")
            pk = await apkbuild._api(s, "GET", f"{base}/actions/secrets/public-key")
            box = public.SealedBox(public.PublicKey(pk["key"].encode(), encoding.Base64Encoder()))
            for name, value in (("KEYSTORE_B64", base64.b64encode(data).decode()), ("KEYSTORE_PASSWORD", password)):
                sealed = base64.b64encode(box.encrypt(value.encode())).decode()
                await apkbuild._api(s, "PUT", f"{base}/actions/secrets/{name}",
                                    json={"encrypted_value": sealed, "key_id": pk["key_id"]})
        await m.answer("✅ GitHub ও Play Store signing প্রস্তুত।")
        return True
    except Exception as e:
        await m.answer(f"ব্যর্থ: {e}")
        return False

async def autosetup(m):
    """Only the token is needed: find the user name, make the private repo, install workflow and key."""
    token = vault.get("GitHub") or os.getenv("GITHUB_TOKEN")
    if not token:
        await m.answer("Owner Panel > API Keys থেকে GitHub token বসান। বাকিটা আমি নিজে করব।")
        return False
    try:
        head = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
        async with aiohttp.ClientSession(headers=head) as s:
            login = (await apkbuild._api(s, "GET", f"{apkbuild.API}/user"))["login"]
            repo = vault.get("repo") or os.getenv("BUILD_REPO")
            if repo:     # keep a repo this token can still reach
                async with s.get(f"{apkbuild.API}/repos/{repo}") as r:
                    repo = repo if r.status == 200 else None
            if not repo:
                repo = f"{login}/{apkbuild.REPO_NAME}"
                async with s.get(f"{apkbuild.API}/repos/{repo}") as r:
                    found = r.status
                if found == 404:
                    async with s.post(f"{apkbuild.API}/user/repos",
                                      json={"name": apkbuild.REPO_NAME, "private": True, "auto_init": True}) as r:
                        if r.status != 201:
                            raise RuntimeError(f"repo বানানো গেল না (HTTP {r.status})। token-এ repo ও workflow permission দিন")
        vault.put("repo", repo)
        await m.answer(f"GitHub user: {login}\nRepo: {repo}")
        return await setup_key(m)
    except Exception as e:
        hint = "\nToken ভুল, মেয়াদ শেষ বা বাতিল। GitHub-এ নতুন token বানিয়ে আবার দিন। এটা না থাকলেও বট নিজে APK বানাতে পারে।" if "401" in str(e) else ""
        await m.answer(f"GitHub setup ব্যর্থ: {e}{hint}")
        return False

def bundle_source(pid):
    """The latest saved version of a project, prepared for Play."""
    rows = q("SELECT name,version FROM projects WHERE id=?", pid)
    if not rows:
        raise RuntimeError("Project পাওয়া যায়নি")
    name, ver = rows[0]
    files = apkbuild.read_zip((config.DATA_DIR / "projects" / str(pid) / f"v{ver}.zip").read_bytes())
    if "check_js.py" not in files:
        raise RuntimeError("শুধু ওয়েব/HTML অ্যাপ ও গেমের জন্য")
    prefix = "app/src/main/assets/"
    assets = {n[len(prefix):]: b for n, b in files.items() if n.startswith(prefix)}
    # Play refuses a repeated versionCode, so every bundle gets a higher one
    last = q("SELECT value FROM prefs WHERE key=?", f"vc:{pid}")
    code = max(int(last[0][0]) + 1 if last else 1, ver)
    q("INSERT OR REPLACE INTO prefs VALUES(?,?)", f"vc:{pid}", str(code))
    package = package_name(pid)
    source = apkbuild.android_project(studio.styled(assets, pid, name), name, pid, code, package)
    return source, package, code

async def make_bundle(m, pid, uid=None):
    owner_run = uid is None or uid == config.OWNER_ID
    if lock.locked():
        await m.answer("আগের AAB build শেষ হলে এটা শুরু হবে।")
    async with lock:
        try:
            ready = apkbuild.configured()
            if ready:
                s, base = apkbuild._github()
                async with s:
                    ready = await has_secret(s, base, "KEYSTORE_B64")
            if not ready and not owner_run:      # setup is the owner's job
                return await m.answer("AAB এখন দেওয়া যাচ্ছে না। Owner-কে জানান।")
            if not ready and not await autosetup(m):
                return
            await apkbuild.setup_repo()
            source, package, code = bundle_source(pid)
            await m.answer("Play Store ফাইল (AAB) বানাচ্ছি, কয়েক মিনিট লাগতে পারে।")
            extra = {}
            apk, log = await apkbuild.build(source, extra=extra, progress=m.answer)
            bundle = next((b for n, b in extra.items() if n.endswith(".aab")), None)
            if not bundle:
                return await m.answer("AAB তৈরি হয়নি।" + (" GitHub-এর Actions log দেখুন।\n" + (log or "")[-1500:] * (apk is None) if owner_run else ""))
            if len(bundle) > 49_000_000:
                return await m.answer("AAB 50 MB-এর বড়। GitHub-এর Actions পেজ থেকে নামান।")
            await m.answer_document(BufferedInputFile(bundle, f"app{pid}-v{code}.aab"),
                                    caption=f"Play Console-এ আপলোড করুন।\nPackage: {package}\nversionCode: {code}")
            core.audit(config.OWNER_ID, "aab", pid, str(code))
        except Exception as e:
            await m.answer(f"ব্যর্থ: {e}" if owner_run else "AAB বানানো গেল না। Owner-কে জানান।")

tasks = set()     # keep references so running builds are not garbage collected

def start_bundle(m, pid, uid=None):
    task = asyncio.create_task(make_bundle(m, pid, uid))
    tasks.add(task)
    task.add_done_callback(tasks.discard)

@pl.message(Command("aab"), *owner)
async def aab(m: Message, command: CommandObject):
    arg = (command.args or "").strip().lstrip("#")
    if not arg.isdigit():
        return await m.answer("ব্যবহার: /aab ID (ID দেখতে /projects)")
    await make_bundle(m, int(arg))

@pl.callback_query(F.data.startswith("aab:"), F.from_user.id == config.OWNER_ID)
async def aab_button(c: CallbackQuery):
    await c.answer()
    await make_bundle(c.message, int(c.data[4:]))
