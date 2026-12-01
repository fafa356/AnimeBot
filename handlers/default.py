from aiogram import Router, Bot
from aiogram.filters import CommandStart, Command
from aiogram.types import Message
import os

from db import repository as repo

router = Router(name="default")

bot = Bot(os.getenv("BOT_TOKEN"))




@router.message(Command("botinfo"))
async def cmd_botnfo(message: Message):
    me = await bot.get_me()

    await message.answer(
        "Інформація про бота:\n"
        f"ID: {me.id}\n"
        f"Ім'я: {me.first_name}\n"
        f"Username: {me.username}"

    )

@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await repo.insert_user(message.from_user.id, message.from_user.username)
    await message.answer(f"Привіт {message.from_user.first_name}! Напиши /botinfo")

