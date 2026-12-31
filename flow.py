"""Request -> app name -> logo -> APK. No other questions."""
import asyncio, base64, io, json, logging, re
import preview, previews
import games
import logo
from pathlib import Path
from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from PIL import Image
import images
import apphandlers, appwriter, core, limits
from keyboards import kb

f = Router()

CONSULT = ("You are a friendly general assistant. Talk about any subject the user brings up (daily life, study, "
           "work, health, religion, technology, games and more) and answer the question itself directly and naturally. "
           "Never steer an unrelated chat towards building something. "
           "Game engines you may name: this bot builds phone games with HTML5 and three.js, and can give a Godot 4 "
           "starter project or Unity starter scripts. Unreal Engine is for large realistic games on a PC and this bot "
           "cannot build with it. Never promise commercial-quality realistic or online games, or a new game engine. You are also an app and game consultant: when the "
           "user wants an app or a game, help decide what to build. You never build anything yourself: building starts "
           "only when the user asks for it. When the message is not about building an app or game set screen to null; "
           "when one is being discussed always give screen. Never write any code, HTML or file contents in plan. Also "
           "give new_app: true only if the user's latest messages ask for a different app than the Idea, then describe "
           "only that new app. Reply with JSON only: "
           '{"plan": "...", "screen": {"title": "...", "colors": {"bg": "#hex", "primary": "#hex", "text": "#hex"}, "blocks": [...]}}. '
           "plan: your chat reply in the user's language (Bengali by default), plain text under 2500 characters. When an app "
           "is being discussed cover what you will build, "
           "screens, features and controls, then what is good to include, what is better to leave out and why, what "
           "cannot be done offline, and at most 2 short questions. screen: the main screen, top to bottom, at most 9 "
           "blocks of type text, input, button, buttons, grid, list, card, image, nav or scene (each with 'text' and/or "
           "'items'; scene is the 3D world of a game and takes sky, ground, road, vehicle colours and a houses colour "
           "list). Follow every change the user asked for. Never ask for a URL or API key.")
READY = "এটার একটা আগে থেকে পরীক্ষা করা সংস্করণ আছে। নতুন কিছু চাইলে বলুন, না হলে লিখুন: অ্যাপ বানাও"

async def start_name(m, state, request=None, assets=None):
    await state.set_state("appname")
    await state.set_data({"request": request, "assets": assets})
    await m.answer("অ্যাপের নাম কী হবে?", reply_markup=kb([("বাতিল", "home")]))

switched = set()      # users whose latest message asked for a different app

def read_reply(text):
    """Never show raw JSON or code to the user, even when the reply is cut off."""
    found = re.search(r'"plan"\s*:\s*"((?:[^"\\]|\\.)*)', text, re.S)
    if found:
        return found[1].replace("\\n", "\n").replace('\\"', '"')[:3000]
    plain = re.sub(r"```.*?(```|$)", "", text, flags=re.S).strip()
    return plain[:3000] if plain and plain[0] not in "{<" else "আপনার অ্যাপটা কেমন হবে আরেকবার ছোট করে লিখুন।"

