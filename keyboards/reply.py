from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

BTN_ADD = "➕ Додати аніме"
BTN_LISTS = "📚 Мої списки"
BTN_EDIT = "✏️ Редагувати"
BTN_STATS = "📊 Статистика"
BTN_CANCEL = "❌ Скасувати"


def get_main_menu_kb() -> ReplyKeyboardMarkup:
  return ReplyKeyboardMarkup(
      keyboard=[
          [
              KeyboardButton(text=BTN_ADD),
              KeyboardButton(text=BTN_LISTS),
          ],
          [
              KeyboardButton(text=BTN_EDIT),
              KeyboardButton(text=BTN_STATS),
          ],
          [
              KeyboardButton(text=BTN_CANCEL),
          ],
      ],
      resize_keyboard=True,
      one_time_keyboard=False,
      input_field_placeholder="Оберіть дію або введіть команду...",
  )