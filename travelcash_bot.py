"""
Telegram-бот для управления финансами в путешествиях
"""
import os
import re
from typing import Optional
import telebot
from telebot import types
from dotenv import load_dotenv

from current_api import (
    convert_currency,
    get_exchange_rate,
    get_currency_for_country,
    check_currencies_available
)
from database import Database

# Загрузка переменных окружения
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    print("❌ Ошибка: BOT_TOKEN не найден в переменных окружения")
    print("Создайте файл .env и добавьте BOT_TOKEN=ваш_токен")
    exit(1)

bot = telebot.TeleBot(BOT_TOKEN)
db = Database()

# Состояния пользователей
user_states = {}


def get_main_menu_keyboard():
    """Создает главное меню с inline-кнопками (для callback-запросов)"""
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    keyboard.add(types.InlineKeyboardButton("➕ Создать новое путешествие", callback_data="new_trip"))
    keyboard.add(types.InlineKeyboardButton("✈️ Мои путешествия", callback_data="my_trips"))
    keyboard.add(types.InlineKeyboardButton("💰 Баланс", callback_data="balance"))
    keyboard.add(types.InlineKeyboardButton("📊 История расходов", callback_data="history"))
    keyboard.add(types.InlineKeyboardButton("💱 Изменить курс", callback_data="change_rate"))
    return keyboard


def get_reply_keyboard():
    """Создает reply-клавиатуру (постоянную клавиатуру) с двумя кнопками на строке"""
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    keyboard.add(
        types.KeyboardButton("➕ Создать путешествие"),
        types.KeyboardButton("✈️ Мои путешествия")
    )
    keyboard.add(
        types.KeyboardButton("💰 Баланс"),
        types.KeyboardButton("📊 История расходов")
    )
    keyboard.add(
        types.KeyboardButton("💸 Внести расход"),
        types.KeyboardButton("💱 Изменить курс")
    )
    return keyboard


def get_trips_keyboard(user_id: int):
    """Создает клавиатуру со списком путешествий"""
    trips = db.get_all_trips(user_id)
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    
    for trip in trips:
        active_mark = "✅ " if trip["is_active"] else ""
        text = f"{active_mark}{trip['from_country']} → {trip['to_country']}"
        keyboard.add(types.InlineKeyboardButton(
            text, callback_data=f"switch_trip_{trip['id']}"
        ))
    
    keyboard.add(types.InlineKeyboardButton("🗑️ Удалить путешествие", callback_data="delete_trip"))
    return keyboard


def get_delete_trips_keyboard(user_id: int):
    """Создает клавиатуру со списком путешествий для удаления"""
    trips = db.get_all_trips(user_id)
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    
    for trip in trips:
        text = f"{trip['from_country']} → {trip['to_country']}"
        keyboard.add(types.InlineKeyboardButton(
            text, callback_data=f"confirm_delete_{trip['id']}"
        ))
    
    keyboard.add(types.InlineKeyboardButton("❌ Отмена", callback_data="cancel_delete"))
    return keyboard


def get_yes_no_keyboard(callback_data_yes: str, callback_data_no: str):
    """Создает клавиатуру с кнопками Да/Нет"""
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton("✅ Да", callback_data=callback_data_yes),
        types.InlineKeyboardButton("❌ Нет", callback_data=callback_data_no)
    )
    return keyboard


def get_edit_expense_keyboard(expense_id: int):
    """Создает клавиатуру с кнопкой редактирования расхода"""
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    keyboard.add(types.InlineKeyboardButton(
        "✏️ Внести изменения", callback_data=f"edit_expense_{expense_id}"
    ))
    return keyboard


def format_balance_message(trip: dict) -> str:
    """Форматирует сообщение с балансом"""
    balance_to = trip["balance_to"]
    balance_from = trip["balance_from"]
    to_currency = trip["to_currency"]
    from_currency = trip["from_currency"]
    
    # Форматируем числа с разделителями тысяч
    balance_to_str = f"{balance_to:,.2f}".replace(",", " ").replace(".", ",")
    balance_from_str = f"{balance_from:,.2f}".replace(",", " ").replace(".", ",")
    
    return f"💰 <b>Баланс путешествия</b>\n\n" \
           f"📍 {trip['from_country']} → {trip['to_country']}\n\n" \
           f"💵 Остаток: {balance_to_str} {to_currency} = {balance_from_str} {from_currency}"


@bot.message_handler(commands=['start'])
def start_command(message):
    """Обработчик команды /start"""
    user_id = message.from_user.id
    
    welcome_text = (
        "👋 <b>Добро пожаловать в TravelCash Bot!</b>\n\n"
        "Я помогу вам управлять финансами в путешествиях:\n\n"
        "• 👛 Создавайте кошельки для разных стран.\n\n"
        "• 💱 Конвертируйте валюты по актуальному курсу.\n\n"
        "• 💵 Отслеживайте расходы по категориям и контролируйте остатки в двух валютах.\n\n\n"
        "🔽 Выберите действие в меню ниже:"
    )
    
    bot.send_message(
        message.chat.id,
        welcome_text,
        reply_markup=get_reply_keyboard(),
        parse_mode="HTML"
    )
    
    # Сбрасываем состояние пользователя
    if user_id in user_states:
        del user_states[user_id]


@bot.message_handler(commands=['newtrip'])
def new_trip_command(message):
    """Обработчик команды /newtrip"""
    user_id = message.from_user.id
    user_states[user_id] = {"state": "waiting_from_country"}
    
    bot.send_message(
        message.chat.id,
        "✈️ <b>Создание нового путешествия</b>\n\n"
        "Введите страну отправления:",
        parse_mode="HTML"
    )


@bot.message_handler(commands=['switch'])
def switch_command(message):
    """Обработчик команды /switch"""
    user_id = message.from_user.id
    trips = db.get_all_trips(user_id)
    
    if not trips:
        bot.send_message(
            message.chat.id,
            "❌ У вас пока нет путешествий.\n"
            "Создайте новое путешествие через меню.",
            reply_markup=get_reply_keyboard()
        )
        return
    
    bot.send_message(
        message.chat.id,
        "✈️ <b>Выберите путешествие:</b>",
        reply_markup=get_trips_keyboard(user_id),
        parse_mode="HTML"
    )


@bot.message_handler(commands=['balance'])
def balance_command(message):
    """Обработчик команды /balance"""
    user_id = message.from_user.id
    trip = db.get_active_trip(user_id)
    
    if not trip:
        bot.send_message(
            message.chat.id,
            "❌ У вас нет активного путешествия.\n"
            "Создайте новое или выберите существующее.",
            reply_markup=get_reply_keyboard()
        )
        return
    
    bot.send_message(
        message.chat.id,
        format_balance_message(trip),
        parse_mode="HTML"
    )


