import html
import math

import aiosqlite
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from keyboards.reply import get_main_menu_kb
from keyboards.reply import BTN_EDIT, BTN_CANCEL
from db.repository import (
    count_user_entries_by_title,
    find_user_entries_by_title,
    update_watchlist_score,
    update_watchlist_status,
    delete_watchlist_entry,
)

router = Router(name="edit-content")

EDIT_PAGE_SIZE = 8

STATUS_SHORT = {
    "watching": "👀",
    "planned": "🎯",
    "completed": "✅",
    "dropped": "❌",
}

STATUS_LABELS = {
    "watching": "Дивлюсь👀",
    "planned": "Хочу глянути🎯",
    "completed": "Завершено✅",
    "dropped": "Покинуто❌",
}


class EditAnime(StatesGroup):
    waiting_name = State()
    choosing_entry = State()
    choosing_status = State()
    choosing_score = State()
    confirming_delete = State()

BTN_EDIT_STATUS = "✏️ Змінити статус"
BTN_EDIT_SCORE = "✏️ Змінити оцінку"
BTN_DELETE_ENTRY = "🗑️ Видалити запис"

def get_reply_kb() -> ReplyKeyboardMarkup:
  return ReplyKeyboardMarkup(
      keyboard=[
          [KeyboardButton(text=BTN_EDIT_STATUS)],
          [KeyboardButton(text=BTN_EDIT_SCORE)],
          [KeyboardButton(text=BTN_DELETE_ENTRY)],
          [KeyboardButton(text=BTN_CANCEL)],
      ],
      resize_keyboard=True,
      one_time_keyboard=True,
      input_field_placeholder="Оберіть дію або введіть команду ...",
  )
def get_delete_confirm_kb(watch_id: int) -> InlineKeyboardMarkup:
  return InlineKeyboardMarkup(
      inline_keyboard=[[
          InlineKeyboardButton(
              text="🗑️ Так, видалити",
              callback_data=f"edit_del_confirm:{watch_id}",
          ),
          InlineKeyboardButton(
              text="↩️ Скасувати",
              callback_data="edit_del_cancel",
          ),
      ]]
  )

def get_status_choice_kb(watch_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Дивлюсь👀",
                    callback_data=f"edit_set_status:{watch_id}:watching",
                ),
                InlineKeyboardButton(
                    text="Хочу глянути🎯",
                    callback_data=f"edit_set_status:{watch_id}:planned",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Завершено✅",
                    callback_data=f"edit_set_status:{watch_id}:completed",
                ),
                InlineKeyboardButton(
                    text="Покинуто❌",
                    callback_data=f"edit_set_status:{watch_id}:dropped",
                ),
            ],
        ]
    )


