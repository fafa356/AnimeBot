import asyncio
from dbm import sqlite3
from sqlite3 import Error as SQLiteError, IntegrityError
from aiogram import Router, F, Bot
from aiogram.filters import Command, StateFilter
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, animation, FSInputFile, \
    message_auto_delete_timer_changed
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import html

from db.repository import add_anime_entry


class AddAnimeStates(StatesGroup):
    waiting_name = State()
    edit_name = State()
    waiting_season = State()
    waiting_watching = State()
    waiting_score = State()

router = Router(name="add_content")

@router.message(StateFilter("*"), Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("⚠️ Немає активної дії для скасування.")
        return

    await state.clear()
    await message.answer("🟢 Дію скасовано.")

# Початкове повідомлення про ввід аніме
@router.message(Command("add_anime"))
async def add_anime(message: Message, state: FSMContext) -> None:
    # Переводимо користувача в стан очікування назви
    await state.set_state(AddAnimeStates.waiting_name)

    bot_msg = await message.answer("Введіть назву аніме:")
    # відстежуємо id повідомлення бота для видалення
    await state.update_data(bot_msg=bot_msg.message_id)


# Ловимо назву аніме від користувача
@router.message(AddAnimeStates.waiting_name, F.text, )
async def create_new(message: Message, state: FSMContext, bot: Bot) -> None:
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    if not message.text:
        return

    name = message.text.strip()

    await state.update_data(name = name)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text = "Підтвердити", callback_data = "confirm", style = "success"),
            InlineKeyboardButton(text = "Змінити", callback_data = "edit", style = "primary")]
        ]
    )

    bot_msg = await message.answer(f"Назва: {name}", reply_markup=keyboard)
    await state.update_data(bot_msg=bot_msg.message_id)

# Ловимо від edit або confirm name і далі обираємо kind
async def go_next_step(message: Message, state: FSMContext, bot: Bot) -> None:

    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text= "Фільм", callback_data="kind:movie", style="primary"),
             InlineKeyboardButton(text="Серіал", callback_data="kind:tv", style="primary")
            ]
        ]
    )
    bot_msg = await message.answer("Оберіть тип", reply_markup=keyboard)
    await state.update_data(bot_msg=bot_msg.message_id)

# Збереження типу тайтла
@router.callback_query(F.data.startswith("kind:"))
async def on_kind_selected(callback: CallbackQuery, state: FSMContext, bot: Bot):
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await callback.message.delete()
            await  bot.delete_message(chat_id=callback.message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    if not callback.data:
        return

    await callback.answer()

    _, kind = callback.data.split(":", 1)
    await state.update_data(kind=kind)


    if kind == "movie":
        await state.update_data(season_number=1)
        if isinstance(callback.message, Message):
            await get_watching(callback.message, state, bot)
        return

    await state.set_state(AddAnimeStates.waiting_season)
    if isinstance(callback.message, Message):
        bot_msg = await callback.message.answer("Введіть номер сезону: ")
        await state.update_data(bot_msg=bot_msg.message_id)

# Якщо обрано confirm в "Створити новий"
@router.callback_query(F.data == "confirm")
async def on_confirm(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await go_next_step(callback.message, state, bot)

# Якщо обрано edit в "Створити новий"
@router.callback_query(F.data == "edit")
async def on_edit(callback: CallbackQuery, state: FSMContext, bot: Bot):
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await callback.message.delete()
            await  bot.delete_message(chat_id=callback.message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    await callback.answer()
    await state.set_state(AddAnimeStates.edit_name)

    if isinstance(callback.message, Message):
        bot_msg = await callback.message.answer("Введіть нову назву:")
        await state.update_data(bot_msg=bot_msg.message_id)

# Редагування назви з "Створити новий"
@router.message(AddAnimeStates.edit_name, F.text)
async def on_new_title_entered(message: Message, state: FSMContext, bot: Bot):

    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    new_name = (message.text or "").strip()
    if not new_name:
        await message.answer("❗ Назва не може бути порожньою. Введіть ще раз:")
        return

    await state.update_data(name=new_name)
    await go_next_step(message, state, bot)


# Вибір кількості сеонів
@router.message(AddAnimeStates.waiting_season, F.text)
async def  on_season_entered(message:Message, state: FSMContext, bot: Bot) -> None:
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    raw_text = (message.text or "").strip()
    if not raw_text.isdigit() or int(raw_text) <= 0 or int(raw_text) > 999:
        bot_msg = await message.answer("❗ Введіть коректне число сезону (від 1 до 999):")
        await state.update_data(bot_msg=bot_msg.message_id)
        return
    season_number = int(raw_text)
    await state.update_data(season_number=season_number)
    await state.set_state(None)
    await get_watching(message, state, bot)

# Вибір статусу
async def get_watching(message: Message, state: FSMContext, bot: Bot) -> None:
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text= "Дивлюсь👀", callback_data="status:watching", style="primary"),
             InlineKeyboardButton(text="Хочу глянути🎯", callback_data="status:planned", style="primary")
            ],
            [InlineKeyboardButton(text="Завершено✅", callback_data="status:completed", style="primary"),
             InlineKeyboardButton(text="Покинуто❌", callback_data="status:dropped", style="primary")
            ]
        ]
    )
    await state.set_state(AddAnimeStates.waiting_watching)
    bot_msg = await message.answer("Виберіть статус:", reply_markup=keyboard)
    await state.update_data(bot_msg=bot_msg.message_id)

