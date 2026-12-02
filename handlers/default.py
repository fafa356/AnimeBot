from aiogram import Router, Bot
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, animation, FSInputFile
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

    gif_path = "Media/cute_anime.gif"
    animation = FSInputFile(gif_path)
    path_for_art = "Media/hello_anime.gif"
    anim_for_art = FSInputFile(path_for_art)
    if message.from_user.username == "artyrqwerty":
        await message.answer_animation(
            animation = anim_for_art,
            caption=f"Привіт Арчі"
        )
    else:
        await message.answer_animation(
            animation=animation,
            caption=f"Привіт {message.from_user.first_name}! Напиши /botinfo"
        )