def get_score_choice_kb(watch_id: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    for score in range(1, 11):
        current_row.append(
            InlineKeyboardButton(
                text=str(score),
                callback_data=f"edit_set_score:{watch_id}:{score}",
            )
        )
        if len(current_row) == 5:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _short_title(title: str, max_len: int = 20) -> str:
    cleaned = " ".join(title.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def format_edit_button_label(row: aiosqlite.Row) -> str:
    title = _short_title(row["title"], max_len=20)
    kind = row["kind"]
    season_num = row["season_number"]
    score = row["score"]
    status_icon = STATUS_SHORT.get(row["status"], "")

    meta = f"с.{season_num}" if kind == "tv" else "фільм"
    score_part = f" • ⭐{score}" if score is not None else ""
    icon_part = f" • {status_icon}" if status_icon else ""

    label = f"{title} ({meta}){score_part}{icon_part}"
    return label[:64]


def format_edit_candidates(
    *,
    query: str,
    total: int,
    page: int = 0,
    limit: int = EDIT_PAGE_SIZE,
) -> tuple[str, int]:
    total_pages = max(1, math.ceil(total / limit))
    text = (
        "<b>Знайдені варіанти — оберіть запис:</b>\n"
        f"Запит: <code>{html.escape(query)}</code> • "
        f"всього: <b>{total}</b> • стор. <b>{page + 1}/{total_pages}</b>"
    )
    return text, total_pages


def build_edit_results_kb(
    rows: list[aiosqlite.Row],
    *,
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    keyboard: list[list[InlineKeyboardButton]] = []

    for row in rows:
        watch_id = row["watch_id"]
        keyboard.append(
            [
                InlineKeyboardButton(
                    text=format_edit_button_label(row),
                    callback_data=f"edit_pick:{watch_id}",
                )
            ]
        )

    if total_pages > 1:
        nav_row: list[InlineKeyboardButton] = []
        if page > 0:
            nav_row.append(
                InlineKeyboardButton(
                    text="⬅️", callback_data=f"edit_page:{page - 1}"
                )
            )
        nav_row.append(
            InlineKeyboardButton(
                text=f"{page + 1}/{total_pages}", callback_data="edit_noop"
            )
        )
        if page < total_pages - 1:
            nav_row.append(
                InlineKeyboardButton(
                    text="➡️", callback_data=f"edit_page:{page + 1}"
                )
            )
        keyboard.append(nav_row)

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


async def show_edit_search_results(
    target: Message | CallbackQuery,
    state: FSMContext,
    *,
    user_id: int,
    query: str,
    page: int = 0,
) -> None:
    total = await count_user_entries_by_title(user_id, query)
    if total == 0:
        msg = target.message if isinstance(target, CallbackQuery) else target
        if isinstance(msg, Message):
            sent = await msg.answer(
                "За цим запитом у вашому списку нічого не знайдено."
            )
            await state.update_data(bot_msg=sent.message_id)
        if isinstance(target, CallbackQuery):
            await target.answer()
        return

    total_pages = max(1, math.ceil(total / EDIT_PAGE_SIZE))
    safe_page = max(0, min(page, total_pages - 1))

    rows = await find_user_entries_by_title(
        user_id,
        query,
        page=safe_page,
        limit=EDIT_PAGE_SIZE,
    )
    text, total_pages = format_edit_candidates(
        query=query,
        total=total,
        page=safe_page,
        limit=EDIT_PAGE_SIZE,
    )
    kb = build_edit_results_kb(
        rows,
        page=safe_page,
        total_pages=total_pages,
    )

    await state.set_state(EditAnime.choosing_entry)

    if isinstance(target, CallbackQuery):
        if isinstance(target.message, Message):
            try:
                await target.message.edit_text(
                    text, parse_mode="HTML", reply_markup=kb
                )
            except TelegramBadRequest as exc:
                if "message is not modified" not in str(exc):
                    raise
        await target.answer()
    else:
        sent = await target.answer(text, parse_mode="HTML", reply_markup=kb)
        await state.update_data(
            edit_query=query,
            bot_msg=sent.message_id,
        )


@router.message(Command("edit"))
@router.message(StateFilter("*"), F.text == BTN_EDIT)
async def edit_mes(message: Message, state: FSMContext) -> None:
    await state.clear()
    menu_msg = await message.answer(
        "Оберіть дію:",
        reply_markup=get_reply_kb(),
    )
    await state.update_data(menu_msg_id=menu_msg.message_id)

@router.message(
    F.text.in_({BTN_EDIT_STATUS, BTN_EDIT_SCORE, BTN_DELETE_ENTRY})
)
async def edit_action_btn(
    message: Message, state: FSMContext, bot: Bot
) -> None:
  if message.text == BTN_EDIT_STATUS:
    action = "status"
    label = "Зміна статусу"
  elif message.text == BTN_EDIT_SCORE:
    action = "score"
    label = "Зміна оцінки"
  else:
    action = "delete"
    label = "Видалення запису"

  data = await state.get_data()
  menu_msg_id = data.get("menu_msg_id")
  if menu_msg_id:
    try:
      await bot.delete_message(chat_id=message.chat.id, message_id=menu_msg_id)
    except Exception:
      pass

  try:
    await message.delete()
  except Exception:
    pass

  await state.set_state(EditAnime.waiting_name)
  await state.update_data(edit_action=action, menu_msg_id=None)

  await message.answer(f"✏️ <b>{label}</b>", parse_mode="HTML")
  bot_msg = await message.answer("Введіть назву:")
  await state.update_data(bot_msg=bot_msg.message_id)

@router.message(EditAnime.waiting_name, F.text)
async def check_name(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    try:
        await message.delete()
    except Exception:
        pass
    if msg_id:
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    query = (message.text or "").strip()
    if not query:
        bot_msg = await message.answer(
            "Назва не може бути порожньою. Введіть назву:"
        )
        await state.update_data(bot_msg=bot_msg.message_id)
        return

    await show_edit_search_results(
        message,
        state,
        user_id=message.from_user.id,
        query=query,
        page=0,
    )


@router.callback_query(F.data.startswith("edit_page:"))
async def on_edit_page(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.data:
        await callback.answer()
        return

    _, raw_page = callback.data.split(":", 1)
    try:
        page = int(raw_page)
    except ValueError:
        await callback.answer("Некоректна сторінка", show_alert=True)
        return

    data = await state.get_data()
    query = data.get("edit_query")
    if not query:
        await callback.answer(
            "Запит застарів, запустіть /edit ще раз", show_alert=True
        )
        return

    await show_edit_search_results(
        callback,
        state,
        user_id=callback.from_user.id,
        query=query,
        page=page,
    )


@router.callback_query(F.data.startswith("edit_pick:"))
async def on_edit_pick(callback: CallbackQuery, state: FSMContext) -> None:
  if not callback.data or not isinstance(callback.message, Message):
    await callback.answer()
    return

  _, raw_watch_id = callback.data.split(":", 1)
  try:
    watch_id = int(raw_watch_id)
  except ValueError:
    await callback.answer("Некоректний запис", show_alert=True)
    return

  data = await state.get_data()
  action = data.get("edit_action")
  await state.update_data(edit_watch_id=watch_id)

  if action == "delete":
    await state.set_state(EditAnime.confirming_delete)
    await callback.message.edit_text(
        "Видалити цей запис зі списку?\nДію не можна буде скасувати.",
        parse_mode="HTML",
        reply_markup=get_delete_confirm_kb(watch_id),
    )
  elif action == "score":
    await state.set_state(EditAnime.choosing_score)
    await callback.message.edit_text(
        "Оберіть нову оцінку (<b>1–10</b>):",
        parse_mode="HTML",
        reply_markup=get_score_choice_kb(watch_id),
    )
  elif action == "status":
    await state.set_state(EditAnime.choosing_status)
    await callback.message.edit_text(
        "Оберіть новий <b>статус</b>:",
        parse_mode="HTML",
        reply_markup=get_status_choice_kb(watch_id),
    )
  else:
    await callback.answer(
        "Дію не визначено, запустіть /edit ще раз", show_alert=True
    )
    return

  await callback.answer()

@router.callback_query(F.data.startswith("edit_set_status:"))
async def on_edit_set_status(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.data or not isinstance(callback.message, Message):
        await callback.answer()
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Некоректні дані", show_alert=True)
        return

    _, raw_watch_id, new_status = parts
    if new_status not in STATUS_LABELS:
        await callback.answer("Невідомий статус", show_alert=True)
        return

    try:
        watch_id = int(raw_watch_id)
    except ValueError:
        await callback.answer("Некоректний запис", show_alert=True)
        return

    updated = await update_watchlist_status(
        callback.from_user.id, watch_id, new_status
    )
    await state.clear()

    if not updated:
        await callback.message.edit_text(
            "Запис не знайдено або він вам не належить."
        )
        await callback.message.answer(
            "Оберіть дію:", reply_markup=get_main_menu_kb()
        )
    else:
        await callback.message.edit_text(
            f"✅ Статус оновлено на: <b>{STATUS_LABELS[new_status]}</b>",
            parse_mode="HTML",
        )
        await callback.message.answer(
            "Головне меню:", reply_markup=get_main_menu_kb()
        )
    await callback.answer()


@router.callback_query(F.data.startswith("edit_set_score:"))
async def on_edit_set_score(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.data or not isinstance(callback.message, Message):
        await callback.answer()
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Некоректні дані", show_alert=True)
        return

    _, raw_watch_id, raw_score = parts
    try:
        watch_id = int(raw_watch_id)
        new_score = int(raw_score)
    except ValueError:
        await callback.answer("Некоректні дані", show_alert=True)
        return

    if not (1 <= new_score <= 10):
        await callback.answer("Оцінка має бути від 1 до 10", show_alert=True)
        return

    updated = await update_watchlist_score(
        callback.from_user.id, watch_id, new_score
    )
    await state.clear()

    if not updated:
        await callback.message.edit_text(
            "Запис не знайдено або він вам не належить."
        )
        await callback.message.answer(
            "Оберіть дію:", reply_markup=get_main_menu_kb()
        )
    else:
        await callback.message.edit_text(
            f"✅ Оцінку оновлено: <b>⭐ {new_score}/10</b>",
            parse_mode="HTML",
        )
        await callback.message.answer(
            "Оберіть дію:", reply_markup=get_main_menu_kb()
        )
    await callback.answer()

@router.callback_query(F.data.startswith("edit_del_confirm:"))
async def on_edit_del_confirm(
    callback: CallbackQuery, state: FSMContext
) -> None:
  if not callback.data or not isinstance(callback.message, Message):
    await callback.answer()
    return

  _, raw_watch_id = callback.data.split(":", 1)
  try:
    watch_id = int(raw_watch_id)
  except ValueError:
    await callback.answer("Некоректний запис", show_alert=True)
    return

  deleted = await delete_watchlist_entry(callback.from_user.id, watch_id)
  await state.clear()

  if not deleted:
    await callback.message.edit_text(
        "Запис не знайдено або він вам не належить."
    )
    await callback.message.answer(
        "Головне меню:", reply_markup=get_main_menu_kb()
    )
  else:
    await callback.message.edit_text(
        "🗑️ Запис видалено зі списку.",
        parse_mode="HTML",
    )
    await callback.message.answer(
        "Головне меню:", reply_markup=get_main_menu_kb()
    )
  await callback.answer()


@router.callback_query(F.data == "edit_del_cancel")
async def on_edit_del_cancel(
    callback: CallbackQuery, state: FSMContext
) -> None:
  await state.clear()
  if isinstance(callback.message, Message):
    await callback.message.edit_text("Видалення скасовано.")
    await callback.message.answer(
        "Головне меню:", reply_markup=get_main_menu_kb()
    )
  await callback.answer()


@router.callback_query(F.data == "edit_noop")
async def on_edit_noop(callback: CallbackQuery) -> None:
    await callback.answer()