# Збереження статусу
@router.callback_query(F.data.startswith("status:"))
async def on_status_selected(callback: CallbackQuery, state:FSMContext, bot: Bot):
    if not callback.data:
        return
    await callback.answer()
    _, status = callback.data.split(":", 1)
    await state.update_data(status = status)
    await state.set_state(None)
    if isinstance(callback.message, Message):
        await set_score(callback.message, state, bot)

# Вибір оцінки
async def set_score(message: Message, state: FSMContext, bot: Bot):
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard= [
            [InlineKeyboardButton(text="Пропустити", callback_data="score:pass", style="primary")]
        ]
    )
    data = await state.get_data()
    status = data.get("status")

    if status == "watching" or status == "planned":
        await state.update_data(score=None)
        await save_watch_entry(message,state, bot)
    else:
        await state.set_state(AddAnimeStates.waiting_score)
        bot_msg = await message.answer("Введіть оцінку (від 1 до 10): ", reply_markup=keyboard)
        await state.update_data(bot_msg=bot_msg.message_id)

# Обробка кнопки "Пропустити" на виборі оцінки
@router.callback_query(F.data.startswith("score:"))
async def on_pass_selected(callback:CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not callback.data:
        return
    await callback.answer()

    await state.update_data(score=None)
    await state.set_state(None)

    if isinstance(callback.message, Message):
        await save_watch_entry(callback.message, state, bot)

# Обробка оцінки
@router.message(AddAnimeStates.waiting_score, F.text)
async def on_score_entered(message: Message, state: FSMContext, bot: Bot) -> None:
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    raw_text = (message.text or "").strip()
    if not raw_text.isdigit() or int(raw_text) < 1 or int(raw_text) > 10:
        bot_msg = await message.answer("❗ Введіть коректну оцінку (від 1 до 10):")
        await state.update_data(bot_msg=bot_msg.message_id)
        return
    score = int(raw_text)
    await state.update_data(score=score)
    await state.set_state(None)
    await save_watch_entry(message, state, bot)

# Перевірка даних користувачем
async def save_watch_entry(message:Message, state: FSMContext, bot: Bot) -> None:
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await message.delete()
            await  bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    data = await state.get_data()
    name = data.get("name")
    kind = data.get("kind")
    season_number = data.get("season_number")
    status = data.get("status")
    score = data.get("score")

    match kind:
        case "movie":
            kind_name = "Фільм"
        case "tv":
            kind_name = "Серіал"

    match status:
        case "dropped":
            stat_name = "Покинуто"
        case "completed":
            stat_name = "Завершено"
        case "planned":
            stat_name = "Хочу глянути"
        case "watching":
            stat_name = "Дивлюсь"

    score_line = (
        f"• <b>Оцінка:</b> ⭐ <code>{score}/10</code>\n" if score is not None else ""
    )
    season_line = (
        f"\n• <b>Сезон:</b> <code>{season_number}</code>" if kind == "tv" else ""
    )
    safe_name = html.escape(name)
    text = (
        "🏁 <b>Перевірте дані перед збереженням:</b>\n\n"
        f"🎬 <b>{safe_name}</b>\n"
        "<blockquote>"
        f"• <b>Тип:</b> {kind_name}"
        f"{season_line}\n"
        f"• <b>Статус:</b> {stat_name}\n"
        f"{score_line}\n"
        "</blockquote>"
    )


    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Зберегти", callback_data="save:confirm", style="success"),
             InlineKeyboardButton(text="Скасувати", callback_data="save:cancel", style="primary")]
        ]
    )

    bot_msg = await message.answer(text, parse_mode="HTML", reply_markup=keyboard)
    await state.update_data(bot_msg=bot_msg.message_id)

