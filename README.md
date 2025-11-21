# 🤖 Telegram-бот с юридическими документами

Telegram-бот для предоставления шаблонов юридических документов с тремя режимами работы: каталог, поиск и подбор по ситуации.

## 📋 Возможности

- **📂 Каталог документов** - просмотр документов по категориям и подкатегориям
- **🔍 Поиск** - поиск по названию, описанию и тегам
- **🧩 Подбор по ситуации** - интерактивный диалог для подбора документов
- **⭐ Избранное** - сохранение документов для быстрого доступа

## 🚀 Установка

1. Клонируйте репозиторий:
```bash
git clone <repository-url>
cd lawyer_bot
```

2. Установите зависимости:
```bash
pip install -r requirements.txt
```

3. Создайте бота в Telegram через [@BotFather](https://t.me/BotFather) и получите токен

4. Добавьте токен в файл `.env`:
```
BOT_TOKEN=your_actual_bot_token_here
```

## ▶️ Запуск

```bash
python main.py
```

## 📁 Структура проекта

```
lawyer_bot/
├── main.py           # Основной файл бота
├── templates.json    # База документов
├── favorites.db      # SQLite база избранного (создается автоматически)
├── .env             # Токен бота
├── requirements.txt # Зависимости
└── README.md        # Документация
```

## 🛠 Технологии

- Python 3.10+
- aiogram 3.x
- SQLite
- python-dotenv

## 📝 Добавление документов

Документы хранятся в файле `templates.json`. Формат документа:

```json
{
  "id": "unique_id",
  "category": "Категория",
  "subcategory": "Подкатегория",
  "title": "Название документа",
  "description": "Описание документа",
  "tags": ["тег1", "тег2"],
  "file_url": "https://example.com/document.docx",
  "user_types": ["personal", "business"],
  "cases": ["services", "real_estate", "debt", "complaint", "general"]
}
```

## 📄 Лицензия

MIT
