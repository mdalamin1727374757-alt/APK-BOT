import traceback
import images
import keys
import unity
import asyncio, logging, os
from aiohttp import web
from aiogram import Bot, Dispatcher
import backup, config, limits
from extras import x
from pro import p
from control import c as control_router
import ai
import jobs
import vault
import autofix, migrate, payments, reports, standard, vuln
from menu import mn
from panel import pn
from member import mb
from more import mo
from project_tools import pt
from studio import st
from templates import tp
from extra30 import x3
from aiogram.types import BotCommand
from flow import f as flow_router
from play import pl
from handlers import r
from apphandlers import router

async def daily_backup(bot):
    while True:
        try:
            backup.create()
        except Exception:
            logging.exception("backup failed")
            try:
                await bot.send_message(config.OWNER_ID, "⚠️ Backup ব্যর্থ। Render log দেখুন।")
            except Exception:
                logging.exception("alert failed")
        await asyncio.sleep(86400)

async def health_server():
    """A Render Web Service must listen on $PORT. A Background Worker has no PORT."""
    port = os.getenv("PORT")
    if not port:
        return None
    app = web.Application()
    app.router.add_get("/", lambda request: web.Response(text="OK"))
    app.router.add_get("/app/{token}", reports.web_page)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(port)).start()
    return runner

def where(error):
    """File, line and function of the last step inside this project."""
    here = os.path.dirname(os.path.abspath(__file__))
    frames = traceback.extract_tb(error.__traceback__)
    ours = [f for f in frames if os.path.dirname(os.path.abspath(f.filename)) == here] or frames
    return f"{os.path.basename(ours[-1].filename)}:{ours[-1].lineno} ({ours[-1].name})" if ours else "?"

async def main():
    logging.basicConfig(level=logging.INFO)
    if config.problems():
        raise SystemExit("সেটিং সমস্যা: " + "; ".join(config.problems()))
    dp = Dispatcher()
    migrate.migrate()
    dp.include_router(keys.k)
    dp.include_router(unity.u)
    dp.include_router(pl)
    dp.include_router(jobs.jr)
    dp.include_router(payments.py)
    dp.include_router(autofix.fx)
    dp.include_router(vuln.vn)
    dp.include_router(reports.rp)
    dp.include_router(standard.sd)
    dp.include_router(pn)
    dp.include_router(control_router)
    dp.include_router(x3)
    dp.include_router(tp)
    dp.include_router(mn)
    dp.include_router(mb)
    dp.include_router(mo)
    dp.include_router(pt)
    dp.include_router(st)
    dp.include_router(images.im)
    dp.include_router(flow_router)
    dp.include_router(p)
    dp.include_router(x)
    dp.include_router(router)
    dp.include_router(r)
    dp.message.outer_middleware(limits.Gate())
    dp.callback_query.outer_middleware(limits.Gate())
    await health_server()
    bot = Bot(config.BOT_TOKEN)
    bot.session.middleware(reports.translate_buttons)
    async def invalid_key(name):
        try:
            await bot.send_message(config.OWNER_ID, f"⚠️ {name} API key কাজ করছে না। Key বদলান।")
        except Exception:
            logging.exception("owner alert failed")

    ai.on_invalid_key = invalid_key

    @dp.errors()
    async def crash(event):
        logging.error("update failed", exc_info=event.exception)
        reports.record_crash(event.exception)
        try:
            await bot.send_message(config.OWNER_ID, f"⚠️ Error: {type(event.exception).__name__}: {event.exception}\n📍 {where(event.exception)}"[:1000])
        except Exception:
            logging.exception("crash report failed")

    async def hello():
        ready = [n for n, _, key, _, _ in config.PROVIDERS if vault.get(n) or key]
        text = ("✅ বট চালু হয়েছে। AI: " + ", ".join(ready) if ready else
                "✅ বট চালু হয়েছে, কিন্তু AI key নেই। Owner Panel > API Keys থেকে বসান।")
        try:
            await bot.send_message(config.OWNER_ID, text)
        except Exception:
            logging.warning("owner notice failed: send /start to the bot first")
    try:
        await bot.set_my_commands([BotCommand(command="start", description="শুরু"),
                                   BotCommand(command="apps", description="আমার অ্যাপ"),
                                   BotCommand(command="help", description="সাহায্য")])
    except Exception:
        logging.exception("could not set commands")
    task = asyncio.create_task(daily_backup(bot))
    await hello()
    cloud = asyncio.create_task(reports.cloud_loop())
    daily = asyncio.create_task(reports.report_loop(bot))   # keep a reference
    expiry = asyncio.create_task(payments.expiry_loop(bot))
    resume = asyncio.create_task(jobs.resume_pending(bot))   # keep a reference
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
