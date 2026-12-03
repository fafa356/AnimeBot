from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from db.repository import get_user_stats
from keyboards.reply import BTN_STATS, get_main_menu_kb

router = Router(name="stats")


def format_stats_message(stats: dict) -> str:
  total = stats["total"]
  if total == 0:
    return (
        "📊 <b>Ваша статистика</b>\n\n"
        "У вашому списку поки немає записів.\n"
        "Додайте перше аніме через меню або команду /add_anime."
    )

  avg_line = (
      f"<b>{stats['avg_score']}/10</b> (оцінено: <b>{stats['rated']}</b>)"
      if stats["avg_score"] is not None
      else "ще немає оцінок"
  )

  return (
      "📊 <b>Ваша статистика</b>\n\n"
      f"📌 Усього записів: <b>{total}</b>\n"
      f"🎬 Унікальних: <b>{stats['unique_titles']}</b>\n"
      f"⭐ Середня оцінка: {avg_line}\n"
      f"🏆 Оцінок 10/10: <b>{stats['max_score_count']}</b>\n\n"
      "<b>За статусами:</b>\n"
      f"• Дивлюсь👀: <b>{stats['watching']}</b>\n"
      f"• Хочу глянути🎯: <b>{stats['planned']}</b>\n"
      f"• Завершено✅: <b>{stats['completed']}</b>\n"
      f"• Покинуто❌: <b>{stats['dropped']}</b>\n\n"
      "<b>За форматом:</b>\n"
      f"• Сезони/серіали: <b>{stats['tv']}</b>\n"
      f"• Фільми: <b>{stats['movies']}</b>"
  )


@router.message(StateFilter("*"), Command("stats"))
@router.message(StateFilter("*"), F.text == BTN_STATS)
async def cmd_stats(message: Message, state: FSMContext) -> None:
  if not message.from_user:
    return

  await state.clear()
  stats = await get_user_stats(message.from_user.id)
  text = format_stats_message(stats)

  await message.answer(
      text,
      parse_mode="HTML",
      reply_markup=get_main_menu_kb(),
  )