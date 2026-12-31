"""The owner's quality file, added to the instructions the AI follows when it writes apps and games."""
from pathlib import Path
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message
import config, core
from db import q

sd = Router()
owner = F.from_user.id == config.OWNER_ID
FILE = Path(__file__).with_name("quality_standard.md")
LIMIT = 6000      # it is sent with every writing step, so it must stay small

def text():
    row = q("SELECT value FROM prefs WHERE key='quality_standard'")
    return row[0][0] if row else FILE.read_text(encoding="utf-8")

def save(value):
    value = value.strip()
    if not value or len(value) > LIMIT:
        raise ValueError(f"ফাইলটি খালি অথবা {LIMIT} অক্ষরের বড়")
    q("INSERT OR REPLACE INTO prefs VALUES('quality_standard',?)", value)

@sd.message(Command("standard"), owner)
async def show(m: Message):
    await m.answer_document(BufferedInputFile(text().encode(), "quality_standard.md"),
                            caption="AI এই নিয়ম মেনে অ্যাপ লেখে। বদলে আবার আপলোড করতে পারেন।")

@sd.message(Command("setstandard"), owner)
async def replace(m: Message, bot: Bot):
    source = m.reply_to_message
    if not (source and source.document) or (source.document.file_size or 0) > 4 * LIMIT:
        return await m.answer("ছোট .md বা .txt ফাইল পাঠিয়ে সেটিতে reply করে /setstandard দিন।")
    try:
        save((await bot.download(source.document)).read().decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        return await m.answer(f"সেভ হয়নি: {e}")
    core.audit(m.from_user.id, "quality_standard", "", source.document.file_name)
    await m.answer("নতুন Quality ফাইল চালু হয়েছে।")
