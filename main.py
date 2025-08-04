import os
import logging
import sqlite3
import datetime
import requests
import time
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
    CallbackContext
)

# ===== КОНФИГУРАЦИЯ =====
class Config:
    # Получение значений из переменных окружения
    TELEGRAM_TOKEN = os.getenv('8162445495:AAE5E9FxE5GXL7h-2rLOGXObw6hz5U4D84c')
    OPENROUTER_API_KEY = os.getenv('cpk_ba132aa48b694614b9f8b90335f85bbe.acdae63a85e05cb6ae57ecd47959a09b.9URQirPN1pETZFp6nFmzlzVsqljjOiSS')
    ADMIN_USER_ID = int(os.getenv('8042351960', 0))
    
    # Настройки OpenRouter
    AI_MODEL = "mistralai/mixtral-8x7b-instruct"  # Модель по умолчанию
    AI_URL = "https://api.chutes.ai"
    MAX_TOKENS = 300
    TEMPERATURE = 0.7
    
    # Настройки бизнеса
    BUSINESS_NAME = "AI Bot Creator"
    SERVICE_PRICE = "от 50 000 тг."
    DEVELOPMENT_TIME = "7-14 дней"
    SUPPORT_PHONE = "@InfoTrend.kz"
    
    # Настройки базы данных
    DB_NAME = "leads.db"
    
    # Настройки сервера
    PORT = int(os.getenv('PORT', 8080))
    
    @staticmethod
    def get_webhook_url():
        """Получение URL для вебхука в Replit"""
        try:
            owner = os.environ['REPL_OWNER']
            slug = os.environ['REPL_SLUG']
            return f"https://{slug}.{owner}.repl.co"
        except:
            return "https://your-domain.com"

# ===== НАСТРОЙКА ЛОГГИРОВАНИЯ =====
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ===== БАЗА ДАННЫХ =====
class Database:
    def __init__(self):
        self.conn = sqlite3.connect(Config.DB_NAME)
        self.create_tables()
        
    def create_tables(self):
        c = self.conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            contact TEXT NOT NULL,
            business_type TEXT,
            bot_tasks TEXT,
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            question TEXT NOT NULL,
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        self.conn.commit()
    
    def add_request(self, user_data: dict):
        c = self.conn.cursor()
        c.execute('''INSERT INTO requests 
                    (user_id, username, contact, business_type, bot_tasks)
                    VALUES (?, ?, ?, ?, ?)''',
                  (user_data['user_id'], 
                   user_data.get('username', ''),
                   user_data['contact'],
                   user_data.get('business_type', ''),
                   user_data.get('bot_tasks', '')))
        self.conn.commit()
        return c.lastrowid
    
    def add_question(self, user_id: int, username: str, question: str):
        c = self.conn.cursor()
        c.execute('''INSERT INTO questions 
                    (user_id, username, question)
                    VALUES (?, ?, ?)''',
                  (user_id, username, question))
        self.conn.commit()
        return c.lastrowid
    
    def get_pending_requests(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM requests WHERE status = 'new'")
        return c.fetchall()
    
    def get_pending_questions(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM questions WHERE status = 'new'")
        return c.fetchall()
    
    def update_request_status(self, request_id: int, status: str):
        c = self.conn.cursor()
        c.execute("UPDATE requests SET status = ? WHERE id = ?", (status, request_id))
        self.conn.commit()

# Инициализация базы данных
db = Database()

# ===== ТЕКСТЫ И ПРОМПТЫ =====
GREETING = f"""
🤖 Привет! Я виртуальный помощник {Config.BUSINESS_NAME}.
Помогаю автоматизировать бизнес с помощью Telegram-ботов.

Выберите действие:
"""

SERVICE_INFO = f"""
⚡️ *Наши услуги:*
- Создание Telegram-ботов под ключ
- Интеграция AI для автоматизации
- Боты для сбора лидов
- Интеграция с CRM и платежами

⏱ *Срок разработки:* {Config.DEVELOPMENT_TIME}
💵 *Стоимость:* {Config.SERVICE_PRICE}

📞 Контакты: {Config.SUPPORT_PHONE}
"""

REQUEST_FLOW = [
    "📝 Для какого бизнеса нужен бот?",
    "🔧 Какие задачи должен решать бот?",
    "📱 Оставьте контакт для связи (телефон или @username):"
]

# ===== AI ФУНКЦИИ =====
async def generate_ai_response(user_input: str) -> str:
    """Генерация ответа через ИИ"""
    headers = {
        "Authorization": f"Bearer {Config.OPENROUTER_API_KEY}",
        "HTTP-Referer": "https://telegram-bot.com",
        "X-Title": Config.BUSINESS_NAME
    }
    
    system_prompt = f"""
    Ты менеджер компании {Config.BUSINESS_NAME}, создающей Telegram-ботов.
    Отвечай только на вопросы о создании ботов. Будь кратким (1-2 предложения).
    На другие темы не отвечай, предложи оставить заявку.
    """
    
    payload = {
        "model": Config.AI_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input}
        ],
        "max_tokens": Config.MAX_TOKENS,
        "temperature": Config.TEMPERATURE
    }
    
    try:
        response = requests.post(
            Config.AI_URL,
            headers=headers,
            json=payload,
            timeout=10
        )
        
        if response.status_code == 200:
            return response.json()['choices'][0]['message']['content'].strip()
        else:
            error = response.json().get('error', {}).get('message', 'Unknown error')
            return f"⚠️ Ошибка: {error}"
            
    except Exception as e:
        return f"⏳ Проблемы с сервисом. Попробуйте позже."

