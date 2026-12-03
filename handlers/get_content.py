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
    Message,
)

from db.repository import count_watch_list_by_status, get_watchlist_by_status
from keyboards.reply import BTN_LISTS

class GetAnimeState(StatesGroup):
    waiting_status = State()


router = Router(name="get_status")

PAGE_SIZE = 10

STATUS_NAMES = {
    "watching": "Дивлюсь👀",
    "planned": "Хочу глянути🎯",
    "completed": "Завершено✅",
    "dropped": "Покинуто❌",
}


# Початкове повідомлення про вибір статусу
@router.message(Command("get_status"))
@router.message(StateFilter("*"), F.text == BTN_LISTS)
async def get_anime(message: Message, state: FSMContext) -> None:
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Дивлюсь👀",
                    callback_data="get_status:watching",
                    style="primary",
                ),
                InlineKeyboardButton(
                    text="Хочу глянути🎯",
                    callback_data="get_status:planned",
                    style="primary",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Завершено✅",
                    callback_data="get_status:completed",
                    style="primary",
                ),
                InlineKeyboardButton(
                    text="Покинуто❌",
                    callback_data="get_status:dropped",
                    style="primary",
                ),
            ],
        ]
    )
    await state.set_state(GetAnimeState.waiting_status)

    bot_msg = await message.answer("Виберіть статус:", reply_markup=keyboard)
    # Відстежуємо id повідомлення бота для видалення
    await state.update_data(bot_msg=bot_msg.message_id)


@router.callback_query(F.data.startswith("get_status:"))
async def on_status_entered(
    callback: CallbackQuery, state: FSMContext, bot: Bot
) -> None:
    if not callback.data or not isinstance(callback.message, Message):
        await callback.answer()
        return

    await callback.answer()

    # Видалення повідомлення з кнопками вибору статусу
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    try:
        await callback.message.delete()
    except Exception:
        pass

    if msg_id:
        try:
            await bot.delete_message(
                chat_id=callback.message.chat.id, message_id=msg_id
            )
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    _, status = callback.data.split(":", 1)
    await state.update_data(status=status)
    await state.clear()

    await show_watchlist(
        callback.message,
        user_id=callback.from_user.id,
        status=status,
        page=0,
    )


def format_watchlist_page(
    rows: list[aiosqlite.Row],
    *,
    status_name: str,
    total: int,
    page: int = 0,
    limit: int = PAGE_SIZE,
) -> str:
    if total == 0:
        return "У цьому списку поки нічого немає."

    total_pages = max(1, math.ceil(total / limit))
    start_num = page * limit + 1

    lines = [
        f"<b>Список {html.escape(status_name)}:</b> (всього: <b>{total}</b>, стор. {page + 1}/{total_pages})\n"
    ]

    for i, row in enumerate(rows, start=start_num):
        title = html.escape(row["title"])
        season = row["season_number"]
        score = row["score"]
        score_text = f" — ⭐ {score}/10" if score is not None else ""
        lines.append(f"{i}. <b>{title}</b> (сезон {season}){score_text}")

    return "\n".join(lines)


def build_pagination_kb(
    status: str, page: int, total_pages: int
) -> InlineKeyboardMarkup | None:
    if total_pages <= 1:
        return None

    row: list[InlineKeyboardButton] = []
    if page > 0:
        row.append(
            InlineKeyboardButton(
                text="⬅️", callback_data=f"wl_page:{status}:{page - 1}"
            )
        )
    row.append(
        InlineKeyboardButton(
            text=f"{page + 1}/{total_pages}", callback_data="wl_noop"
        )
    )
    if page < total_pages - 1:
        row.append(
            InlineKeyboardButton(
                text="➡️", callback_data=f"wl_page:{status}:{page + 1}"
            )
        )

    return InlineKeyboardMarkup(inline_keyboard=[row])


async def show_watchlist(
    target: Message | CallbackQuery,
    *,
    user_id: int,
    status: str,
    page: int = 0,
) -> None:
    safe_page = max(0, page)
    total = await count_watch_list_by_status(user_id, status)
    total_pages = max(1, math.ceil(total / PAGE_SIZE))

    if safe_page >= total_pages:
        safe_page = total_pages - 1

    rows = await get_watchlist_by_status(
        user_id, status, page=safe_page, limit=PAGE_SIZE
    )
    status_name = STATUS_NAMES.get(status, status)
    text = format_watchlist_page(
        rows,
        status_name=status_name,
        total=total,
        page=safe_page,
        limit=PAGE_SIZE,
    )
    kb = build_pagination_kb(status, safe_page, total_pages) if total > 0 else None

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
        await target.answer(text, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data.startswith("wl_page:"))
async def on_watchlist_page(callback: CallbackQuery) -> None:
    if not callback.data:
        await callback.answer()
        return

    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Некоректна кнопка", show_alert=True)
        return

    _, status, raw_page = parts
    try:
        page = int(raw_page)
    except ValueError:
        await callback.answer("Некоректна сторінка", show_alert=True)
        return

    await show_watchlist(
        callback, user_id=callback.from_user.id, status=status, page=page
    )


@router.callback_query(F.data == "wl_noop")
async def on_watchlist_noop(callback: CallbackQuery) -> None:
    await callback.answer()