async def propose(uid, idea, notes, screen=None, last=""):
    """Returns (advice text, screen description or None)."""
    if not notes and FROM_PICTURE not in idea and games.match(idea):
        return READY, None
    try:
        size = 6000
        prompt = f"Idea: {idea[:30000]}\nLater messages from the user: {notes}\nYour last reply: {last[:2500]}\nPrevious screen: {json.dumps(screen, ensure_ascii=False)}"
        if not core.within_quota(uid, size + len(prompt) // 3):
            return "আপনার token শেষ। Premium নিতে /buy", None
        text, used = await appwriter.ask(CONSULT, prompt, size)
        core.add_usage(uid, used)
    except Exception:
        return "AI এখন উত্তর দিতে পারছে না। একটু পরে আবার লিখুন।", None
    try:
        data = json.loads(text[text.index("{"):text.rindex("}") + 1])
        if data.get("new_app") is True:
            switched.add(uid)
        return str(data["plan"])[:3000], data.get("screen") if isinstance(data.get("screen"), dict) else None
    except (ValueError, KeyError, TypeError):
        return read_reply(text), None

async def show_preview(m, idea, notes, screen):
    try:
        if not notes and FROM_PICTURE not in idea and (kind := games.match(idea)):
            data, caption = base64.b64decode(previews.PNG[kind]), "আসল স্ক্রিনশট"
        elif screen:
            data, caption = preview.render(screen), "নমুনা নকশা (বানানো অ্যাপ হুবহু এমন না-ও হতে পারে)"
        else:
            return await m.answer("এবার ছবি বানানো গেল না। আবার পেতে কোনো বদল বা \"ছবি দাও\" লিখুন।")
        await m.answer_photo(BufferedInputFile(data, "preview.png"), caption=caption)
    except Exception:
        logging.exception("preview failed")
        await m.answer("ছবি দেখানো গেল না।")

async def consult(m, state, idea, notes, screen=None, last=""):
    plan, new_screen = await propose(m.chat.id, idea, notes, screen, last)
    if m.chat.id in switched:
        switched.discard(m.chat.id)
        latest = notes[(await state.get_data()).get("seen", 0):].strip()
        if latest:
            idea, notes, screen = latest, "", None
    screen = new_screen or screen
    await state.set_state("consult")
    await state.set_data({"idea": idea, "notes": notes, "plan": plan, "screen": screen, "seen": len(notes)})
    # a plain conversation: a picture only when asked for, building only on the user's word
    if PICTURE.search(notes.rsplit("\n", 1)[-1] if notes else idea):
        await show_preview(m, idea, notes, screen)
    hint = "" if notes or not screen else "\n\n(অ্যাপ বানাতে চাইলে যখন খুশি লিখুন: অ্যাপ বানাও)"
    await m.answer(plan + hint)

async def ask_name(m, state, request=None, assets=None):
    """A typed idea is discussed first. Uploaded or picked ready-made files go straight on."""
    if request and assets is None:
        if MAKE_GAME.search(request) and FROM_PICTURE not in request:     # "make a game": straight to building
            if kind := games.match(request):
                return await start_name(m, state, assets=games.assets(kind))
            return await start_name(m, state, request)
        return await consult(m, state, request, "")
    await start_name(m, state, request, assets)

FROM_PICTURE = "\n(Specification made from the user's picture)"
PICTURE = re.compile(r"ছবি দাও|ছবি দেখাও|নকশা দেখাও|নমুনা দেখাও|preview", re.I)
# a command to make a game, not a question about games
_MAKE = r"(বানাও|বানান|বানিয়ে\s*(দাও|দেন|দিন|দিবেন|দিবা)|তৈরি\s*(করো|করুন|করে\s*(দাও|দেন|দিন))|\bbanao\b)"
_GAME = r"(গেম|সিমুলেটর|\bgame\b|\bsimulator\b)"
MAKE_GAME = re.compile(rf"^(?!.*(কীভাবে|কিভাবে|\bhow\b))(?=.*{_GAME}).*{_MAKE}|"
                       r"^\s*(please\s+)?(make|build|create)\b[^?\n]{0,60}\b(game|simulator)\b", re.I | re.S)
BUILD = re.compile(r"\s*(হ্যাঁ|হ্যা|আচ্ছা|তাহলে|ঠিক আছে|ok|yes)?[\s,।]*(এখন\s*)?((অ্যাপ(টা|টি|স)?|app|গেম(টা|টি)?|game)\s*)?"
                   r"(বানাও|বানান|বানিয়ে (দাও|দেন|দিন)|তৈরি করো|banao|build( it| app)?)[\s।!.]*", re.I)

async def proceed(m, state):
    data = await state.get_data()
    if "idea" not in data:
        return
    idea, notes = data["idea"], data["notes"]
    # a game described from a picture is written fresh, never swapped for a ready-made one
    if not notes and FROM_PICTURE not in idea and (kind := games.match(idea)):
        return await start_name(m, state, assets=games.assets(kind))
    request = idea + (f"\nUser's later messages: {notes}" if notes else "")
    plan = "" if data["plan"] == READY else f"\n\nAgreed plan:\n{data['plan']}"
    if data.get("screen"):
        plan = plan or "\n\nAgreed plan:"
        plan += f"\nApproved screen design, follow its layout and colours: {json.dumps(data['screen'], ensure_ascii=False)}"
    await start_name(m, state, request=request + plan)

def game_icon(assets):
    """The bus game has its own launcher icon; other apps get a generated one."""
    if b'"bus_model.js"' not in assets.get("index.html", b""):
        return None
    return Path(__file__).with_name("bus_logo.png").read_bytes()

@f.message(StateFilter("consult"), F.text, ~F.text.startswith("/"))
async def change_plan(m: Message, state: FSMContext):
    if BUILD.fullmatch(m.text):
        return await proceed(m, state)
    data = await state.get_data()
    if "idea" not in data:          # saved chat is gone: treat this as a new one
        return await ask_name(m, state, request=m.text)
    if MAKE_GAME.search(m.text):
        if not data.get("screen"):          # the chat so far was about something else
            return await ask_name(m, state, request=m.text)
        await state.set_data({**data, "notes": f"{data['notes']}\n{m.text}".strip()})
        return await proceed(m, state)
    notes = f"{data['notes']}\n{m.text}".strip()[-20000:]
    await state.set_data({**data, "notes": notes})
    # Telegram splits long text into several messages: wait, and let only the last one answer
    await asyncio.sleep(2)
    data = await state.get_data()
    if data.get("notes") != notes or "idea" not in data:
        return
    await consult(m, state, data["idea"], notes, data.get("screen"), data.get("plan", ""))

@f.callback_query(F.data == "go", StateFilter("consult"))
async def approved(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await proceed(c.message, state)

@f.message(StateFilter("appname"), F.text, ~F.text.startswith("/"))
async def got_name(m: Message, state: FSMContext):
    await state.update_data(name=m.text.strip()[:30])
    await state.set_state("applogo")
    await m.answer("অ্যাপের লোগোর ছবি পাঠান।", reply_markup=kb([("লোগো ছাড়াই বানান", "nologo")], [("বাতিল", "home")]))

def to_icon(data):
    img = Image.open(io.BytesIO(data))
    if img.width * img.height > 40_000_000:
        raise ValueError("too large")
    img = img.convert("RGBA")
    side = min(img.size)
    left, top = (img.width - side) // 2, (img.height - side) // 2
    out = io.BytesIO()
    img.crop((left, top, left + side, top + side)).resize((192, 192)).save(out, "PNG")
    return out.getvalue()

@f.message(StateFilter("applogo"), F.photo | F.document.mime_type.startswith("image/"))
async def got_logo(m: Message, state: FSMContext, bot: Bot):
    item = m.photo[-1] if m.photo else m.document
    try:
        icon = to_icon((await bot.download(item)).read())
    except Exception:
        return await m.answer("ছবিটি পড়া গেল না। অন্য ছবি পাঠান।")
    await make(m, m.from_user.id, state, icon)

@f.callback_query(StateFilter("applogo"), F.data == "nologo")
async def no_logo(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await make(c.message, c.from_user.id, state, None)

async def make(m, uid, state, icon):
    data = await state.get_data()
    await state.clear()
    if "name" not in data:      # second tap or second photo: the first one is already building
        return
    name, assets, request = data["name"], data["assets"], data["request"]
    feature = "general_builder" if request else "zip"
    if not (core.allowed(uid, m.chat.id, feature) and core.allowed(uid, m.chat.id, "apk")):
        return await m.answer("APK বানানোর অনুমতি নেই। Owner-এর সাথে যোগাযোগ করুন।")
    if uid in apphandlers.tasks:
        return await m.answer("আগের অ্যাপটি এখনো তৈরি হচ্ছে।")
    owned = len(apphandlers.q("SELECT 1 FROM projects WHERE owner=?", uid))
    if uid != apphandlers.config.OWNER_ID and limits.get("project_limit") and owned >= limits.get("project_limit"):
        return await m.answer("অ্যাপ সংখ্যার সীমা শেষ। 'আমার অ্যাপ' থেকে একটি মুছুন।")
    try:
        if request:
            await m.answer("অ্যাপ বানাচ্ছি, একটু অপেক্ষা করুন...")

            size = max(core.user(uid)["tokens"], 6000)
            if uid == apphandlers.config.OWNER_ID:
                size = max(size, limits.get("task_max"))
            apphandlers.tasks[uid] = asyncio.current_task()
            try:
                for attempt in range(3):
                    try:
                        assets = await appwriter.write_app(
                            f"App name: {name}\n{request}{images.RULE}", size, limits.get("max_files"), m.answer,
                            lambda n: core.add_usage(uid, n), lambda n: core.within_quota(uid, n), uid=uid)
                        break
                    except RuntimeError as e:
                        if attempt == 2 or "শেষ করা যায়নি" not in str(e):
                            raise
                        await m.answer("একটি ফাইল অসম্পূর্ণ ছিল, আবার চেষ্টা করছি...")
            finally:
                apphandlers.tasks.pop(uid, None)
        if icon or "app-icon.png" not in assets:
            assets["app-icon.png"] = icon or game_icon(assets) or logo.make(name)
        if missing := images.slots(assets):
            return await images.start(m, state, {"name": name, "assets": assets, "request": request}, missing)
        await apphandlers.offer(m, uid, name, assets=assets)
        await apphandlers.run_build(uid, m)
    except (Exception, asyncio.CancelledError) as e:
        job = appwriter.load(uid) if request else None
        await m.answer(f"ব্যর্থ: {str(e) or 'বাতিল হয়েছে'}",
                       reply_markup=kb([("▶️ যেখানে থেমেছে সেখান থেকে", "resume")]) if job else None)

async def finish(m, uid, state):
    """Build after the pictures have been collected."""
    data = await state.get_data()
    await state.clear()
    if "name" not in data:
        return
    if uid in apphandlers.tasks:
        return await m.answer("আগের অ্যাপটি এখনো তৈরি হচ্ছে।")
    try:
        await apphandlers.offer(m, uid, data["name"], assets=data["assets"])
        await apphandlers.run_build(uid, m)
    except Exception as e:
        await m.answer(f"ব্যর্থ: {e}")

async def continue_job(m, uid, state):
    job = appwriter.load(uid)
    if not job:
        return await m.answer("চালু করার মতো কোনো কাজ নেই।")
    # the stored request starts with the "App name:" line
    first, request = job["request"].split("\n", 1)
    await state.set_data({"name": first.removeprefix("App name: "), "assets": None, "request": request})
    await make(m, uid, state, None)

@f.callback_query(F.data == "resume")
async def resume(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await continue_job(c.message, c.from_user.id, state)

@f.message(Command("resume"))
async def resume_command(m: Message, state: FSMContext):
    await continue_job(m, m.from_user.id, state)
