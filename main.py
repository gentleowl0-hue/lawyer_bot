"""
Telegram-бот для предоставления юридических документов
Версия для aiogram 3.x
"""

import asyncio
import json
import logging
import os
import sqlite3
from typing import Dict, List, Optional

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from dotenv import load_dotenv

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Загрузка переменных окружения
load_dotenv()
BOT_TOKEN = os.getenv('BOT_TOKEN')

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден в .env файле!")

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()


# ============================================================================
# FSM States для режима "Подбор по ситуации"
# ============================================================================

class SituationStates(StatesGroup):
    """Состояния для режима подбора документов по ситуации"""
    waiting_for_user_type = State()
    waiting_for_case_type = State()
    waiting_for_description = State()


# ============================================================================
# Работа с базой данных (Избранное)
# ============================================================================

def init_db():
    """Инициализация базы данных для избранного"""
    conn = sqlite3.connect('favorites.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS favorites (
            user_id INTEGER NOT NULL,
            template_id TEXT NOT NULL,
            PRIMARY KEY (user_id, template_id)
        )
    ''')
    conn.commit()
    conn.close()
    logger.info("База данных инициализирована")


def add_to_favorites(user_id: int, template_id: str) -> bool:
    """Добавить документ в избранное"""
    try:
        conn = sqlite3.connect('favorites.db')
        cursor = conn.cursor()
        cursor.execute(
            'INSERT OR IGNORE INTO favorites (user_id, template_id) VALUES (?, ?)',
            (user_id, template_id)
        )
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    except Exception as e:
        logger.error(f"Ошибка добавления в избранное: {e}")
        return False


def remove_from_favorites(user_id: int, template_id: str) -> bool:
    """Удалить документ из избранного"""
    try:
        conn = sqlite3.connect('favorites.db')
        cursor = conn.cursor()
        cursor.execute(
            'DELETE FROM favorites WHERE user_id = ? AND template_id = ?',
            (user_id, template_id)
        )
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    except Exception as e:
        logger.error(f"Ошибка удаления из избранного: {e}")
        return False


def get_user_favorites(user_id: int) -> List[str]:
    """Получить список ID избранных документов пользователя"""
    try:
        conn = sqlite3.connect('favorites.db')
        cursor = conn.cursor()
        cursor.execute(
            'SELECT template_id FROM favorites WHERE user_id = ?',
            (user_id,)
        )
        favorites = [row[0] for row in cursor.fetchall()]
        conn.close()
        return favorites
    except Exception as e:
        logger.error(f"Ошибка получения избранного: {e}")
        return []


def is_favorite(user_id: int, template_id: str) -> bool:
    """Проверить, находится ли документ в избранном"""
    return template_id in get_user_favorites(user_id)


# ============================================================================
# Загрузка и работа с шаблонами документов
# ============================================================================

def load_templates() -> List[Dict]:
    """Загрузить шаблоны из JSON файла"""
    try:
        with open('templates.json', 'r', encoding='utf-8') as f:
            templates = json.load(f)
        logger.info(f"Загружено {len(templates)} шаблонов")
        return templates
    except Exception as e:
        logger.error(f"Ошибка загрузки шаблонов: {e}")
        return []


# Глобальная переменная с шаблонами
TEMPLATES = load_templates()


def get_template_by_id(template_id: str) -> Optional[Dict]:
    """Получить шаблон по ID"""
    for template in TEMPLATES:
        if template['id'] == template_id:
            return template
    return None


def get_categories() -> List[str]:
    """Получить список уникальных категорий"""
    categories = list(set(t['category'] for t in TEMPLATES))
    return sorted(categories)


def get_subcategories(category: str) -> List[str]:
    """Получить список подкатегорий для категории"""
    subcats = list(set(
        t['subcategory'] for t in TEMPLATES if t['category'] == category
    ))
    return sorted(subcats)


def get_templates_by_category(category: str, subcategory: Optional[str] = None) -> List[Dict]:
    """Получить шаблоны по категории и опционально подкатегории"""
    if subcategory:
        return [
            t for t in TEMPLATES
            if t['category'] == category and t['subcategory'] == subcategory
        ]
    return [t for t in TEMPLATES if t['category'] == category]


def search_templates(query: str) -> List[Dict]:
    """Поиск шаблонов по запросу (в названии, описании и тегах)"""
    query_lower = query.lower()
    results = []

    for template in TEMPLATES:
        score = 0

        # Поиск в названии
        if query_lower in template['title'].lower():
            score += 3

        # Поиск в описании
        if query_lower in template['description'].lower():
            score += 2

        # Поиск в тегах
        for tag in template['tags']:
            if query_lower in tag.lower():
                score += 1

        if score > 0:
            results.append((template, score))

    # Сортировка по релевантности
    results.sort(key=lambda x: x[1], reverse=True)
    return [r[0] for r in results]


def filter_templates_by_situation(user_type: str, case_type: str) -> List[Dict]:
    """Фильтрация шаблонов по типу пользователя и ситуации"""
    return [
        t for t in TEMPLATES
        if user_type in t['user_types'] and case_type in t['cases']
    ]


# ============================================================================
# Клавиатуры
# ============================================================================

def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Главное меню"""
    buttons = [
        [InlineKeyboardButton(text="📂 Каталог документов", callback_data="catalog")],
        [InlineKeyboardButton(text="🔍 Поиск по шаблонам", callback_data="search")],
        [InlineKeyboardButton(text="🧩 Подбор по ситуации", callback_data="situation")],
        [InlineKeyboardButton(text="⭐ Избранное", callback_data="favorites")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_categories_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура с категориями"""
    categories = get_categories()
    buttons = [
        [InlineKeyboardButton(text=cat, callback_data=f"cat_{cat}")]
        for cat in categories
    ]
    buttons.append([InlineKeyboardButton(text="⬅ В главное меню", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_subcategories_keyboard(category: str) -> InlineKeyboardMarkup:
    """Клавиатура с подкатегориями"""
    subcats = get_subcategories(category)
    buttons = [
        [InlineKeyboardButton(text=subcat, callback_data=f"subcat_{category}_{subcat}")]
        for subcat in subcats
    ]
    buttons.append([InlineKeyboardButton(text="⬅ Назад к категориям", callback_data="catalog")])
    buttons.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_templates_keyboard(templates: List[Dict], prefix: str = "doc") -> InlineKeyboardMarkup:
    """Клавиатура со списком документов"""
    buttons = []
    for i, template in enumerate(templates[:10], 1):  # Ограничение 10 документов
        buttons.append([
            InlineKeyboardButton(
                text=f"{i}. {template['title']}",
                callback_data=f"{prefix}_{template['id']}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="⬅ Назад", callback_data="catalog")])
    buttons.append([InlineKeyboardButton(text="🏠 В главное меню", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_document_card_keyboard(template_id: str, user_id: int, back_to: str = "catalog") -> InlineKeyboardMarkup:
    """Клавиатура карточки документа"""
    template = get_template_by_id(template_id)
    if not template:
        return InlineKeyboardMarkup(inline_keyboard=[])

    is_fav = is_favorite(user_id, template_id)
    fav_text = "❌ Удалить из избранного" if is_fav else "⭐ Добавить в избранное"
    fav_action = "unfav" if is_fav else "fav"

    buttons = [
        [InlineKeyboardButton(text="📄 Получить ссылку", url=template['file_url'])],
        [InlineKeyboardButton(text=fav_text, callback_data=f"{fav_action}_{template_id}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data=back_to)],
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_user_type_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура выбора типа пользователя"""
    buttons = [
        [InlineKeyboardButton(text="🧍 Физическое лицо", callback_data="utype_personal")],
        [InlineKeyboardButton(text="🏢 Юридическое лицо", callback_data="utype_business")],
        [InlineKeyboardButton(text="⬅ В главное меню", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_case_type_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура выбора типа ситуации"""
    buttons = [
        [InlineKeyboardButton(text="📄 Услуги", callback_data="case_services")],
        [InlineKeyboardButton(text="🏠 Недвижимость", callback_data="case_real_estate")],
        [InlineKeyboardButton(text="💰 Долг", callback_data="case_debt")],
        [InlineKeyboardButton(text="⚖️ Жалоба", callback_data="case_complaint")],
        [InlineKeyboardButton(text="❓ Другое", callback_data="case_general")],
        [InlineKeyboardButton(text="⬅ В главное меню", callback_data="main_menu")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ============================================================================
# Форматирование сообщений
# ============================================================================

def format_document_card(template: Dict) -> str:
    """Форматировать карточку документа"""
    return (
        f"📄 <b>{template['title']}</b>\n\n"
        f"📂 Категория: {template['category']} → {template['subcategory']}\n\n"
        f"📝 Описание:\n{template['description']}\n\n"
        f"🏷 Теги: {', '.join(template['tags'])}"
    )


def format_search_results(templates: List[Dict]) -> str:
    """Форматировать результаты поиска"""
    if not templates:
        return "❌ По вашему запросу ничего не найдено. Попробуйте изменить поисковый запрос."

    result = f"🔍 Найдено документов: {len(templates)}\n\n"
    for i, template in enumerate(templates[:10], 1):
        result += f"{i}. <b>{template['title']}</b>\n"
        result += f"   {template['description'][:80]}...\n\n"

    if len(templates) > 10:
        result += f"... и ещё {len(templates) - 10} документов"

    return result


# ============================================================================
# Обработчики команд
# ============================================================================

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    """Обработчик команды /start"""
    await state.clear()

    welcome_text = (
        f"👋 Добро пожаловать, {message.from_user.first_name}!\n\n"
        "Я бот для работы с юридическими документами.\n\n"
        "Выберите нужный режим работы:"
    )

    await message.answer(welcome_text, reply_markup=get_main_menu_keyboard())
    logger.info(f"Пользователь {message.from_user.id} запустил бота")


@router.message(Command("help"))
async def cmd_help(message: Message):
    """Обработчик команды /help"""
    help_text = (
        "ℹ️ <b>Справка по боту</b>\n\n"
        "📂 <b>Каталог документов</b>\n"
        "Просмотр документов по категориям и подкатегориям\n\n"
        "🔍 <b>Поиск по шаблонам</b>\n"
        "Поиск документов по названию, описанию или тегам\n\n"
        "🧩 <b>Подбор по ситуации</b>\n"
        "Интерактивный подбор документов на основе вашей ситуации\n\n"
        "⭐ <b>Избранное</b>\n"
        "Сохраненные вами документы для быстрого доступа\n\n"
        "Используйте /start для возврата в главное меню"
    )

    await message.answer(help_text, reply_markup=get_main_menu_keyboard())


# ============================================================================
# Обработчики главного меню
# ============================================================================

@router.callback_query(F.data == "main_menu")
async def show_main_menu(callback: CallbackQuery, state: FSMContext):
    """Показать главное меню"""
    await state.clear()

    text = "🏠 <b>Главное меню</b>\n\nВыберите нужный режим работы:"

    await callback.message.edit_text(text, reply_markup=get_main_menu_keyboard())
    await callback.answer()


# ============================================================================
# Обработчики режима "Каталог"
# ============================================================================

@router.callback_query(F.data == "catalog")
async def show_catalog(callback: CallbackQuery, state: FSMContext):
    """Показать каталог категорий"""
    await state.clear()

    text = "📂 <b>Каталог документов</b>\n\nВыберите категорию:"

    await callback.message.edit_text(text, reply_markup=get_categories_keyboard())
    await callback.answer()


@router.callback_query(F.data.startswith("cat_"))
async def show_subcategories(callback: CallbackQuery):
    """Показать подкатегории"""
    category = callback.data[4:]  # Убираем префикс "cat_"

    text = f"📂 <b>{category}</b>\n\nВыберите подкатегорию:"

    await callback.message.edit_text(
        text,
        reply_markup=get_subcategories_keyboard(category)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("subcat_"))
async def show_templates_in_subcategory(callback: CallbackQuery):
    """Показать документы в подкатегории"""
    parts = callback.data[7:].split("_", 1)  # Убираем "subcat_"
    if len(parts) < 2:
        await callback.answer("Ошибка: неверные данные")
        return

    category, subcategory = parts
    templates = get_templates_by_category(category, subcategory)

    if not templates:
        text = "❌ В этой подкатегории пока нет документов"
        await callback.message.edit_text(
            text,
            reply_markup=get_subcategories_keyboard(category)
        )
    else:
        text = f"📂 <b>{category}</b> → <b>{subcategory}</b>\n\nДоступные документы:"
        await callback.message.edit_text(
            text,
            reply_markup=get_templates_keyboard(templates)
        )

    await callback.answer()


@router.callback_query(F.data.startswith("doc_"))
async def show_document_card(callback: CallbackQuery):
    """Показать карточку документа"""
    template_id = callback.data[4:]  # Убираем "doc_"
    template = get_template_by_id(template_id)

    if not template:
        await callback.answer("Документ не найден", show_alert=True)
        return

    text = format_document_card(template)
    keyboard = get_document_card_keyboard(
        template_id,
        callback.from_user.id,
        back_to="catalog"
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


# ============================================================================
# Обработчики режима "Поиск"
# ============================================================================

@router.callback_query(F.data == "search")
async def start_search(callback: CallbackQuery, state: FSMContext):
    """Начать поиск"""
    text = (
        "🔍 <b>Поиск документов</b>\n\n"
        "Введите поисковый запрос (название, описание или тег):"
    )

    await state.set_state("waiting_for_search_query")
    await callback.message.edit_text(text)
    await callback.answer()


@router.message(StateFilter("waiting_for_search_query"))
async def process_search_query(message: Message, state: FSMContext):
    """Обработать поисковый запрос"""
    query = message.text.strip()

    if not query:
        await message.answer("Пожалуйста, введите поисковый запрос")
        return

    templates = search_templates(query)
    text = format_search_results(templates)

    await state.clear()

    if templates:
        keyboard = get_templates_keyboard(templates, prefix="search_doc")
        await message.answer(text, reply_markup=keyboard)
    else:
        await message.answer(text, reply_markup=get_main_menu_keyboard())


@router.callback_query(F.data.startswith("search_doc_"))
async def show_search_document(callback: CallbackQuery):
    """Показать документ из результатов поиска"""
    template_id = callback.data[11:]  # Убираем "search_doc_"
    template = get_template_by_id(template_id)

    if not template:
        await callback.answer("Документ не найден", show_alert=True)
        return

    text = format_document_card(template)
    keyboard = get_document_card_keyboard(
        template_id,
        callback.from_user.id,
        back_to="search"
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


# ============================================================================
# Обработчики режима "Подбор по ситуации"
# ============================================================================

@router.callback_query(F.data == "situation")
async def start_situation_wizard(callback: CallbackQuery, state: FSMContext):
    """Начать мастер подбора по ситуации"""
    text = (
        "🧩 <b>Подбор документов по ситуации</b>\n\n"
        "Ответьте на несколько вопросов, и я подберу подходящие документы.\n\n"
        "<b>Шаг 1 из 2:</b> Кто вы?"
    )

    await state.set_state(SituationStates.waiting_for_user_type)
    await callback.message.edit_text(text, reply_markup=get_user_type_keyboard())
    await callback.answer()


@router.callback_query(SituationStates.waiting_for_user_type, F.data.startswith("utype_"))
async def process_user_type(callback: CallbackQuery, state: FSMContext):
    """Обработать выбор типа пользователя"""
    user_type = callback.data[6:]  # Убираем "utype_"
    await state.update_data(user_type=user_type)

    user_type_text = "физическое лицо" if user_type == "personal" else "юридическое лицо"

    text = (
        f"✅ Вы выбрали: <b>{user_type_text}</b>\n\n"
        "<b>Шаг 2 из 2:</b> Что вам требуется?"
    )

    await state.set_state(SituationStates.waiting_for_case_type)
    await callback.message.edit_text(text, reply_markup=get_case_type_keyboard())
    await callback.answer()


@router.callback_query(SituationStates.waiting_for_case_type, F.data.startswith("case_"))
async def process_case_type(callback: CallbackQuery, state: FSMContext):
    """Обработать выбор типа ситуации"""
    case_type = callback.data[5:]  # Убираем "case_"
    data = await state.get_data()
    user_type = data.get('user_type')

    await state.clear()

    # Фильтрация документов
    templates = filter_templates_by_situation(user_type, case_type)

    case_names = {
        "services": "Услуги",
        "real_estate": "Недвижимость",
        "debt": "Долг",
        "complaint": "Жалоба",
        "general": "Другое"
    }

    case_name = case_names.get(case_type, case_type)

    if not templates:
        text = (
            f"❌ К сожалению, подходящих документов для ситуации "
            f"<b>{case_name}</b> не найдено.\n\n"
            "Попробуйте использовать поиск или каталог."
        )
        await callback.message.edit_text(text, reply_markup=get_main_menu_keyboard())
    else:
        text = (
            f"✅ Найдено документов: <b>{len(templates)}</b>\n\n"
            f"Подобранные документы для ситуации <b>{case_name}</b>:"
        )
        keyboard = get_templates_keyboard(templates, prefix="sit_doc")
        await callback.message.edit_text(text, reply_markup=keyboard)

    await callback.answer()


@router.callback_query(F.data.startswith("sit_doc_"))
async def show_situation_document(callback: CallbackQuery):
    """Показать документ из результатов подбора по ситуации"""
    template_id = callback.data[8:]  # Убираем "sit_doc_"
    template = get_template_by_id(template_id)

    if not template:
        await callback.answer("Документ не найден", show_alert=True)
        return

    text = format_document_card(template)
    keyboard = get_document_card_keyboard(
        template_id,
        callback.from_user.id,
        back_to="situation"
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


# ============================================================================
# Обработчики избранного
# ============================================================================

@router.callback_query(F.data == "favorites")
async def show_favorites(callback: CallbackQuery):
    """Показать избранное"""
    user_id = callback.from_user.id
    favorite_ids = get_user_favorites(user_id)

    if not favorite_ids:
        text = (
            "⭐ <b>Избранное</b>\n\n"
            "У вас пока нет избранных документов.\n\n"
            "Добавляйте документы в избранное для быстрого доступа к ним."
        )
        await callback.message.edit_text(text, reply_markup=get_main_menu_keyboard())
    else:
        templates = [get_template_by_id(tid) for tid in favorite_ids]
        templates = [t for t in templates if t is not None]  # Фильтруем None

        text = f"⭐ <b>Избранное</b>\n\nСохранено документов: {len(templates)}"
        keyboard = get_templates_keyboard(templates, prefix="fav_doc")
        await callback.message.edit_text(text, reply_markup=keyboard)

    await callback.answer()


@router.callback_query(F.data.startswith("fav_doc_"))
async def show_favorite_document(callback: CallbackQuery):
    """Показать документ из избранного"""
    template_id = callback.data[8:]  # Убираем "fav_doc_"
    template = get_template_by_id(template_id)

    if not template:
        await callback.answer("Документ не найден", show_alert=True)
        return

    text = format_document_card(template)
    keyboard = get_document_card_keyboard(
        template_id,
        callback.from_user.id,
        back_to="favorites"
    )

    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("fav_"))
async def add_to_favorites_handler(callback: CallbackQuery):
    """Добавить документ в избранное"""
    template_id = callback.data[4:]  # Убираем "fav_"
    user_id = callback.from_user.id

    success = add_to_favorites(user_id, template_id)

    if success:
        await callback.answer("⭐ Добавлено в избранное", show_alert=False)

        # Обновляем клавиатуру
        template = get_template_by_id(template_id)
        if template:
            text = format_document_card(template)
            keyboard = get_document_card_keyboard(template_id, user_id)
            await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        await callback.answer("Уже в избранном", show_alert=False)


@router.callback_query(F.data.startswith("unfav_"))
async def remove_from_favorites_handler(callback: CallbackQuery):
    """Удалить документ из избранного"""
    template_id = callback.data[6:]  # Убираем "unfav_"
    user_id = callback.from_user.id

    success = remove_from_favorites(user_id, template_id)

    if success:
        await callback.answer("❌ Удалено из избранного", show_alert=False)

        # Обновляем клавиатуру
        template = get_template_by_id(template_id)
        if template:
            text = format_document_card(template)
            keyboard = get_document_card_keyboard(template_id, user_id)
            await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        await callback.answer("Ошибка удаления", show_alert=True)


# ============================================================================
# Обработчик неизвестных сообщений
# ============================================================================

@router.message()
async def handle_unknown(message: Message, state: FSMContext):
    """Обработчик неизвестных сообщений"""
    current_state = await state.get_state()

    # Если мы не в состоянии поиска, показываем главное меню
    if current_state != "waiting_for_search_query":
        text = (
            "Используйте кнопки меню для навигации или команду /start "
            "для возврата в главное меню."
        )
        await message.answer(text, reply_markup=get_main_menu_keyboard())


# ============================================================================
# Главная функция
# ============================================================================

async def main():
    """Главная функция запуска бота"""
    # Инициализация базы данных
    init_db()

    # Регистрация роутера
    dp.include_router(router)

    logger.info("Бот запущен")

    # Запуск polling
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен")
