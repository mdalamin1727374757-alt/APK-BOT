"""Premium membership paid with Telegram Stars (no external gateway or merchant account)."""
import asyncio, logging, time
from datetime import date, timedelta
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery
import config, core, member, wallet
from db import q
from keyboards import kb

py = Router()
owner = F.from_user.id == config.OWNER_ID

def plans():
    return q("SELECT name,stars,days,tokens FROM star_plans ORDER BY stars")

def plan_row(name):
    row = q("SELECT name,stars,days,tokens FROM star_plans WHERE name=?", name)
    return row[0] if row else None

def label(row):
    name, stars, days, tokens = row
    return f"{name}: {stars}⭐, {days} দিন, {'অসীম' if not tokens else tokens} token"

def payload(row):
    return "p:" + ":".join(str(x) for x in row)

def parse(text):
    """The plan row, only if the invoice still matches what the owner offers now."""
    parts = (text or "").split(":")
    row = plan_row(parts[1]) if len(parts) == 5 and parts[0] == "p" else None
    return row if row and payload(row) == text else None

def grant(uid, row, charge_id):
    """Idempotent: Telegram may deliver the same payment twice."""
    if q("SELECT 1 FROM star_payments WHERE charge_id=?", charge_id):
        return None
    name, stars, days, tokens = row
    end = wallet.add_premium(uid, days, tokens)
    current, until = member.plan(uid)
    today = core.now().date()
    base = max(date.fromisoformat(until), today) if current != "free" else today
    q("INSERT OR REPLACE INTO prefs VALUES(?,?)", f"plan:{uid}",
      f"{'vip' if current == 'vip' else 'premium'}|{base + timedelta(days=days)}")
    q("INSERT INTO star_payments VALUES(?,?,?,?,?,?)", charge_id, uid, name, stars, end, time.time())
    core.audit(uid, "stars_payment", charge_id, f"{name} {stars} {end}")
    return end

@py.message(Command("addplan"), owner)
async def add_plan(m: Message, command: CommandObject):
    a = (command.args or "").split()
    ok = (len(a) == 4 and a[0].isascii() and a[0].isalnum() and len(a[0]) <= 20 and all(x.isdecimal() for x in a[1:])
          and 1 <= int(a[1]) <= 100000 and 1 <= int(a[2]) <= 3650 and int(a[3]) <= 10**9)
    if not ok:
        return await m.answer("/addplan নাম stars দিন token   (token 0 = অসীম)\nযেমন: /addplan month 100 30 500000")
    q("INSERT OR REPLACE INTO star_plans VALUES(?,?,?,?)", a[0], int(a[1]), int(a[2]), int(a[3]))
    await m.answer("সেভ হয়েছে। " + label(plan_row(a[0])))

@py.message(Command("delplan"), owner)
async def delete_plan(m: Message, command: CommandObject):
    q("DELETE FROM star_plans WHERE name=?", (command.args or "").strip())
    await m.answer("\n".join(map(label, plans())) or "কোনো plan নেই, বিক্রি বন্ধ।")

@py.message(Command("freetokens"), owner)
async def free_tokens(m: Message, command: CommandObject):
    a = (command.args or "").strip()
    if a == "off":
        q("DELETE FROM prefs WHERE key='free_tokens'")
    elif a.isdecimal():
        q("INSERT OR REPLACE INTO prefs VALUES('free_tokens',?)", a)
    else:
        return await m.answer("/freetokens সংখ্যা|off\nপ্রত্যেক user মোট কত free token পাবে")
    await m.answer(f"Free token: {a}")

@py.message(Command("give"), owner)
async def give(m: Message, command: CommandObject):
    a = (command.args or "").split()
    if len(a) != 2 or not a[0].isdecimal() or not a[1].lstrip("-").isdecimal():
        return await m.answer("/give userID token   (কমাতে ঋণাত্মক সংখ্যা)")
    key = f"grant:{a[0]}"
    row = q("SELECT value FROM prefs WHERE key=?", key)
    q("INSERT OR REPLACE INTO prefs VALUES(?,?)", key, str((int(row[0][0]) if row else 0) + int(a[1])))
    core.audit(m.from_user.id, "give_tokens", a[0], a[1])
    hint = "" if wallet.enabled() else "\nআগে /freetokens সংখ্যা দিন, নাহলে এই সীমা কাজ করবে না।"
    await m.answer(f"{a[0]}\n{wallet.describe(int(a[0]))}{hint}")