@bot.message_handler(commands=['history'])
def history_command(message):
    """Обработчик команды /history"""
    user_id = message.from_user.id
    trip = db.get_active_trip(user_id)
    
    if not trip:
        bot.send_message(
            message.chat.id,
            "❌ У вас нет активного путешествия.\n"
            "Создайте новое или выберите существующее.",
            reply_markup=get_reply_keyboard()
        )
        return
    
    expenses = db.get_expenses(trip["id"], user_id)
    
    if not expenses:
        bot.send_message(
            message.chat.id,
            "📊 <b>История расходов</b>\n\n"
            "Пока нет записей о расходах.",
            parse_mode="HTML"
        )
        return
    
    text = f"📊 <b>История расходов</b>\n\n"
    text += f"📍 {trip['from_country']} → {trip['to_country']}\n\n"
    
    for expense in expenses[:20]:  # Показываем последние 20 расходов
        amount_to = f"{expense['amount_to']:,.2f}".replace(",", " ").replace(".", ",")
        amount_from = f"{expense['amount_from']:,.2f}".replace(",", " ").replace(".", ",")
        date = expense['created_at'].split()[0] if expense['created_at'] else ""
        text += f"• {amount_to} {trip['to_currency']} = {amount_from} {trip['from_currency']} ({date})\n"
    
    bot.send_message(message.chat.id, text, parse_mode="HTML")


@bot.message_handler(commands=['setrate'])
def set_rate_command(message):
    """Обработчик команды /setrate"""
    user_id = message.from_user.id
    trip = db.get_active_trip(user_id)
    
    if not trip:
        bot.send_message(
            message.chat.id,
            "❌ У вас нет активного путешествия.\n"
            "Создайте новое или выберите существующее.",
            reply_markup=get_reply_keyboard()
        )
        return
    
    user_states[user_id] = {
        "state": "waiting_custom_rate",
        "trip_id": trip["id"]
    }


@bot.message_handler(commands=['category'])
def category_command(message):
    """Обработчик команды /category для переименования категорий"""
    user_id = message.from_user.id
    categories = db.get_categories(user_id)
    
    if not categories:
        bot.send_message(
            message.chat.id,
            "❌ У вас пока нет категорий.\nСоздайте категорию при добавлении расхода.",
            reply_markup=get_reply_keyboard()
        )
        return
    
    # Создаем клавиатуру с категориями для переименования
    keyboard = types.InlineKeyboardMarkup()
    # Добавляем кнопки категорий по 2 в ряду
    for i in range(0, len(categories), 2):
        if i + 1 < len(categories):
            # Две кнопки в ряду
            keyboard.add(
                types.InlineKeyboardButton(
                    f"📂 {categories[i]}", callback_data=f"rename_cat_|{categories[i]}"
                ),
                types.InlineKeyboardButton(
                    f"📂 {categories[i+1]}", callback_data=f"rename_cat_|{categories[i+1]}"
                )
            )
        else:
            # Одна кнопка в последнем ряду (если нечетное количество)
            keyboard.add(types.InlineKeyboardButton(
                f"📂 {categories[i]}", callback_data=f"rename_cat_|{categories[i]}"
            ))
    
    bot.send_message(
        message.chat.id,
        "📂 <b>Переименование категорий</b>\n\nВыберите категорию для переименования:",
        reply_markup=keyboard,
        parse_mode="HTML"
    )


