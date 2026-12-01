import aiosqlite
from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from db.repository import find_titles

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
        await message.answer("Немає активної дії для скасування.")
        return

    await state.clear()
    await message.answer("Дію скасовано.")

def build_item_keyboards(rows: list[aiosqlite.Row]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for row in rows:
        builder.button(
            text=row["title"],
            callback_data=f"item_{row['id']}",
            style="primary"
        )

    builder.adjust(1) # Кількість кнопок в 1 рядку

    # Додаємо ще одну кнопку на новий рядок окремо
    builder.row()
    builder.button(
        text="➕ Додати новий тайтл",
        callback_data="add_new_title",
        style="success"
    )
    return builder.as_markup()


@router.message(Command("add_anime"))
async def add_anime(message: Message, state: FSMContext) -> None:
    # Переводимо користувача в стан очікування назви
    await state.set_state(AddAnimeStates.waiting_name)
    await message.answer("Введи назву аніме")


# Відповідь на запитання про назву
@router.message(AddAnimeStates.waiting_name)
async def check_name(message: Message, state:FSMContext):
    # зберігаємо отриману відповідь у пам'ять FSM
    await state.update_data(name=message.text)
    # Отримуємо збережені дані
    data = await state.get_data()
    name = data.get("name")

    if not name:
        return
    # пошук в базі
    rows = await find_titles(name)

    if not rows:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(
                    text=f"Створити тайтл {name}?",
                    callback_data=f"name:{name}",
                    style="success"
                )
                ]
            ]
        )
        await message.answer("Нічого не знайдено", reply_markup=keyboard)
        return

    keyboard = build_item_keyboards(rows)
    await message.answer("Оберіть елемент:", reply_markup=keyboard)


# Відповідь на "Створити новий"
@router.callback_query(F.data.startswith("name:"))
async def create_new(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.data:
        return

    data = await state.get_data()
    name = data.get("name")

    await callback.answer()

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text = "Підтвердити", callback_data = "confirm", style = "success"),
            InlineKeyboardButton(text = "Змінити", callback_data = "edit", style = "primary")]
        ]
    )
    if isinstance(callback.message, Message):
        await callback.message.answer(f"Назва {name}", reply_markup=keyboard)

# Ловимо від edit або confirm name і далі обираємо kind
async def go_next_step(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    name = data.get("name")
    await message.answer(f"Назву зафіксовано: {name}")

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text= "Фільм", callback_data="kind:movie", style="primary"),
             InlineKeyboardButton(text="Серіал", callback_data="kind:tv", style="primary")
            ]
        ]
    )
    await message.answer("Оберіть тип тайтлу", reply_markup=keyboard)


# Збереження типу тайтла
@router.callback_query(F.data.startswith("kind:"))
async def on_kind_selected(callback: CallbackQuery, state: FSMContext):
    if not callback.data:
        return

    _, kind = callback.data.split(":", 1)
    await state.update_data(kind=kind)
    await callback.answer()

    if kind == "movie":
        await state.update_data(season_number=1)
        if isinstance(callback.message, Message):
            await get_watching(callback.message, state)
        return

    await state.set_state(AddAnimeStates.waiting_season)
    if isinstance(callback.message, Message):
        await callback.message.answer("Введіть номер сезону (наприклад, 1 або 2):")

# Якщо обрано confirm в "Створити новий"
@router.callback_query(F.data == "confirm")
async def on_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await go_next_step(callback.message, state)

# Якщо обрано edit в "Створити новий"
@router.callback_query(F.data == "edit")
async def on_edit(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(AddAnimeStates.edit_name)

    if isinstance(callback.message, Message):
        await callback.message.answer("Введіть нову назву:")

# Редагування назви з "Створити новий"
@router.message(AddAnimeStates.edit_name, F.text)
async def on_new_title_entered(message: Message, state: FSMContext):
    new_name = (message.text or "").strip()
    if not new_name:
        await message.answer("Назва не може бути порожньою. Введіть ще раз:")
        return

    await state.update_data(name=new_name)
    await go_next_step(message, state)



@router.message(AddAnimeStates.waiting_season, F.text)
async def  on_season_entered(message:Message, state: FSMContext) -> None:
    raw_text = (message.text or "").strip()
    if not raw_text.isdigit() or int(raw_text) <= 0 or int(raw_text) > 999:
        await message.answer("Введіть коректне число сезону (від 1 до 999):")
        return
    season_number = int(raw_text)
    await state.update_data(season_number=season_number)
    await state.set_state(None)
    await get_watching(message, state)

# Вибір статусу
async def get_watching(message: Message, state: FSMContext) -> None:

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
    await message.answer("Виберіть статус:", reply_markup=keyboard)

# Збереження статусу
@router.callback_query(F.data.startswith("status:"))
async def on_status_selected(callback: CallbackQuery, state:FSMContext):
    if not callback.data:
        return
    await callback.answer()
    _, status = callback.data.split(":", 1)
    await state.update_data(status = status)
    await state.set_state(None)
    if isinstance(callback.message, Message):
        await set_score(callback.message, state)


async def set_score(message: Message, state: FSMContext):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard= [
            [InlineKeyboardButton(text="Пропустити", callback_data="score:pass", style="primary")]
        ]
    )
    data = await state.get_data()
    status = data.get("status")

    if status == "watching" or status == "planned":
        await state.update_data(score=None)
        await save_watch_entry(message,state)
    else:
        await state.set_state(AddAnimeStates.waiting_score)
        await message.answer("Введіть оцінку (від 1 до 10): ", reply_markup=keyboard)

@router.callback_query(F.data.startswith("score:"))
async def on_pass_selected(callback:CallbackQuery, state: FSMContext):
    if not callback.data:
        return
    await callback.answer()

    _, score = callback.data.split(":", 1)
    await state.update_data(score=None)
    await state.set_state(None)

    if isinstance(callback.message, Message):
        await save_watch_entry(callback.message, state)

@router.message(AddAnimeStates.waiting_score, F.text)
async def on_score_entered(message: Message, state: FSMContext) -> None:
    raw_text = (message.text or "").strip()
    if not raw_text.isdigit() or int(raw_text) < 1 or int(raw_text) > 10:
        await message.answer("Введіть коректну оцінку (від 1 до 10):")
        return
    score = int(raw_text)
    await state.update_data(score=score)
    await state.set_state(None)
    await save_watch_entry(message, state)

async def save_watch_entry(message:Message, state: FSMContext):
    data = await state.get_data()
    name = data.get("name")
    kind = data.get("kind")
    season_number = data.get("season_number")
    status = data.get("status")
    score = data.get("score")

    await message.answer(
        f"Збережено:\nназва: {name}\nтип: {kind}\nкількість сезлнів: {season_number}\n статус: {status}\n оцінка:{score}")