@py.message(Command("mytokens"))
async def my_tokens(m: Message):
    if m.from_user.id == config.OWNER_ID:
        return await m.answer("আপনি Owner: সবকিছু ফ্রি, কোনো সীমা নেই।")
    await m.answer(wallet.describe(m.from_user.id) + "\nআরও নিতে /buy")

@py.message(Command("buy", "plans"), F.chat.type == "private")
async def buy(m: Message):
    if m.from_user.id == config.OWNER_ID:
        return await m.answer("আপনি Owner: সবকিছু ফ্রি। Plan বানাতে /addplan, মুছতে /delplan।\n"
                              + "\n".join(map(label, plans())))
    rows = plans()
    if not rows:
        return await m.answer("Premium বিক্রি এখন বন্ধ।")
    await m.answer("Plan বেছে নিন:", reply_markup=kb(*[[(label(r), f"buy:{r[0]}")] for r in rows]))

@py.callback_query(F.data.startswith("buy:"))
async def send_invoice(c: CallbackQuery):
    row = plan_row(c.data[4:])
    if not row or c.from_user.id == config.OWNER_ID:
        return await c.answer("এই plan নেওয়া যাবে না", show_alert=True)
    await c.message.answer_invoice(title=f"Premium: {row[0]}", description=label(row), payload=payload(row),
                                   currency="XTR", provider_token="",
                                   prices=[LabeledPrice(label="Premium", amount=row[1])])
    await c.answer()

@py.message(Command("paysupport"), F.chat.type == "private")
async def pay_support(m: Message, command: CommandObject):
    """Telegram requires payment bots to answer this."""
    if not command.args:
        return await m.answer("পেমেন্টে সমস্যা হলে লিখুন: /paysupport আপনার সমস্যা")
    await m.bot.send_message(config.OWNER_ID, f"💳 {m.from_user.id}: {command.args[:1500]}\nউত্তর: /reply {m.from_user.id} বার্তা")
    await m.answer("Owner-কে পাঠানো হয়েছে।")

@py.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    ok = parse(query.invoice_payload)
    await query.answer(ok=bool(ok), error_message=None if ok else "Plan বদলেছে, আবার /buy দিন।")

@py.message(F.successful_payment)
async def paid(m: Message):
    p = m.successful_payment
    parts = p.invoice_payload.split(":")   # checked at pre-checkout; honour what was paid for
    row = (parts[1], int(parts[2]), int(parts[3]), int(parts[4]))
    end = grant(m.from_user.id, row, p.telegram_payment_charge_id)
    if end:
        await m.answer(f"ধন্যবাদ। Premium {end} পর্যন্ত চালু।\n{wallet.describe(m.from_user.id)}")

async def notify_expiring(bot, days=3):
    today = core.now().date()
    for key, value in q("SELECT key,value FROM prefs WHERE key LIKE 'plan:%'"):
        uid, (name, until) = int(key[5:]), value.split("|")
        if name == "free" or not str(today) <= until <= str(today + timedelta(days=days)):
            continue
        if q("SELECT 1 FROM expiry_notices WHERE user_id=? AND until=?", uid, until):
            continue
        try:
            await bot.send_message(uid, f"আপনার {name} plan {until} তারিখে শেষ হবে। নবায়ন: /buy")
            q("INSERT INTO expiry_notices VALUES(?,?)", uid, until)
        except Exception:
            logging.warning("expiry notice not delivered to %s", uid)

async def expiry_loop(bot):
    while True:
        try:
            await notify_expiring(bot)
        except Exception:
            logging.exception("expiry check failed")
        await asyncio.sleep(6 * 3600)

@py.callback_query(F.data == "premium", owner)
async def premium_panel(c: CallbackQuery):
    free = q("SELECT value FROM prefs WHERE key='free_tokens'")
    await c.message.answer(
        f"Free token (জনপ্রতি): {free[0][0] if free else 'বন্ধ'}\nPlan:\n" + ("\n".join(map(label, plans())) or "নেই")
        + "\n\nবদলাতে নিচের বিভাগে যান।", reply_markup=kb([("💎 Token ও Premium সেটিংস", "g:premium")]))
    await c.answer()