@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    """Обработчик всех callback-запросов"""
    user_id = call.from_user.id
    data = call.data
    
    if data == "main_menu":
        bot.edit_message_text(
            "👋 <b>Главное меню</b>\n\nИспользуйте кнопки внизу для навигации.",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data == "new_trip":
        user_states[user_id] = {"state": "waiting_from_country"}
        bot.edit_message_text(
            "✈️ <b>Создание нового путешествия</b>\n\nВведите страну отправления:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data == "my_trips":
        trips = db.get_all_trips(user_id)
        if not trips:
            bot.edit_message_text(
                "❌ У вас пока нет путешествий.\nСоздайте новое путешествие.",
                call.message.chat.id,
                call.message.message_id
            )
        else:
            bot.edit_message_text(
                "✈️ <b>Мои путешествия</b>\n\nВыберите путешествие:",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_trips_keyboard(user_id),
                parse_mode="HTML"
            )
    
    elif data == "balance":
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.edit_message_text(
                "❌ У вас нет активного путешествия.\nСоздайте новое или выберите существующее.",
                call.message.chat.id,
                call.message.message_id
            )
        else:
            bot.edit_message_text(
                format_balance_message(trip),
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
    
    elif data == "history":
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.edit_message_text(
                "❌ У вас нет активного путешествия.\nСоздайте новое или выберите существующее.",
                call.message.chat.id,
                call.message.message_id,
            )
            return
        
        # Показываем inline-клавиатуру с выбором способа просмотра
        keyboard = types.InlineKeyboardMarkup(row_width=1)
        keyboard.add(types.InlineKeyboardButton("📋 Вывести список", callback_data="expenses_list"))
        keyboard.add(types.InlineKeyboardButton("📂 По категориям", callback_data="expenses_by_category"))
        
        bot.edit_message_text(
            "📊 <b>История расходов</b>\n\nВыберите способ просмотра:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    
    elif data == "change_rate":
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.edit_message_text(
                "❌ У вас нет активного путешествия.\nСоздайте новое или выберите существующее.",
                call.message.chat.id,
                call.message.message_id
            )
            return
        
        user_states[user_id] = {
            "state": "waiting_custom_rate",
            "trip_id": trip["id"]
        }
        
        current_rate = trip["exchange_rate"]
        bot.edit_message_text(
            f"💱 <b>Изменение курса обмена</b>\n\n"
            f"Текущий курс: 1 {trip['to_currency']} = {current_rate:.4f} {trip['from_currency']}\n\n"
            f"Введите новый курс обмена (например, {current_rate:.4f}):",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data.startswith("switch_trip_"):
        trip_id = int(data.split("_")[2])
        if db.switch_trip(user_id, trip_id):
            trip = db.get_active_trip(user_id)
            bot.answer_callback_query(call.id, "✅ Путешествие активировано")
            bot.edit_message_text(
                f"✅ <b>Активное путешествие изменено</b>\n\n{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
        else:
            bot.answer_callback_query(call.id, "❌ Ошибка при переключении")
    
    elif data == "delete_trip":
        trips = db.get_all_trips(user_id)
        if not trips:
            bot.answer_callback_query(call.id, "❌ Нет путешествий для удаления")
            bot.edit_message_text(
                "❌ У вас нет путешествий для удаления.",
                call.message.chat.id,
                call.message.message_id
            )
        else:
            bot.edit_message_text(
                "🗑️ <b>Удаление путешествия</b>\n\nВыберите путешествие для удаления:",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_delete_trips_keyboard(user_id),
                parse_mode="HTML"
            )
    
    elif data.startswith("confirm_delete_"):
        trip_id = int(data.split("_")[2])
        # Получаем информацию о путешествии перед удалением
        trips = db.get_all_trips(user_id)
        trip_to_delete = None
        for trip in trips:
            if trip["id"] == trip_id:
                trip_to_delete = trip
                break
        
        if trip_to_delete:
            if db.delete_trip(trip_id, user_id):
                bot.answer_callback_query(call.id, "✅ Путешествие удалено")
                bot.edit_message_text(
                    f"✅ <b>Путешествие удалено</b>\n\n"
                    f"📍 {trip_to_delete['from_country']} → {trip_to_delete['to_country']}\n"
                    f"Все расходы также удалены.",
                    call.message.chat.id,
                    call.message.message_id,
                    parse_mode="HTML"
                )
            else:
                bot.answer_callback_query(call.id, "❌ Ошибка при удалении")
                bot.edit_message_text(
                    "❌ Ошибка при удалении путешествия. Попробуйте еще раз.",
                    call.message.chat.id,
                    call.message.message_id
                )
        else:
            bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
    
    elif data == "cancel_delete":
        trips = db.get_all_trips(user_id)
        if trips:
            bot.edit_message_text(
                "✈️ <b>Мои путешествия</b>\n\nВыберите путешествие:",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_trips_keyboard(user_id),
                parse_mode="HTML"
            )
        else:
            bot.edit_message_text(
                "❌ У вас пока нет путешествий.\nСоздайте новое путешествие.",
                call.message.chat.id,
                call.message.message_id
            )
    
    elif data.startswith("expense_yes_"):
        # Подтверждение расхода
        parts = data.split("_")
        amount_to = float(parts[2])
        amount_from = float(parts[3])
        
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.answer_callback_query(call.id, "❌ Нет активного путешествия")
            return
        
        expense_id = db.add_expense(trip["id"], user_id, amount_to, amount_from, None)
        if expense_id:
            bot.answer_callback_query(call.id, "✅ Расход учтен")
            # Обновляем данные о путешествии после изменения баланса
            trip = db.get_active_trip(user_id)
            bot.edit_message_text(
                f"✅ <b>Расход учтен</b>\n\n{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_edit_expense_keyboard(expense_id),
                parse_mode="HTML"
            )
        else:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств")
            bot.edit_message_text(
                "❌ <b>Ошибка</b>\n\nНедостаточно средств на балансе.",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
    
    elif data.startswith("expense_no_"):
        bot.answer_callback_query(call.id, "❌ Расход отменен")
        bot.delete_message(call.message.chat.id, call.message.message_id)
    
    elif data.startswith("expense_category_"):
        # Выбор существующей категории
        category = data.replace("expense_category_", "")
        user_id = call.from_user.id
        
        if user_id not in user_states or "expense_amount_to" not in user_states[user_id]:
            bot.answer_callback_query(call.id, "❌ Ошибка данных")
            return
        
        trip_id = user_states[user_id]["trip_id"]
        amount_to = user_states[user_id]["expense_amount_to"]
        amount_from = user_states[user_id]["expense_amount_from"]
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != trip_id:
            bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
            return
        
        expense_id = db.add_expense(trip_id, user_id, amount_to, amount_from, category)
        if expense_id:
            bot.answer_callback_query(call.id, "✅ Расход учтен")
            trip = db.get_active_trip(user_id)
            category_text = f"Категория: {category}\n\n" if category else ""
            bot.edit_message_text(
                f"✅ <b>Расход учтен</b>\n\n"
                f"{category_text}"
                f"{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_edit_expense_keyboard(expense_id),
                parse_mode="HTML"
            )
            del user_states[user_id]
        else:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств")
            bot.edit_message_text(
                "❌ <b>Ошибка</b>\n\nНедостаточно средств на балансе.",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
            del user_states[user_id]
    
    elif data == "expense_new_category":
        # Создание новой категории
        user_id = call.from_user.id
        # Инициализируем состояние, если его нет, и сохраняем данные о расходе
        if user_id not in user_states:
            user_states[user_id] = {}
        # Сохраняем данные о расходе, если они есть в текущем состоянии
        if "expense_amount_to" in user_states.get(user_id, {}):
            # Данные уже есть, просто меняем состояние
            user_states[user_id]["state"] = "waiting_expense_category_name"
        else:
            # Данных нет, возможно состояние было потеряно
            bot.answer_callback_query(call.id, "❌ Ошибка: данные о расходе не найдены")
            return
        bot.edit_message_text(
            "➕ <b>Создание новой категории</b>\n\nВведите название категории:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data == "expense_no_category":
        # Расход без категории
        user_id = call.from_user.id
        
        if user_id not in user_states or "expense_amount_to" not in user_states[user_id]:
            bot.answer_callback_query(call.id, "❌ Ошибка данных")
            return
        
        trip_id = user_states[user_id]["trip_id"]
        amount_to = user_states[user_id]["expense_amount_to"]
        amount_from = user_states[user_id]["expense_amount_from"]
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != trip_id:
            bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
            return
        
        expense_id = db.add_expense(trip_id, user_id, amount_to, amount_from, None)
        if expense_id:
            bot.answer_callback_query(call.id, "✅ Расход учтен")
            trip = db.get_active_trip(user_id)
            bot.edit_message_text(
                f"✅ <b>Расход учтен</b>\n\n{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_edit_expense_keyboard(expense_id),
                parse_mode="HTML"
            )
            del user_states[user_id]
        else:
            bot.answer_callback_query(call.id, "❌ Недостаточно средств")
            bot.edit_message_text(
                "❌ <b>Ошибка</b>\n\nНедостаточно средств на балансе.",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
            del user_states[user_id]
    
    elif data == "expenses_list":
        # Показать список всех расходов
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.answer_callback_query(call.id, "❌ Нет активного путешествия")
            return
        
        expenses = db.get_expenses(trip["id"], user_id)
        if not expenses:
            bot.edit_message_text(
                "📊 <b>История расходов</b>\n\nПока нет записей о расходах.",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
        else:
            text = f"📊 <b>История расходов</b>\n\n"
            text += f"📍 {trip['from_country']} → {trip['to_country']}\n\n"
            for expense in expenses[:20]:
                amount_to = f"{expense['amount_to']:,.2f}".replace(",", " ").replace(".", ",")
                amount_from = f"{expense['amount_from']:,.2f}".replace(",", " ").replace(".", ",")
                date = expense['created_at'].split()[0] if expense['created_at'] else ""
                category = expense.get('category', '')
                category_text = f" [{category}]" if category else ""
                text += f"• {amount_to} {trip['to_currency']} = {amount_from} {trip['from_currency']}{category_text} ({date})\n"
            bot.edit_message_text(
                text,
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
    
    elif data == "expenses_by_category":
        # Показать список категорий
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.answer_callback_query(call.id, "❌ Нет активного путешествия")
            return
        
        categories = db.get_categories(user_id)
        if not categories:
            bot.edit_message_text(
                "📂 <b>Расходы по категориям</b>\n\nПока нет категорий.",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
        else:
            keyboard = types.InlineKeyboardMarkup()
            # Добавляем кнопки категорий по 2 в ряду
            for i in range(0, len(categories), 2):
                if i + 1 < len(categories):
                    # Две кнопки в ряду
                    keyboard.add(
                        types.InlineKeyboardButton(
                            f"📂 {categories[i]}", callback_data=f"category_{categories[i]}"
                        ),
                        types.InlineKeyboardButton(
                            f"📂 {categories[i+1]}", callback_data=f"category_{categories[i+1]}"
                        )
                    )
                else:
                    # Одна кнопка в последнем ряду (если нечетное количество)
                    keyboard.add(types.InlineKeyboardButton(
                        f"📂 {categories[i]}", callback_data=f"category_{categories[i]}"
                    ))
            # Кнопка сводки в отдельном ряду
            keyboard.add(types.InlineKeyboardButton(
                "📊 Сводка по категориям", callback_data="expenses_summary_by_category"
            ))
            
            bot.edit_message_text(
                "📂 <b>Расходы по категориям</b>\n\nВыберите категорию:",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    
    elif data.startswith("category_"):
        # Показать расходы по выбранной категории
        category = data.replace("category_", "")
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.answer_callback_query(call.id, "❌ Нет активного путешествия")
            return
        
        expenses = db.get_expenses(trip["id"], user_id, category=category)
        if not expenses:
            # Создаем клавиатуру с кнопкой "Назад"
            keyboard = types.InlineKeyboardMarkup(row_width=1)
            keyboard.add(types.InlineKeyboardButton(
                "◀️ Назад к категориям", callback_data="expenses_by_category"
            ))
            bot.edit_message_text(
                f"📂 <b>Категория: {category}</b>\n\nПока нет расходов в этой категории.",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        else:
            text = f"📂 <b>Категория: {category}</b>\n\n"
            text += f"📍 {trip['from_country']} → {trip['to_country']}\n\n"
            total_to = 0
            total_from = 0
            for expense in expenses:
                amount_to = expense['amount_to']
                amount_from = expense['amount_from']
                total_to += amount_to
                total_from += amount_from
                amount_to_str = f"{amount_to:,.2f}".replace(",", " ").replace(".", ",")
                amount_from_str = f"{amount_from:,.2f}".replace(",", " ").replace(".", ",")
                date = expense['created_at'].split()[0] if expense['created_at'] else ""
                text += f"• {amount_to_str} {trip['to_currency']} = {amount_from_str} {trip['from_currency']} ({date})\n"
            
            total_to_str = f"{total_to:,.2f}".replace(",", " ").replace(".", ",")
            total_from_str = f"{total_from:,.2f}".replace(",", " ").replace(".", ",")
            text += f"\n<b>Итого:</b> {total_to_str} {trip['to_currency']} = {total_from_str} {trip['from_currency']}"
            
            # Создаем клавиатуру с кнопкой "Назад"
            keyboard = types.InlineKeyboardMarkup(row_width=1)
            keyboard.add(types.InlineKeyboardButton(
                "◀️ Назад к категориям", callback_data="expenses_by_category"
            ))
            
            bot.edit_message_text(
                text,
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    
    elif data == "expenses_summary_by_category":
        # Показать сводку расходов по категориям
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.answer_callback_query(call.id, "❌ Нет активного путешествия")
            return
        
        summary = db.get_expenses_summary_by_category(trip["id"], user_id)
        if not summary:
            bot.edit_message_text(
                "📊 <b>Сводка по категориям</b>\n\nПока нет расходов с категориями.",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
        else:
            text = f"📊 <b>Сводка расходов по категориям</b>\n\n"
            text += f"📍 {trip['from_country']} → {trip['to_country']}\n\n"
            
            total_to_all = 0
            total_from_all = 0
            
            for item in summary:
                category = item["category"]
                total_to = item["total_to"]
                total_from = item["total_from"]
                count = item["count"]
                
                total_to_all += total_to
                total_from_all += total_from
                
                total_to_str = f"{total_to:,.2f}".replace(",", " ").replace(".", ",")
                total_from_str = f"{total_from:,.2f}".replace(",", " ").replace(".", ",")
                
                text += f"📂 <b>{category}</b> ({count} шт.)\n"
                text += f"   {total_to_str} {trip['to_currency']} = {total_from_str} {trip['from_currency']}\n\n"
            
            total_to_all_str = f"{total_to_all:,.2f}".replace(",", " ").replace(".", ",")
            total_from_all_str = f"{total_from_all:,.2f}".replace(",", " ").replace(".", ",")
            
            text += f"<b>Итого по всем категориям:</b>\n"
            text += f"{total_to_all_str} {trip['to_currency']} = {total_from_all_str} {trip['from_currency']}"
            
            # Добавляем кнопку "Назад" для возврата к списку категорий
            keyboard = types.InlineKeyboardMarkup(row_width=1)
            keyboard.add(types.InlineKeyboardButton(
                "◀️ Назад к категориям", callback_data="expenses_by_category"
            ))
            
            bot.edit_message_text(
                text,
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    
    elif data.startswith("rate_yes_"):
        # Подтверждение курса при создании путешествия
        trip_data = user_states.get(user_id, {}).get("trip_data")
        
        if not trip_data:
            bot.answer_callback_query(call.id, "❌ Ошибка данных")
            return
        
        # Создаем путешествие с курсом из API
        trip_id = db.create_trip(
            user_id,
            trip_data["from_country"],
            trip_data["to_country"],
            trip_data["from_currency"],
            trip_data["to_currency"],
            trip_data["exchange_rate"],
            trip_data["initial_balance_from"],
            trip_data["initial_balance_to"]
        )
        
        if trip_id:
            bot.answer_callback_query(call.id, "✅ Путешествие создано")
            trip = db.get_active_trip(user_id)
            bot.edit_message_text(
                f"✅ <b>Путешествие создано!</b>\n\n{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
            del user_states[user_id]
        else:
            bot.answer_callback_query(call.id, "❌ Ошибка при создании")
    
    elif data.startswith("rate_no_"):
        # Пользователь хочет ввести курс вручную
        user_states[user_id]["state"] = "waiting_custom_rate_new_trip"
        trip_data = user_states.get(user_id, {}).get("trip_data", {})
        to_currency = trip_data.get("to_currency", "")
        from_currency = trip_data.get("from_currency", "")
        current_rate = trip_data.get("exchange_rate", 1.0)
        
        bot.edit_message_text(
            f"💱 <b>Введите курс обмена вручную</b>\n\n"
            f"Формат: 1 {to_currency} = X {from_currency}\n"
            f"Введите только число (например, {current_rate:.4f}):",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data.startswith("edit_expense_amount_"):
        # Редактирование суммы расхода
        expense_id = int(data.split("_")[3])
        expense = db.get_expense(expense_id, user_id)
        
        if not expense:
            bot.answer_callback_query(call.id, "❌ Расход не найден")
            return
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != expense["trip_id"]:
            bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
            return
        
        # Сохраняем данные для редактирования
        if user_id not in user_states:
            user_states[user_id] = {}
        user_states[user_id]["state"] = "waiting_edit_expense_amount"
        user_states[user_id]["edit_expense_id"] = expense_id
        user_states[user_id]["edit_expense_category"] = expense.get("category")
        
        current_amount = expense["amount_to"]
        current_amount_str = f"{current_amount:,.2f}".replace(",", " ").replace(".", ",")
        
        bot.edit_message_text(
            f"💰 <b>Изменение суммы расхода</b>\n\n"
            f"Текущая сумма: {current_amount_str} {trip['to_currency']}\n\n"
            f"Введите новую сумму в валюте назначения ({trip['to_currency']}):",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data.startswith("edit_expense_category_"):
        # Редактирование категории расхода
        expense_id = int(data.split("_")[3])
        expense = db.get_expense(expense_id, user_id)
        
        if not expense:
            bot.answer_callback_query(call.id, "❌ Расход не найден")
            return
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != expense["trip_id"]:
            bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
            return
        
        # Сохраняем данные для редактирования
        if user_id not in user_states:
            user_states[user_id] = {}
        user_states[user_id]["edit_expense_id"] = expense_id
        user_states[user_id]["edit_expense_amount_to"] = expense["amount_to"]
        user_states[user_id]["edit_expense_amount_from"] = expense["amount_from"]
        
        # Получаем список категорий
        categories = db.get_categories(user_id)
        
        # Создаем клавиатуру с категориями
        keyboard = types.InlineKeyboardMarkup()
        # Добавляем кнопки категорий по 2 в ряду
        for i in range(0, len(categories), 2):
            if i + 1 < len(categories):
                # Две кнопки в ряду
                keyboard.add(
                    types.InlineKeyboardButton(
                        f"📂 {categories[i]}", callback_data=f"edit_cat_sel_{expense_id}|{categories[i]}"
                    ),
                    types.InlineKeyboardButton(
                        f"📂 {categories[i+1]}", callback_data=f"edit_cat_sel_{expense_id}|{categories[i+1]}"
                    )
                )
            else:
                # Одна кнопка в последнем ряду (если нечетное количество)
                keyboard.add(types.InlineKeyboardButton(
                    f"📂 {categories[i]}", callback_data=f"edit_cat_sel_{expense_id}|{categories[i]}"
                ))
        # Кнопки "Создать новую категорию", "Без категории" и "Отмена" в отдельных рядах
        keyboard.add(types.InlineKeyboardButton(
            "➕ Создать новую категорию", callback_data=f"edit_category_new_{expense_id}"
        ))
        keyboard.add(types.InlineKeyboardButton(
            "❌ Без категории", callback_data=f"edit_category_none_{expense_id}"
        ))
        keyboard.add(types.InlineKeyboardButton(
            "❌ Отмена", callback_data="cancel_edit_expense"
        ))
        
        current_category = expense.get("category", "Без категории")
        bot.edit_message_text(
            f"📂 <b>Изменение категории</b>\n\n"
            f"Текущая категория: {current_category}\n\n"
            f"Выберите новую категорию:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    
    elif data == "cancel_edit_expense":
        # Отмена редактирования
        trip = db.get_active_trip(user_id)
        if trip:
            bot.edit_message_text(
                f"✅ <b>Баланс путешествия</b>\n\n{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                parse_mode="HTML"
            )
        else:
            bot.delete_message(call.message.chat.id, call.message.message_id)
    
    elif data.startswith("edit_cat_sel_"):
        # Выбор категории для редактирования
        # Формат: edit_cat_sel_{expense_id}|{category}
        try:
            # Убираем префикс и разделяем по |
            data_part = data.replace("edit_cat_sel_", "")
            parts = data_part.split("|", 1)
            if len(parts) != 2:
                bot.answer_callback_query(call.id, "❌ Ошибка формата")
                return
            expense_id = int(parts[0])
            category = parts[1]
        except (ValueError, IndexError):
            bot.answer_callback_query(call.id, "❌ Ошибка формата")
            return
        
        expense = db.get_expense(expense_id, user_id)
        if not expense:
            bot.answer_callback_query(call.id, "❌ Расход не найден")
            return
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != expense["trip_id"]:
            bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
            return
        
        # Обновляем только категорию
        if db.update_expense(expense_id, user_id, expense["amount_to"], 
                            expense["amount_from"], category):
            bot.answer_callback_query(call.id, "✅ Категория изменена")
            trip = db.get_active_trip(user_id)
            category_text = f"Категория: {category}\n\n" if category else ""
            bot.edit_message_text(
                f"✅ <b>Расход обновлен</b>\n\n"
                f"{category_text}"
                f"{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_edit_expense_keyboard(expense_id),
                parse_mode="HTML"
            )
        else:
            bot.answer_callback_query(call.id, "❌ Ошибка при обновлении")
    
    elif data.startswith("edit_category_new_"):
        # Создание новой категории для редактирования
        expense_id = int(data.split("_")[3])
        if user_id not in user_states:
            user_states[user_id] = {}
        user_states[user_id]["state"] = "waiting_edit_category_name"
        user_states[user_id]["edit_expense_id"] = expense_id
        bot.edit_message_text(
            "➕ <b>Создание новой категории</b>\n\nВведите название категории:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data.startswith("edit_category_none_"):
        # Удаление категории
        expense_id = int(data.split("_")[3])
        expense = db.get_expense(expense_id, user_id)
        if not expense:
            bot.answer_callback_query(call.id, "❌ Расход не найден")
            return
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != expense["trip_id"]:
            bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
            return
        
        # Обновляем, убирая категорию
        if db.update_expense(expense_id, user_id, expense["amount_to"], 
                            expense["amount_from"], None):
            bot.answer_callback_query(call.id, "✅ Категория удалена")
            trip = db.get_active_trip(user_id)
            bot.edit_message_text(
                f"✅ <b>Расход обновлен</b>\n\n{format_balance_message(trip)}",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=get_edit_expense_keyboard(expense_id),
                parse_mode="HTML"
            )
        else:
            bot.answer_callback_query(call.id, "❌ Ошибка при обновлении")
    
    elif data.startswith("rename_cat_"):
        # Переименование категории
        # Формат: rename_cat_|{category} (используем | для избежания проблем с подчеркиваниями)
        try:
            data_part = data.replace("rename_cat_", "")
            if "|" in data_part:
                old_category = data_part.split("|", 1)[1]
            else:
                # Обратная совместимость со старым форматом
                old_category = data_part
        except (ValueError, IndexError):
            bot.answer_callback_query(call.id, "❌ Ошибка формата")
            return
        
        user_id = call.from_user.id
        
        # Сохраняем старую категорию для переименования
        if user_id not in user_states:
            user_states[user_id] = {}
        user_states[user_id]["state"] = "waiting_rename_category"
        user_states[user_id]["old_category"] = old_category
        
        bot.edit_message_text(
            f"✏️ <b>Переименование категории</b>\n\n"
            f"Текущее название: <b>{old_category}</b>\n\n"
            f"Введите новое название категории:",
            call.message.chat.id,
            call.message.message_id,
            parse_mode="HTML"
        )
    
    elif data.startswith("edit_expense_"):
        # Редактирование расхода (общий обработчик, должен быть после специфичных)
        # Проверяем, что это именно edit_expense_{id}, а не edit_expense_amount_ или edit_expense_category_
        parts = data.split("_")
        if len(parts) == 3 and parts[2].isdigit():
            expense_id = int(parts[2])
            expense = db.get_expense(expense_id, user_id)
            
            if not expense:
                bot.answer_callback_query(call.id, "❌ Расход не найден")
                return
            
            trip = db.get_active_trip(user_id)
            if not trip or trip["id"] != expense["trip_id"]:
                bot.answer_callback_query(call.id, "❌ Путешествие не найдено")
                return
            
            # Создаем клавиатуру для редактирования
            keyboard = types.InlineKeyboardMarkup(row_width=1)
            keyboard.add(types.InlineKeyboardButton(
                "💰 Изменить сумму", callback_data=f"edit_expense_amount_{expense_id}"
            ))
            keyboard.add(types.InlineKeyboardButton(
                "📂 Изменить категорию", callback_data=f"edit_expense_category_{expense_id}"
            ))
            keyboard.add(types.InlineKeyboardButton(
                "❌ Отмена", callback_data="cancel_edit_expense"
            ))
            
            amount_to_str = f"{expense['amount_to']:,.2f}".replace(",", " ").replace(".", ",")
            amount_from_str = f"{expense['amount_from']:,.2f}".replace(",", " ").replace(".", ",")
            category_text = f"\nКатегория: {expense.get('category', 'Без категории')}" if expense.get('category') else "\nКатегория: Без категории"
            
            bot.edit_message_text(
                f"✏️ <b>Редактирование расхода</b>\n\n"
                f"Текущая сумма: {amount_to_str} {trip['to_currency']} = {amount_from_str} {trip['from_currency']}"
                f"{category_text}\n\n"
                f"Что хотите изменить?",
                call.message.chat.id,
                call.message.message_id,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    
    bot.answer_callback_query(call.id)


@bot.message_handler(func=lambda message: message.text in [
    "➕ Создать путешествие",
    "✈️ Мои путешествия",
    "💰 Баланс",
    "📊 История расходов",
    "💸 Внести расход",
    "💱 Изменить курс"
])
def handle_reply_buttons(message):
    """Обработчик нажатий на кнопки reply-клавиатуры"""
    user_id = message.from_user.id
    text = message.text
    
    if text == "➕ Создать путешествие":
        user_states[user_id] = {"state": "waiting_from_country"}
        bot.send_message(
            message.chat.id,
            "✈️ <b>Создание нового путешествия</b>\n\nВведите страну отправления:",
            parse_mode="HTML"
        )
    
    elif text == "✈️ Мои путешествия":
        trips = db.get_all_trips(user_id)
        if not trips:
            bot.send_message(
                message.chat.id,
                "❌ У вас пока нет путешествий.\nСоздайте новое путешествие.",
                reply_markup=get_reply_keyboard()
            )
        else:
            bot.send_message(
                message.chat.id,
                "✈️ <b>Мои путешествия</b>\n\nВыберите путешествие:",
                reply_markup=get_trips_keyboard(user_id),
                parse_mode="HTML"
            )
    
    elif text == "💰 Баланс":
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.send_message(
                message.chat.id,
                "❌ У вас нет активного путешествия.\nСоздайте новое или выберите существующее.",
                reply_markup=get_reply_keyboard()
            )
        else:
            bot.send_message(
                message.chat.id,
                format_balance_message(trip),
                parse_mode="HTML"
            )
    
    elif text == "📊 История расходов":
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.send_message(
                message.chat.id,
                "❌ У вас нет активного путешествия.\nСоздайте новое или выберите существующее.",
                reply_markup=get_reply_keyboard()
            )
            return
        
        # Показываем inline-клавиатуру с выбором способа просмотра
        keyboard = types.InlineKeyboardMarkup(row_width=1)
        keyboard.add(types.InlineKeyboardButton("📋 Вывести список", callback_data="expenses_list"))
        keyboard.add(types.InlineKeyboardButton("📂 По категориям", callback_data="expenses_by_category"))
        
        bot.send_message(
            message.chat.id,
            "📊 <b>История расходов</b>\n\nВыберите способ просмотра:",
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    
    elif text == "💸 Внести расход":
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.send_message(
                message.chat.id,
                "❌ У вас нет активного путешествия.\nСоздайте новое или выберите существующее.",
                reply_markup=get_reply_keyboard()
            )
            return
        
        user_states[user_id] = {
            "state": "waiting_expense_amount",
            "trip_id": trip["id"]
        }
        
        bot.send_message(
            message.chat.id,
            f"💸 <b>Внесение расхода</b>\n\n"
            f"Введите сумму расхода в валюте назначения ({trip['to_currency']}):",
            parse_mode="HTML"
        )
    
    elif text == "💱 Изменить курс":
        trip = db.get_active_trip(user_id)
        if not trip:
            bot.send_message(
                message.chat.id,
                "❌ У вас нет активного путешествия.\nСоздайте новое или выберите существующее.",
                reply_markup=get_reply_keyboard()
            )
            return
        
        user_states[user_id] = {
            "state": "waiting_custom_rate",
            "trip_id": trip["id"]
        }
        
        current_rate = trip["exchange_rate"]
        bot.send_message(
            message.chat.id,
            f"💱 <b>Изменение курса обмена</b>\n\n"
            f"Текущий курс: 1 {trip['to_currency']} = {current_rate:.4f} {trip['from_currency']}\n\n"
            f"Введите новый курс обмена (например, {current_rate:.4f}):",
            parse_mode="HTML"
        )


@bot.message_handler(func=lambda message: True)
def handle_message(message):
    """Обработчик всех текстовых сообщений"""
    user_id = message.from_user.id
    text = message.text.strip()
    
    # Проверяем состояние пользователя
    state = user_states.get(user_id, {}).get("state")
    
    if state == "waiting_from_country":
        # Сохраняем страну отправления и запрашиваем страну назначения
        # Проверяем, не является ли ввод кодом валюты (3 заглавные буквы)
        text_upper = text.upper().strip()
        if len(text_upper) == 3 and text_upper.isalpha():
            # Похоже на код валюты, используем его напрямую
            from_currency = text_upper
        else:
            from_currency = get_currency_for_country(text)
            if not from_currency:
                bot.send_message(
                    message.chat.id,
                    f"❌ Не удалось определить валюту для '{text}'.\n\n"
                    f"Пожалуйста, введите:\n"
                    f"• Название страны (например, Россия, США, Китай)\n"
                    f"• Или код валюты (например, RUB, USD, EUR, MAD):"
                )
                return
        
        user_states[user_id] = {
            "state": "waiting_to_country",
            "from_country": text,
            "from_currency": from_currency
        }
        
        bot.send_message(
            message.chat.id,
            f"✅ Страна отправления: {text} ({from_currency})\n\n"
            f"Введите страну назначения:"
        )
    
    elif state == "waiting_to_country":
        # Сохраняем страну назначения и проверяем валюты
        # Проверяем, не является ли ввод кодом валюты (3 заглавные буквы)
        text_upper = text.upper().strip()
        if len(text_upper) == 3 and text_upper.isalpha():
            # Похоже на код валюты, используем его напрямую
            to_currency = text_upper
        else:
            to_currency = get_currency_for_country(text)
            if not to_currency:
                bot.send_message(
                    message.chat.id,
                    f"❌ Не удалось определить валюту для '{text}'.\n\n"
                    f"Пожалуйста, введите:\n"
                    f"• Название страны (например, Россия, США, Китай)\n"
                    f"• Или код валюты (например, RUB, USD, EUR, MAD):"
                )
                return
        
        from_currency = user_states[user_id]["from_currency"]
        
        # Проверяем доступность валют
        available, error_msg = check_currencies_available(from_currency, to_currency)
        if not available:
            bot.send_message(
                message.chat.id,
                f"❌ {error_msg}\n\nПопробуйте еще раз."
            )
            return
        
        # Получаем курс обмена
        exchange_rate = get_exchange_rate(from_currency, to_currency)
        if exchange_rate is None:
            bot.send_message(
                message.chat.id,
                "❌ <b>Не удалось получить курс обмена</b>\n\n"
                "Возможные причины:\n"
                "• Превышен лимит запросов к API (подождите 1-2 минуты)\n"
                "• Проблемы с подключением к интернету\n"
                "• Неверный API ключ\n\n"
                "Попробуйте еще раз через несколько секунд.",
                parse_mode="HTML"
            )
            return
        
        user_states[user_id]["to_country"] = text
        user_states[user_id]["to_currency"] = to_currency
        user_states[user_id]["exchange_rate"] = exchange_rate
        
        # Запрашиваем начальную сумму
        user_states[user_id]["state"] = "waiting_initial_amount"
        
        bot.send_message(
            message.chat.id,
            f"✅ Страна назначения: {text} ({to_currency})\n\n"
            f"💱 Текущий курс: 1 {to_currency} = {exchange_rate:.4f} {from_currency}\n\n"
            f"Введите начальную сумму в валюте отправления ({from_currency}):"
        )
    
    elif state == "waiting_initial_amount":
        # Обрабатываем начальную сумму
        try:
            amount = float(text.replace(",", "."))
            if amount <= 0:
                raise ValueError
            
            from_currency = user_states[user_id]["from_currency"]
            to_currency = user_states[user_id]["to_currency"]
            exchange_rate = user_states[user_id]["exchange_rate"]
            
            # Конвертируем сумму
            converted_amount = convert_currency(amount, from_currency, to_currency)
            if converted_amount is None:
                bot.send_message(
                    message.chat.id,
                    "❌ <b>Не удалось конвертировать валюту</b>\n\n"
                    "Возможные причины:\n"
                    "• Превышен лимит запросов к API (подождите 1-2 минуты)\n"
                    "• Проблемы с подключением к интернету\n\n"
                    "Попробуйте еще раз через несколько секунд.",
                    parse_mode="HTML"
                )
                return
            
            # Сохраняем данные для подтверждения
            user_states[user_id]["trip_data"] = {
                "from_country": user_states[user_id]["from_country"],
                "to_country": user_states[user_id]["to_country"],
                "from_currency": from_currency,
                "to_currency": to_currency,
                "exchange_rate": exchange_rate,
                "initial_balance_from": amount,
                "initial_balance_to": converted_amount
            }
            
            # Показываем курс и спрашиваем подтверждение
            amount_str = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
            converted_str = f"{converted_amount:,.2f}".replace(",", " ").replace(".", ",")
            
            bot.send_message(
                message.chat.id,
                f"📊 <b>Подтверждение курса</b>\n\n"
                f"Начальная сумма: {amount_str} {from_currency}\n"
                f"Конвертировано: {converted_str} {to_currency}\n\n"
                f"Курс: 1 {to_currency} = {exchange_rate:.4f} {from_currency}\n\n"
                f"Этот курс подходит?",
                reply_markup=get_yes_no_keyboard(
                    f"rate_yes_{0}",
                    f"rate_no_{0}"
                ),
                parse_mode="HTML"
            )
            
        except ValueError:
            bot.send_message(
                message.chat.id,
                "❌ Пожалуйста, введите корректное число (например, 1000 или 1000.50):"
            )
    
    elif state == "waiting_custom_rate_new_trip":
        # Пользователь вводит курс вручную при создании путешествия
        try:
            trip_data = user_states[user_id]["trip_data"]
            
            # Простой формат: просто число (как при изменении курса)
            custom_rate = float(text.replace(",", "."))
            if custom_rate <= 0:
                raise ValueError
            
            trip_data["exchange_rate"] = custom_rate
            
            # Пересчитываем баланс в валюте назначения
            # Курс хранится как: 1 to_currency = custom_rate from_currency
            # Значит: balance_to = balance_from / custom_rate
            initial_balance_from = trip_data["initial_balance_from"]
            initial_balance_to = initial_balance_from / custom_rate
            trip_data["initial_balance_to"] = initial_balance_to
            
            # Показываем пользователю подтверждение курса перед созданием
            to_currency = trip_data["to_currency"]
            from_currency = trip_data["from_currency"]
            amount_from_str = f"{initial_balance_from:,.2f}".replace(",", " ").replace(".", ",")
            amount_to_str = f"{initial_balance_to:,.2f}".replace(",", " ").replace(".", ",")
            
            # Создаем путешествие
            trip_id = db.create_trip(
                user_id,
                trip_data["from_country"],
                trip_data["to_country"],
                trip_data["from_currency"],
                trip_data["to_currency"],
                custom_rate,
                initial_balance_from,
                initial_balance_to
            )
            
            if trip_id:
                trip = db.get_active_trip(user_id)
                bot.send_message(
                    message.chat.id,
                    f"✅ <b>Путешествие создано!</b>\n\n{format_balance_message(trip)}",
                    reply_markup=get_reply_keyboard(),
                    parse_mode="HTML"
                )
                del user_states[user_id]
            else:
                bot.send_message(
                    message.chat.id,
                    "❌ Ошибка при создании путешествия. Попробуйте еще раз."
                )
                
        except ValueError:
            trip_data = user_states.get(user_id, {}).get("trip_data", {})
            current_rate = trip_data.get("exchange_rate", 1.0)
            bot.send_message(
                message.chat.id,
                f"❌ Пожалуйста, введите корректное число для курса (например, {current_rate:.4f}):"
            )
    
    elif state == "waiting_custom_rate":
        # Изменение курса существующего путешествия
        try:
            # Простой формат: просто число
            new_rate = float(text.replace(",", "."))
            if new_rate <= 0:
                raise ValueError
            
            trip_id = user_states[user_id]["trip_id"]
            
            if db.update_exchange_rate(trip_id, user_id, new_rate):
                trip = db.get_active_trip(user_id)
                bot.send_message(
                    message.chat.id,
                    f"✅ <b>Курс обновлен!</b>\n\n{format_balance_message(trip)}",
                    reply_markup=get_reply_keyboard(),
                    parse_mode="HTML"
                )
                del user_states[user_id]
            else:
                bot.send_message(
                    message.chat.id,
                    "❌ Ошибка при обновлении курса. Попробуйте еще раз."
                )
                
        except ValueError:
            trip = db.get_active_trip(user_id)
            if trip:
                current_rate = trip["exchange_rate"]
                bot.send_message(
                    message.chat.id,
                    f"❌ Пожалуйста, введите корректное число для курса (например, {current_rate:.4f}):"
                )
            else:
                bot.send_message(
                    message.chat.id,
                    "❌ Пожалуйста, введите корректное число для курса (например, 1.0000):"
                )
    
    elif state == "waiting_expense_amount":
        # Ввод суммы расхода
        try:
            amount_to = float(text.replace(",", "."))
            if amount_to <= 0:
                raise ValueError
            
            trip_id = user_states[user_id]["trip_id"]
            trip = db.get_active_trip(user_id)
            if not trip or trip["id"] != trip_id:
                bot.send_message(
                    message.chat.id,
                    "❌ Ошибка: путешествие не найдено."
                )
                del user_states[user_id]
                return
            
            # Конвертируем в домашнюю валюту
            amount_from = amount_to * trip["exchange_rate"]
            
            # Сохраняем сумму и переходим к выбору категории
            user_states[user_id]["state"] = "waiting_expense_category"
            user_states[user_id]["expense_amount_to"] = amount_to
            user_states[user_id]["expense_amount_from"] = amount_from
            
            # Получаем список категорий
            categories = db.get_categories(user_id)
            
            # Создаем клавиатуру с категориями
            keyboard = types.InlineKeyboardMarkup()
            # Добавляем кнопки категорий по 2 в ряду
            for i in range(0, len(categories), 2):
                if i + 1 < len(categories):
                    # Две кнопки в ряду
                    keyboard.add(
                        types.InlineKeyboardButton(
                            f"📂 {categories[i]}", callback_data=f"expense_category_{categories[i]}"
                        ),
                        types.InlineKeyboardButton(
                            f"📂 {categories[i+1]}", callback_data=f"expense_category_{categories[i+1]}"
                        )
                    )
                else:
                    # Одна кнопка в последнем ряду (если нечетное количество)
                    keyboard.add(types.InlineKeyboardButton(
                        f"📂 {categories[i]}", callback_data=f"expense_category_{categories[i]}"
                    ))
            # Кнопки "Создать новую категорию" и "Без категории" в отдельных рядах
            keyboard.add(types.InlineKeyboardButton(
                "➕ Создать новую категорию", callback_data="expense_new_category"
            ))
            keyboard.add(types.InlineKeyboardButton(
                "❌ Без категории", callback_data="expense_no_category"
            ))
            
            amount_to_str = f"{amount_to:,.2f}".replace(",", " ").replace(".", ",")
            amount_from_str = f"{amount_from:,.2f}".replace(",", " ").replace(".", ",")
            
            bot.send_message(
                message.chat.id,
                f"💸 <b>Сумма расхода</b>\n\n"
                f"{amount_to_str} {trip['to_currency']} = {amount_from_str} {trip['from_currency']}\n\n"
                f"Выберите категорию:",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
            
        except ValueError:
            bot.send_message(
                message.chat.id,
                "❌ Пожалуйста, введите корректное число (например, 100 или 100.50):"
            )
    
    elif state == "waiting_expense_category_name":
        # Ввод названия новой категории
        category = text.strip()
        if not category:
            bot.send_message(
                message.chat.id,
                "❌ Название категории не может быть пустым. Введите название:"
            )
            return
        
        trip_id = user_states[user_id]["trip_id"]
        amount_to = user_states[user_id]["expense_amount_to"]
        amount_from = user_states[user_id]["expense_amount_from"]
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != trip_id:
            bot.send_message(
                message.chat.id,
                "❌ Ошибка: путешествие не найдено."
            )
            del user_states[user_id]
            return
        
        # Добавляем расход с категорией
        expense_id = db.add_expense(trip_id, user_id, amount_to, amount_from, category)
        if expense_id:
            trip = db.get_active_trip(user_id)
            category_text = f"Категория: {category}\n\n" if category else ""
            bot.send_message(
                message.chat.id,
                f"✅ <b>Расход учтен</b>\n\n"
                f"{category_text}"
                f"{format_balance_message(trip)}",
                reply_markup=get_edit_expense_keyboard(expense_id),
                parse_mode="HTML"
            )
            del user_states[user_id]
        else:
            bot.send_message(
                message.chat.id,
                "❌ <b>Ошибка</b>\n\nНедостаточно средств на балансе.",
                parse_mode="HTML"
            )
            del user_states[user_id]
    
    elif state == "waiting_edit_expense_amount":
        # Редактирование суммы расхода
        try:
            new_amount_to = float(text.replace(",", "."))
            if new_amount_to <= 0:
                raise ValueError
            
            expense_id = user_states[user_id]["edit_expense_id"]
            expense = db.get_expense(expense_id, user_id)
            
            if not expense:
                bot.send_message(
                    message.chat.id,
                    "❌ Ошибка: расход не найден."
                )
                del user_states[user_id]
                return
            
            trip = db.get_active_trip(user_id)
            if not trip or trip["id"] != expense["trip_id"]:
                bot.send_message(
                    message.chat.id,
                    "❌ Ошибка: путешествие не найдено."
                )
                del user_states[user_id]
                return
            
            # Конвертируем в домашнюю валюту
            new_amount_from = new_amount_to * trip["exchange_rate"]
            category = user_states[user_id].get("edit_expense_category")
            
            # Обновляем расход
            if db.update_expense(expense_id, user_id, new_amount_to, new_amount_from, category):
                trip = db.get_active_trip(user_id)
                category_text = f"Категория: {category}\n\n" if category else ""
                bot.send_message(
                    message.chat.id,
                    f"✅ <b>Расход обновлен</b>\n\n"
                    f"{category_text}"
                    f"{format_balance_message(trip)}",
                    reply_markup=get_edit_expense_keyboard(expense_id),
                    parse_mode="HTML"
                )
                del user_states[user_id]
            else:
                bot.send_message(
                    message.chat.id,
                    "❌ <b>Ошибка</b>\n\nНедостаточно средств на балансе для новой суммы.",
                    parse_mode="HTML"
                )
                del user_states[user_id]
                
        except ValueError:
            bot.send_message(
                message.chat.id,
                "❌ Пожалуйста, введите корректное число (например, 100 или 100.50):"
            )
    
    elif state == "waiting_edit_category_name":
        # Ввод названия новой категории при редактировании
        category = text.strip()
        if not category:
            bot.send_message(
                message.chat.id,
                "❌ Название категории не может быть пустым. Введите название:"
            )
            return
        
        expense_id = user_states[user_id]["edit_expense_id"]
        expense = db.get_expense(expense_id, user_id)
        
        if not expense:
            bot.send_message(
                message.chat.id,
                "❌ Ошибка: расход не найден."
            )
            del user_states[user_id]
            return
        
        trip = db.get_active_trip(user_id)
        if not trip or trip["id"] != expense["trip_id"]:
            bot.send_message(
                message.chat.id,
                "❌ Ошибка: путешествие не найдено."
            )
            del user_states[user_id]
            return
        
        # Обновляем категорию
        if db.update_expense(expense_id, user_id, expense["amount_to"], 
                            expense["amount_from"], category):
            trip = db.get_active_trip(user_id)
            bot.send_message(
                message.chat.id,
                f"✅ <b>Расход обновлен</b>\n\n"
                f"Категория: {category}\n\n"
                f"{format_balance_message(trip)}",
                reply_markup=get_edit_expense_keyboard(expense_id),
                parse_mode="HTML"
            )
            del user_states[user_id]
        else:
            bot.send_message(
                message.chat.id,
                "❌ Ошибка при обновлении расхода.",
                parse_mode="HTML"
            )
            del user_states[user_id]
    
    elif state == "waiting_rename_category":
        # Переименование категории
        new_category = text.strip()
        if not new_category:
            bot.send_message(
                message.chat.id,
                "❌ Название категории не может быть пустым. Введите новое название:"
            )
            return
        
        old_category = user_states[user_id]["old_category"]
        
        # Проверяем, что новое название отличается от старого
        if new_category == old_category:
            bot.send_message(
                message.chat.id,
                f"❌ Новое название совпадает со старым. Введите другое название:"
            )
            return
        
        # Переименовываем категорию
        if db.rename_category(user_id, old_category, new_category):
            bot.send_message(
                message.chat.id,
                f"✅ <b>Категория переименована</b>\n\n"
                f"<b>{old_category}</b> → <b>{new_category}</b>\n\n"
                f"Все расходы с этой категорией обновлены.",
                reply_markup=get_reply_keyboard(),
                parse_mode="HTML"
            )
            del user_states[user_id]
        else:
            bot.send_message(
                message.chat.id,
                "❌ Ошибка при переименовании категории. Попробуйте еще раз.",
                reply_markup=get_reply_keyboard()
            )
            del user_states[user_id]


if __name__ == "__main__":
    print("🚀 Бот запущен!")
    try:
        bot.infinity_polling(none_stop=True)
    except Exception as e:
        print(f"❌ Ошибка: {e}")