#Збереженння в базу даних
@router.callback_query(F.data.startswith("save:"))
async def save(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    gif_path = "Media/anime_thumbs_up.gif"
    # видалення повідомлення
    data = await state.get_data()
    msg_id = data.get("bot_msg")
    if msg_id:
        try:
            await callback.message.delete()
            await  bot.delete_message(chat_id=callback.message.chat.id, message_id=msg_id)
        except Exception:
            pass
        await state.update_data(bot_msg=None)

    if not callback.data :
        return
    await callback.answer()

    _, data_save = callback.data.split(":", 1)
    await state.set_state(None)

    if data_save == "cancel":
        await state.clear()
        if isinstance(callback.message, Message):
            await callback.message.answer("🟡 Cкасовано!")
    else:
        data = await state.get_data()
        name = data.get("name")
        kind = data.get("kind")
        season_number = data.get("season_number")
        status = data.get("status")
        score = data.get("score")

        try:
            result = await add_anime_entry(
                user_id= callback.from_user.id,
                title= name,
                kind = kind,
                season_number = season_number,
                status = status,
                score = score,
            )
        except ValueError as err:
            if callback.message:
                await callback.message.answer(
                    f"⚠️ <b>Некоректні дані:</b> {err}", parse_mode="HTML"
                )
            return
        except IntegrityError:
            if callback.message:
                await callback.message.answer(
                    "⚠️ <b>Не вдалося зберегти запис:</b> порушено обмеження бази даних.",
                    parse_mode="HTML",
                )
            return
        except SQLiteError:
            if callback.message:
                await callback.message.answer(
                    "❌ <b>Помилка бази даних.</b> Спробуйте ще раз пізніше.",
                    parse_mode="HTML",
                )
            return

        await state.clear()

        if isinstance(callback.message, Message):
            temp_msg = await callback.message.answer("⏳ Записую дані...")
            await asyncio.sleep(3)
            try:
                await temp_msg.delete()
            except Exception:
                pass
            animation = FSInputFile(gif_path)

            safe_name = html.escape(name)
            type_line = f"📺 Сезон: <b>{season_number}</b>" if kind == "tv" else "🎬 <b>Фільм</b>"
            caption = (
                "✅ <b>Успішно записано!</b>\n\n"
                "<blockquote>"
                f"<b>{safe_name}</b>\n"
                f"{type_line}"
                "</blockquote>"
            )

            await callback.message.answer_animation(
                animation = animation,
                caption= caption,
                parse_mode = "HTML"
            )

