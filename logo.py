"""Logo agent: draws an icon from the app name when the user sends none. Uses no AI quota."""
import hashlib, io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def make(name):
    hue = hashlib.sha256(name.encode()).digest()[0]
    img = Image.new("HSV", (192, 192), (hue, 180, 190)).convert("RGBA")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(Path(__file__).with_name("FreeSans.ttf")), 110)
    letter = (name.strip() or "A")[0].upper()
    draw.text((96, 96), letter, font=font, fill="white", anchor="mm")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
