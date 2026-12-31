"""Draws a sketch of how an app or game will look, from a small JSON description."""
import io, re
from pathlib import Path
from PIL import Image, ImageColor, ImageDraw, ImageFont, features

FONT = str(Path(__file__).with_name("FreeSans.ttf"))
W, H = 540, 960

def shape(text):
    """Without libraqm, at least put Bengali left-side vowel signs before their consonant."""
    text = re.sub(r"[^\u0020-\u024f\u0980-\u09ff\u2010-\u203a\u2190-\u2bff]", "", str(text)).strip()
    if features.check("raqm"):
        return text
    text = text.replace("\u09cb", "\u09c7\u09be").replace("\u09cc", "\u09c7\u09d7")
    return re.sub(r"((?:[\u0995-\u09b9\u09dc-\u09df]\u09cd)*[\u0995-\u09b9\u09dc-\u09df]\u09bc?)([\u09bf\u09c7\u09c8])", r"\2\1", text)

def color(value, default):
    try:
        return ImageColor.getrgb(str(value))[:3]
    except ValueError:
        return ImageColor.getrgb(default)

def render(screen):
    colors = screen.get("colors") or {}
    bg, primary = color(colors.get("bg"), "#f4f5f7"), color(colors.get("primary"), "#1a73e8")
    ink = color(colors.get("text"), "#111111")
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)

    def write(box, text, size=26, fill=ink):
        text = shape(text)
        font = ImageFont.truetype(FONT, size)
        while text and d.textlength(text, font=font) > box[2] - box[0] - 12:
            text = text[:-1]
        d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, font=font, fill=fill, anchor="mm")

    def button(box, text, fill=primary):
        d.rounded_rectangle(box, 16, fill=fill)
        write(box, text, 26, "white" if sum(fill) < 500 else "black")

    d.rectangle((0, 0, W, 100), fill=primary)
    write((0, 0, W, 100), screen.get("title", "App"), 34, "white" if sum(primary) < 500 else "black")
    blocks = [b for b in screen.get("blocks", []) if isinstance(b, dict)][:9]
    weights = {"scene": 5, "grid": 4, "list": 3, "image": 3, "card": 2}
    total = sum(weights.get(b.get("type"), 1) for b in blocks) or 1
    unit = min((H - 120 - 12 * len(blocks)) / total, 150)
    y = 116
    for b in blocks:
        kind, text = b.get("type"), b.get("text", "")
        items = [str(x) for x in b.get("items") or []][:20]
        h = int(unit * weights.get(kind, 1))
        box = (20, y, W - 20, y + h)
        if kind == "scene":
            d.rectangle((20, y, W - 20, y + h * 0.4), fill=color(b.get("sky"), "#87ceeb"))
            d.rectangle((20, y + h * 0.4, W - 20, y + h), fill=color(b.get("ground"), "#3f8f3f"))
            d.polygon([(W / 2 - 30, y + h * 0.4), (W / 2 + 30, y + h * 0.4), (W - 110, y + h), (110, y + h)],
                      fill=color(b.get("road"), "#444444"))
            houses = b.get("houses") or ["#d9a066", "#c0504d", "#1e88e5", "#8e24aa"]
            for i in range(6):
                x = 30 + (i // 2) * 55 if i % 2 == 0 else W - 80 - (i // 2) * 55
                base = y + h * (0.72 - (i // 2) * 0.12)
                d.rectangle((x, base - 70, x + 50, base), fill=color(houses[i % len(houses)], "#c0504d"))
                d.polygon([(x - 6, base - 70), (x + 25, base - 100), (x + 56, base - 70)], fill=(120, 40, 30))
            d.rounded_rectangle((W / 2 - 55, y + h * 0.68, W / 2 + 55, y + h * 0.95), 12, fill=color(b.get("vehicle"), "#f9a825"))
            d.rectangle((W / 2 - 40, y + h * 0.72, W / 2 + 40, y + h * 0.8), fill=(35, 50, 70))
            write((20, y, W - 20, y + 44), text, 24, "black")
        elif kind in ("grid", "buttons", "nav"):
            columns = 4 if kind == "grid" else max(1, min(len(items), 4))
            rows = max(1, -(-len(items) // columns))
            cw, rh = (W - 40) / columns, h / rows
            for i, item in enumerate(items):
                x, top = 20 + (i % columns) * cw, y + (i // columns) * rh
                button((x + 4, top + 4, x + cw - 4, top + rh - 4), item)
        elif kind == "list":
            rows = items or [text]
            for i, item in enumerate(rows[:6]):
                top = y + i * h / len(rows[:6])
                d.rounded_rectangle((20, top + 3, W - 20, top + h / len(rows[:6]) - 3), 12, fill="white")
                write((20, top, W - 20, top + h / len(rows[:6])), item, 24, "black")
        elif kind == "button":
            button(box, text)
        else:
            if kind != "text":
                d.rounded_rectangle(box, 16, fill="white", outline=(190, 190, 190), width=2)
            write(box, text or " ".join(items), 28, "black" if kind != "text" else ink)
        y += h + 12
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
