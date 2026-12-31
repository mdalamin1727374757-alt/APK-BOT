"""Pictures inside built apps: ask the user for each one; Pexels, AI or a drawing fills the rest."""
import base64, html, io, os, re
from urllib.parse import quote
import aiohttp
from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.types import CallbackQuery, Message
from PIL import Image, ImageDraw, ImageOps
import vault
from keyboards import kb

im = Router()
NAME = re.compile(r"\bimg-[a-z0-9-]+\.jpg\b")
LIMIT, AI_LIMIT = 12, 6
RULE = ("\nIMAGES: wherever the app needs a picture, use a local file named img-<short-english-name>.jpg, "
        'for example <img src="img-mountain.jpg" alt="mountain at sunrise">. Always write alt in English '
        "describing the picture. Do not create those image files and do not use web image links. At most 12 pictures. "
        'A photo editing app must also let the user pick a photo with <input type="file" accept="image/*">.')

def slots(assets):
    """{filename: description} of the pictures the app refers to and does not have yet."""
    found = {}
    for path, body in assets.items():
        if not path.endswith((".html", ".js", ".css")):
            continue
        text = body.decode("utf-8", "ignore")
        alts = {}
        for tag in re.findall(r"<img\b[^>]*>", text):
            src, alt = NAME.search(tag), re.search(r"""\balt=(["'])(.*?)\1""", tag)
            if src and alt:
                alts[src[0]] = alt[2]
        for name in NAME.findall(text):
            if name not in assets and (name in alts or name not in found):
                found[name] = alts.get(name) or name[4:-4].replace("-", " ")
    return dict(list(found.items())[:LIMIT])

def to_jpg(data):
    img = Image.open(io.BytesIO(data))
    if img.width * img.height > 40_000_000:
        raise ValueError("too large")
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((1280, 1280))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=82)
    return out.getvalue()

def drawing(name):
    base = tuple(60 + b % 140 for b in name.encode()[-3:])
    img = Image.new("RGB", (800, 600), base)
    d = ImageDraw.Draw(img)
    d.ellipse((520, 80, 660, 220), fill=(255, 220, 120))
    d.polygon([(0, 600), (260, 250), (520, 600)], fill=tuple(c // 2 for c in base))
    d.polygon([(250, 600), (560, 330), (800, 600)], fill=tuple(c // 3 for c in base))
    out = io.BytesIO()
    img.save(out, "JPEG")
    return out.getvalue()

async def pexels(s, text):
    key = vault.get("Pexels") or os.getenv("PEXELS_API_KEY")
    if not key:
        return None
    async with s.get(f"https://api.pexels.com/v1/search?per_page=1&query={quote(text[:80])}",
                     headers={"Authorization": key}) as r:
        photos = (await r.json())["photos"] if r.status == 200 else []
    if not photos:
        return None
    async with s.get(photos[0]["src"]["large"]) as r:
        return to_jpg(await r.read()) if r.status == 200 else None

async def ai_image(s, text):
    """Paid: used only when AI_IMAGES=on."""
    key = vault.get("Gemini") or os.getenv("GEMINI_API_KEY")
    if not key or os.getenv("AI_IMAGES") != "on":
        return None
    model = os.getenv("GEMINI_IMAGE_MODEL") or "gemini-3.1-flash-image"
    async with s.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                      headers={"x-goog-api-key": key},
                      json={"contents": [{"parts": [{"text": f"A picture for a mobile app: {text}"}]}]}) as r:
        if r.status != 200:
            return None
        data = await r.json()
    for part in data["candidates"][0]["content"]["parts"]:
        if "inlineData" in part:
            return to_jpg(base64.b64decode(part["inlineData"]["data"]))

async def fill(assets):
    """Give every missing picture a file, so building never stops because of pictures."""
    missing = slots(assets)
    if not missing:
        return assets
    assets, used = dict(assets), 0
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as s:
        for name, text in missing.items():
            picture = None
            for source in (pexels, ai_image):
                if source is ai_image and used >= AI_LIMIT:
                    break
                try:
                    used += source is ai_image
                    picture = await source(s, text)
                except Exception as e:
                    print(f"picture {name}: {type(e).__name__}")
                if picture:
                    break
            assets[name] = picture or drawing(name)
    return assets

async def ask(m, state):
    data = await state.get_data()
    if not data.get("todo"):
        return
    name, text = data["todo"][0]
    done = data["total"] - len(data["todo"])
    await m.answer(f"🖼 ছবি {done + 1}/{data['total']} পাঠান\nকী ছবি: {html.escape(text)}\n"
                   f"ফাইল: <code>{name}</code>", parse_mode="HTML",
                   reply_markup=kb([("এটা বাদ দিন", "img:skip"), ("বাকি সব বাদ দিন", "img:all")]))

async def start(m, state, data, missing):
    await state.set_state("appimg")
    await state.set_data({**data, "todo": list(missing.items()), "total": len(missing)})
    await ask(m, state)

async def step(m, uid, state, picture=None, skip_all=False):
    data = await state.get_data()
    if not data.get("todo"):      # already finished by an earlier tap or photo
        return
    todo, assets = data["todo"], data["assets"]
    if picture:
        assets[todo[0][0]] = picture
    todo = [] if skip_all else todo[1:]
    await state.update_data(todo=todo, assets=assets)
    if todo:
        return await ask(m, state)
    import flow
    await m.answer("ছবি নেওয়া শেষ, অ্যাপ বানাচ্ছি...")
    await flow.finish(m, uid, state)

@im.message(StateFilter("appimg"), F.photo | F.document.mime_type.startswith("image/"))
async def got_picture(m: Message, state, bot: Bot):
    item = m.photo[-1] if m.photo else m.document
    try:
        picture = to_jpg((await bot.download(item)).read())
    except Exception:
        return await m.answer("ছবিটি পড়া গেল না। অন্য ছবি পাঠান।")
    await step(m, m.from_user.id, state, picture)

@im.callback_query(StateFilter("appimg"), F.data.in_({"img:skip", "img:all"}))
async def skip(c: CallbackQuery, state):
    await c.answer()
    await step(c.message, c.from_user.id, state, skip_all=c.data == "img:all")

@im.message(StateFilter("appimg"), F.text, ~F.text.startswith("/"))
async def remind(m: Message, state):
    await ask(m, state)
