"""Paste any AI API key into the owner's private chat: find the company, test it, then save it."""
import re
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
import ai, config, core, vault
from db import q
from keyboards import kb

k = Router()
owner = F.from_user.id == config.OWNER_ID
KEY = re.compile(r"\s*(sk-|gsk_|AIza|AQ\.|xai-|csk-)[\w.\-]{20,}\s*")

async def install(m, uid, name, key):
    wait = await m.answer(f"🔎 {name} key পরীক্ষা করছি...")
    status, model, detail = await ai.try_key(name, key)
    if status == "bad":
        return await wait.edit_text(f"❌ {name}: key কাজ করেনি, সেভ করিনি।\n{detail}")
    vault.put(name, key)
    ai.warned.discard(name)
    ai.cooling.pop(name, None)
    if model:
        q("INSERT OR REPLACE INTO prefs VALUES(?,?)", f"model:{name}", model)
    q("INSERT OR REPLACE INTO prefs VALUES(?,?)", f"off:{name}", "0")
    core.audit(uid, "apikey_set", name, "(hidden)")
    note = {"ok": f"✅ {name}: কাজ করছে, সেভ হয়েছে।\nমডেল: {model}",
            "busy": f"⏳ {name}: key সেভ হয়েছে, তবে এখন সীমা পূর্ণ।",
            "credit": f"⚠️ {name}: key সেভ হয়েছে, কিন্তু credit নেই। billing যোগ না করলে চলবে না।"}[status]
    await wait.edit_text(note)

async def pasted(m, state):
    """A key on its own, or anything sent right after choosing a company in the menu."""
    if await state.get_state() == "setkey":
        return (await state.get_data()).get("provider") not in (None, "GitHub")
    return bool(KEY.fullmatch(m.text or ""))

@k.message(owner, F.chat.type == "private", F.text, ~F.text.startswith("/"), pasted)
async def got_key(m: Message, state: FSMContext):
    key = m.text.strip()
    chosen = (await state.get_data()).get("provider") if await state.get_state() == "setkey" else None
    try:
        await m.delete()
    except Exception:
        await m.answer("মেসেজটি নিজে মুছে ফেলুন।")
    if len(key) < 20 or len(key.split()) != 1:
        return await m.answer("এটি API key বলে মনে হচ্ছে না। আবার পাঠান।", reply_markup=kb([("বাতিল", "owner")]))
    name = chosen if chosen not in (None, "auto") else config.detect(key)
    await state.clear()
    if not name:        # never send a key to companies it may not belong to
        await state.update_data(newkey=key)
        buttons = [(p[0], f"kfor:{p[0]}") for p in config.PROVIDERS]
        return await m.answer("Key-এর ধরন দেখে কোম্পানি চিনতে পারিনি। কোনটির key?",
                              reply_markup=kb(*[buttons[i:i + 2] for i in range(0, len(buttons), 2)]))
    await install(m, m.from_user.id, name, key)

@k.callback_query(F.data.startswith("kfor:"), owner)
async def chosen_company(c: CallbackQuery, state: FSMContext):
    await c.answer()
    key = (await state.get_data()).get("newkey")
    name = c.data[5:]
    if key and name in [p[0] for p in config.PROVIDERS]:
        await state.clear()
        await install(c.message, c.from_user.id, name, key)
