"""Connects the persistent queue to the bot: resume after restart, cancel, history, monitoring."""
import asyncio, json, logging, os, shutil, time
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
import config, core
from build_queue import BuildQueue
from keyboards import kb

jr = Router()
queue = BuildQueue(config.DATA_DIR / "build_queue.sqlite3")
running = {}          # job id -> asyncio task
cancelled = set()     # cancel requested by a person (not by shutdown)
owner = F.from_user.id == config.OWNER_ID
STARTED = time.time()

class Chat:
    """Just enough of a Message for run_build to reply after a restart."""
    def __init__(self, bot, chat_id):
        self.bot, self.chat = bot, type("C", (), {"id": chat_id})()

    async def answer(self, text, **kw):
        return await self.bot.send_message(self.chat.id, text, **kw)

    async def answer_photo(self, photo, **kw):
        return await self.bot.send_photo(self.chat.id, photo, **kw)

    async def answer_document(self, document, **kw):
        return await self.bot.send_document(self.chat.id, document, **kw)

async def resume_pending(bot):
    import apphandlers
    queue.recover(force=True)
    for job in queue.pending():
        try:
            p = json.loads(job["payload"])
            source = (config.DATA_DIR / "projects" / str(p["pid"]) / f"v{p['ver']}.zip").read_bytes()
            if job["user_id"] in apphandlers.tasks:      # the user already started a new build
                continue
            apphandlers.drafts[job["user_id"]] = (p["pid"], p["name"], source)
            chat = Chat(bot, p["chat"])
            await chat.answer(f"সার্ভার restart হয়েছিল। Build {job['id']} আবার চালু হচ্ছে।")
            await apphandlers.run_build(job["user_id"], chat, job_id=job["id"])
        except Exception as e:
            logging.exception("resume failed")
            queue.mark(job["id"], "failed", e)

def cancel(job_id, uid):
    job = queue.get(job_id)
    if not job or (uid != config.OWNER_ID and job["user_id"] != uid) or job["status"] not in ("pending", "running"):
        return False
    task = running.get(job_id)
    if task:
        cancelled.add(job_id)
        task.cancel()
    queue.mark(job_id, "cancelled")
    core.audit(uid, "cancel_build", job_id, "")
    return True

def view(uid, everyone=False):
    rows = queue.list(None if everyone else uid, limit=10)
    lines = [f"{r['id']} | #{r['project_id']} | {r['status']}" + (f" | user {r['user_id']}" if everyone else "")
             + (f"\n  {r['error'][:100]}" if r["error"] else "") for r in rows]
    buttons = [[(f"✖️ বাতিল {r['id']}", f"jc:{r['id']}")] for r in rows if r["status"] in ("pending", "running")]
    return "Build history:\n" + ("\n".join(lines) or "খালি"), kb(*buttons, [("⬅️ পেছনে", "g:build") if everyone else ("⬅️ Menu", "home")])

def monitor_text():
    mem = {}
    try:
        for line in open("/proc/meminfo"):
            key, value = line.split(":")
            mem[key] = int(value.split()[0]) // 1024
    except OSError:
        pass
    disk = shutil.disk_usage(config.DATA_DIR)
    load = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0
    return (f"📈 Server monitor (পুরো host-এর হিসাব)\nUptime: {int(time.time() - STARTED) // 60} মিনিট\n"
            f"CPU load (1m): {load:.2f} / {os.cpu_count()} core\n"
            f"RAM: {mem.get('MemTotal', 0) - mem.get('MemAvailable', 0)} / {mem.get('MemTotal', 0)} MB\n"
            f"Disk: {disk.used // 2**20} / {disk.total // 2**20} MB\n"
            f"চলমান build: {len(running)}\nQueue: {queue.counts() or 'খালি'}")

@jr.message(Command("jobs"))
async def my_jobs(m: Message):
    text, markup = view(m.from_user.id)
    await m.answer(text, reply_markup=markup)

@jr.message(Command("canceljob"))
async def cancel_command(m: Message, command: CommandObject):
    ok = cancel((command.args or "").strip(), m.from_user.id)
    await m.answer("বাতিল হয়েছে" if ok else "/canceljob JOB_ID (চলমান বা অপেক্ষমাণ কাজ)")

@jr.callback_query(F.data.startswith("jc:"))
async def cancel_button(c: CallbackQuery):
    ok = cancel(c.data[3:], c.from_user.id)
    await c.answer("বাতিল হয়েছে" if ok else "বাতিল করা যায়নি", show_alert=True)

@jr.callback_query(F.data == "jobs:all", owner)
async def all_jobs(c: CallbackQuery):
    text, markup = view(c.from_user.id, everyone=True)
    await c.message.answer(text, reply_markup=markup)
    await c.answer()

@jr.callback_query(F.data == "monitor", owner)
async def monitor(c: CallbackQuery):
    await c.message.answer(monitor_text(), reply_markup=kb([("🔄 আবার", "monitor"), ("⬅️ পেছনে", "g:report")]))
    await c.answer()

@jr.message(Command("godot"))
async def godot_project(m: Message, command: CommandObject):
    """/godot bus|truck|car|bike|world [name] -> a drivable Godot starter project as ZIP."""
    from aiogram.types import BufferedInputFile
    import engine_studio
    if not core.allowed(m.from_user.id, m.chat.id, "zip"):
        return await m.answer("ZIP নেওয়ার অনুমতি নেই।")
    kind, _, name = (command.args or "").strip().partition(" ")
    if kind not in ("bus", "truck", "car", "bike", "world"):
        return await m.answer("/godot bus|truck|car|bike|world নাম")
    blob = engine_studio.create_godot_project(name or f"MAX {kind}", kind)
    await m.answer_document(BufferedInputFile(blob, f"godot_{kind}.zip"),
                            caption="Godot 4.5 starter project (box model, সম্পূর্ণ simulator নয়)। এটি APK নয়।")

@jr.message(Command("unity"))
async def unity_starter(m: Message):
    from aiogram.types import BufferedInputFile
    import engine_studio
    if not core.allowed(m.from_user.id, m.chat.id, "zip"):
        return await m.answer("ZIP নেওয়ার অনুমতি নেই।")
    await m.answer_document(BufferedInputFile(engine_studio.create_unity_starter(), "unity_starter.zip"),
                            caption="Unity starter script। Unity-তে পরীক্ষা করা হয়নি।")
