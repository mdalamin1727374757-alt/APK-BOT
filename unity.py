"""/unity: send the owner the Unity bus simulator scripts."""
import os
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, FSInputFile
import config

u = Router()
PACK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Unity_BusSim_Scripts.zip")

@u.message(Command("unity"), F.chat.type == "private", F.from_user.id == config.OWNER_ID)
async def send_unity(m: Message):
    if not os.path.isfile(PACK):
        return await m.answer("Unity_BusSim_Scripts.zip ফাইলটি সার্ভারে নেই।")
    await m.answer_document(FSInputFile(PACK), caption="Unity বাস সিমুলেটরের ৯টি স্ক্রিপ্ট। এটি সম্পূর্ণ গেম বা APK নয়।")