# ===== ОСНОВНЫЕ ФУНКЦИИ БОТА =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🚀 Оставить заявку", callback_data='request_bot')],
        [InlineKeyboardButton("ℹ️ Услуги и цены", callback_data='info')],
        [InlineKeyboardButton("❓ Задать вопрос", callback_data='ask_question')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(GREETING, reply_markup=reply_markup)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    
    if query.data == 'request_bot':
        context.user_data[user_id] = {'state': 0}
        await query.edit_message_text(text=REQUEST_FLOW[0])
    
    elif query.data == 'info':
        await query.edit_message_text(text=SERVICE_INFO, parse_mode='Markdown')
    
    elif query.data == 'ask_question':
        context.user_data[user_id] = {'state': 'question'}
        await query.edit_message_text(text="Задайте ваш вопрос:")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    username = update.message.from_user.username or "N/A"
    text = update.message.text
    
    # Проверяем состояние пользователя
    user_state = context.user_data.get(user_id, {})
    
    if 'state' in user_state:
        # Обработка заявки
        if isinstance(user_state['state'], int):
            step = user_state['state']
            
            if step == 0:
                context.user_data[user_id] = {
                    'state': 1,
                    'business_type': text
                }
                await update.message.reply_text(REQUEST_FLOW[1])
                
            elif step == 1:
                context.user_data[user_id] = {
                    'state': 2,
                    'business_type': user_state['business_type'],
                    'bot_tasks': text
                }
                await update.message.reply_text(REQUEST_FLOW[2])
                
            elif step == 2:
                # Сохраняем заявку
                request_data = {
                    'user_id': user_id,
                    'username': username,
                    'contact': text,
                    'business_type': user_state.get('business_type', ''),
                    'bot_tasks': user_state.get('bot_tasks', '')
                }
                
                request_id = db.add_request(request_data)
                
                # Уведомляем администратора
                await notify_admin(
                    context, 
                    f"🚀 Новая заявка #{request_id}!\n"
                    f"От: @{username}\n"
                    f"Бизнес: {request_data['business_type']}"
                )
                
                await update.message.reply_text(
                    "✅ Заявка принята! Мы свяжемся с вами в ближайшее время."
                )
                del context.user_data[user_id]
        
        # Обработка вопроса
        elif user_state['state'] == 'question':
            question_id = db.add_question(user_id, username, text)
            await notify_admin(
                context, 
                f"❓ Новый вопрос #{question_id}!\n"
                f"От: @{username}\n"
                f"Вопрос: {text[:100]}..."
            )
            await update.message.reply_text("✉️ Ваш вопрос передан менеджеру. Ответим в ближайшее время!")
            del context.user_data[user_id]
    
    else:
        # Генерация ответа с помощью AI
        response = await generate_ai_response(text)
        await update.message.reply_text(response)

async def notify_admin(context: ContextTypes.DEFAULT_TYPE, message: str):
    """Отправка уведомления администратору"""
    if Config.ADMIN_USER_ID:
        try:
            await context.bot.send_message(
                chat_id=Config.ADMIN_USER_ID,
                text=message
            )
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления: {e}")

# ===== АДМИН-КОМАНДЫ =====
async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Панель администратора"""
    if update.message.from_user.id != Config.ADMIN_USER_ID:
        return
    
    keyboard = [
        [InlineKeyboardButton("📝 Заявки", callback_data='list_requests')],
        [InlineKeyboardButton("❓ Вопросы", callback_data='list_questions')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("Панель управления:", reply_markup=reply_markup)

async def admin_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == 'list_requests':
        requests = db.get_pending_requests()
        if not requests:
            await query.message.reply_text("Новых заявок нет")
            return
        
        for req in requests:
            text = (f"Заявка #{req[0]}\n"
                    f"Пользователь: @{req[2]}\n"
                    f"Контакт: {req[3]}\n"
                    f"Бизнес: {req[4]}")
            
            keyboard = [
                [InlineKeyboardButton("✅ Принято", callback_data=f'accept_{req[0]}'),
                [InlineKeyboardButton("❌ Отклонено", callback_data=f'reject_{req[0]}')]
            ]
            await query.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    
    elif query.data.startswith('accept_'):
        request_id = int(query.data.split('_')[1])
        db.update_request_status(request_id, "accepted")
        await query.message.reply_text(f"✅ Заявка #{request_id} принята")
    
    elif query.data.startswith('reject_'):
        request_id = int(query.data.split('_')[1])
        db.update_request_status(request_id, "rejected")
        await query.message.reply_text(f"❌ Заявка #{request_id} отклонена")

# ===== ЗАПУСК СЕРВЕРА =====
def main():
    # Создание приложения
    application = Application.builder().token(Config.TELEGRAM_TOKEN).build()
    
    # Обработчики команд
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin))
    
    # Обработчики кнопок
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(CallbackQueryHandler(admin_button_handler))
    
    # Обработчик сообщений
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Конечная точка для UptimeRobot
    application.add_handler(CommandHandler("keepalive", lambda u, c: None))
    
    # Настройка вебхука
    try:
        url = Config.get_webhook_url()
        application.run_webhook(
            listen="0.0.0.0",
            port=Config.PORT,
            url_path=Config.TELEGRAM_TOKEN,
            webhook_url=f"{url}/{Config.TELEGRAM_TOKEN}"
        )
        logger.info(f"Бот запущен через вебхук: {url}")
    except Exception as e:
        logger.error(f"Ошибка вебхука: {e}")
        application.run_polling()
        logger.info("Бот запущен через поллинг")

if __name__ == "__main__":
    main()