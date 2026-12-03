from aiogram import Router, Bot, F
from aiogram.filters import CommandStart, Command, StateFilter
from aiogram.types import Message, FSInputFile
from aiogram.fsm.context import FSMContext
import os

from db import repository as repo

from keyboards.reply import (
    BTN_ADD,
    BTN_CANCEL,
    BTN_EDIT,
    BTN_LISTS,
    get_main_menu_kb,
)

router = Router(name="default")

bot = Bot(os.getenv("BOT_TOKEN"))



@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
  if message.from_user:
    await repo.insert_user(message.from_user.id, message.from_user.username)

  await state.clear()

  if message.from_user and message.from_user.username == "Lubomir0n":
    animation = FSInputFile("Media/hello_anime.gif")
    greeting = "Привіт бро по пузіку!"
  else:
    animation = FSInputFile("Media/cute_anime.gif")
    first_name = message.from_user.first_name if message.from_user else "друже"
    greeting = f"Привіт {first_name}!"

  caption = (
      f"{greeting} Це твій трекер аніме та фільмів.\n\n"
      "Що тут можна робити:\n"
      "• Додавати сезони та фільми в список\n"
      "• Переглядати списки за статусами\n"
      "• Змінювати статуси, ставити оцінки (1–10) та видаляти записи\n"
      "• Дивитися статистику переглядів\n\n"
      "Обирай дію на панелі внизу або скористайся командами:\n"
      "• /add_anime — додати запис\n"
      "• /get_anime — переглянути списки\n"
      "• /edit — змінити статус, оцінку або видалити запис\n"
      "• /stats — переглянути статистику\n"
      "• /cancel — скасувати поточну дію"
  )

  await message.answer_animation(
      animation=animation,
      caption=caption,
      reply_markup=get_main_menu_kb(),
  )

@router.message(StateFilter("*"), Command("cancel"))
@router.message(StateFilter("*"), F.text == BTN_CANCEL)
async def cmd_cancel(
    message: Message, state: FSMContext, bot: Bot
) -> None:
  data = await state.get_data()
  msg_ids = [
      msg_id
      for msg_id in (data.get("menu_msg_id"), data.get("bot_msg"))
      if msg_id
  ]

  try:
    await message.delete()
  except Exception:
    pass

  for msg_id in msg_ids:
    try:
      await bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
    except Exception:
      pass

  await state.clear()
  await message.answer(
      "Дію скасовано.",
      reply_markup=get_main_menu_kb(),
  )