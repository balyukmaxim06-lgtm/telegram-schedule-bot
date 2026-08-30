import os
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from dotenv import load_dotenv
from telegram import (
    Update,
)

from telegram import BotCommand
from telegram.ext import CallbackQueryHandler
from telegram.constants import ParseMode
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
from textwrap import dedent
from telegram.ext import ChatMemberHandler
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
import ast

# =====================
# Настройка логирования
# =====================
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Загружаем переменные окружения из .env, если есть
load_dotenv()

# Часовой пояс Ташкента (UTC+5)
TASHKENT_TZ = timezone(timedelta(hours=5))

# =====================
# Данные расписания
# =====================
# Нормализованные ключи: понедельник, вторник, среда, четверг, пятница, суббота
SCHEDULE: Dict[str, List[str]] = {
    "понедельник": [
        "12:00: Обогащение и переработка полезных ископаемых (лабораторное занятие)Пищало К.К. а.41А к.1",
        "13.55:  Электротехника и электроника (лабораторное занятие) Закусило И.П. а.204 к. 2\Горногеологические информационные системы (лабораторное занятие)  Пищало К.К. а.101 к.9",
        "15.40: Гидромеханизированный способ разработки месторождений полезных ископаемых (лекционное занятие) ст.пр. Стасевич В.И. а.349 к.1",
        "17.45: 2нед. Технология и механизация открытых горных работ (лекционное занятие) ст. пр. Нарыжнова Е.Ю. а.353 к.1",
    ],
    "вторник": [
        "12:00: Горногеологические информационные системы (лабораторное занятие) Пищало К.К. а.103 к.9\Обогащение и переработка полезных ископаемых (лабораторное занятие) Пищало К.К. а.41А к.1",
        "13.55:  Технология и механизация открытых горных работ (практическое занятие) пр. Пищало К.К. а.353 к.1",
        "15.40: Горно-геологические информационные системы (лекционное занятие) ст. пр. Нарыжнова Е.Ю. а. 324 к.9",
        "17.45: Компьютерные технологии в проектировании горного производства (лекционное занятие) ст.пр.Лукьянова А.А. а.112 к.9",
    ],
    "среда": [
        "13.55:  Компьютерные технологии в проектировании горного производства (лабораторное занятие) Булынко М.А. а.101 к.9",
        "15.40: Обогащение и переработка полезных ископаемых (лекционное занятие) доц. Плакс Д.П. а.112 к.9",
        "17.45: Компьютерные технологии в проектировании горного производства (практическое занятие) Булынко М.А. а.101 к.9",
    ],
    "четверг": [
        "12:00:  Электротехника и элетроника (лабораторное занятие) Закусило И.П. а.208 к. 2",
        "13.55:  Устойчивость бортов карьеров и отвалов (лекционное занятие) ст. пр. Вершиловский В.А. а.353 к.1",
        "15.40: Проектирование карьеров (лекционное занятие) Вершиловский В.А. а.353 к.1",
    ],
    "пятница": [
        "12:00:  12.00-13.35 1нед. Проектирование карьеров (практическое занятие) Вершиловский В.А. а.40 к.1\ 2нед. Устойчивость боротов карьеров и отвалов (лекционное занятие) ст. пр. Вершиловский В.А. а.40 к.1",
        "13.55:  Физкультура пр.Усаченок О.А.",
        "15.40: Электротехника и электроника (лекционное занятие) Закусило И.П. а.112 к. 9",
    ],
    "суббота": [
        "Видимо занятий нет",
    ]
}

# Синонимы и возможные варианты написаний
DAY_ALIASES = {
    "пн": "понедельник",
    "вт": "вторник",
    "ср": "среда",
    "чт": "четверг",
    "пт": "пятница",
    "сб": "суббота",
    # Возможные опечатки/регистр
    "понедельник": "понедельник",
    "вторник": "вторник",
    "среда": "среда",
    "четверг": "четверг",
    "пятница": "пятница",
    "суббота": "суббота",
    "субота": "суббота",
}

RUS_WEEK_ORDER = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота"]



def normalize_day(text: str) -> str | None:
    if not text:
        return None
    key = text.strip().lower()
    return DAY_ALIASES.get(key)


def weekday_ru_from_date(dt: datetime) -> str:
    # datetime.weekday(): Monday=0 ... Sunday=6
    idx = dt.weekday()
    if idx >= 6:
        # воскресенье — нет занятий, но вернём пустой ключ
        return "воскресенье"
    return RUS_WEEK_ORDER[idx]


def format_schedule_for_day(day_key: str) -> str:
    lessons = SCHEDULE.get(day_key)
    day_title = day_key.capitalize()
    if not lessons:
        return f"Расписание на {day_title}:\nНет занятий или информация отсутствует."
    lines = [f"<b>Расписание на {day_title}</b>:"]
    for item in lessons:
        lines.append(f"• {item}")
    return "\n".join(lines)


def full_week_schedule() -> str:
    parts: List[str] = []
    for day in RUS_WEEK_ORDER:
        parts.append(format_schedule_for_day(day))
    return "\n\n".join(parts)


# =====================
# Локальный решатель простых выражений
# =====================
ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.FloorDiv, ast.Mod)
ALLOWED_UNARY = (ast.UAdd, ast.USub)


def _eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ALLOWED_UNARY):
        return +_eval_ast(node.operand) if isinstance(node.op, ast.UAdd) else -_eval_ast(node.operand)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ALLOWED_BINOPS):
        left = _eval_ast(node.left)
        right = _eval_ast(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Mod):
            return left % right
        if isinstance(node.op, ast.Pow):
            return left ** right
    raise ValueError("Недопустимое выражение")


def try_eval_simple_math(expr: str) -> str | None:
    s = expr.strip()
    if not s:
        return None
    # Заменим ^ на ** для степеней
    s = s.replace('^', '**')
    # Разрешим только цифры, пробелы, точки и операции/скобки
    if not all(ch.isdigit() or ch in ' .+-*/()%**' or ch in '()' for ch in s):
        # Если есть буквы/другие символы — считаем, что это не простая арифметика
        pass
    try:
        tree = ast.parse(s, mode='eval')
        val = _eval_ast(tree)
        # Красиво отформатируем: если целое — без .0
        if abs(val - int(val)) < 1e-9:
            return str(int(val))
        return str(val)
    except Exception:
        return None


# =====================
# Handlers
# =====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "Привет! Я бот, созданный гением Максимом, с расписанием занятй.\n\n"
        "Команды:\n"
        "/today — расписание на сегодня\n"
        "/tomorrow — расписание на завтра\n"
        "/week — расписание на всю неделю\n"
    )
    if update.message:
        await update.message.reply_text(text)
    elif update.callback_query:
        await update.callback_query.message.reply_text(text)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await start(update, context)



async def today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    now = datetime.now(TASHKENT_TZ)
    day_key = weekday_ru_from_date(now)
    if day_key == "воскресенье":
        await update.message.reply_text(
            "Сегодня воскресенье. Уроков нет."
        )
        return
    await update.message.reply_text(
        format_schedule_for_day(day_key), parse_mode=ParseMode.HTML
    )


async def tomorrow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    now = datetime.now(TASHKENT_TZ) + timedelta(days=1)
    day_key = weekday_ru_from_date(now)
    if day_key == "воскресенье":
        await update.message.reply_text(
            "Завтра воскресенье. Уроков нет."
        )
        return
    await update.message.reply_text(
        format_schedule_for_day(day_key), parse_mode=ParseMode.HTML
    )


async def week(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        full_week_schedule(), parse_mode=ParseMode.HTML
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip().lower()

    if text in {"сегодня"}:
        return await today(update, context)
    if text in {"завтра"}:
        return await tomorrow(update, context)
    if text in {"вся неделя", "неделя"}:
        return await week(update, context)

    day_key = normalize_day(text)
    if day_key in SCHEDULE:
        await update.message.reply_text(
            format_schedule_for_day(day_key), parse_mode=ParseMode.HTML
        )
        return

    await update.message.reply_text(
        "Не понял запрос. Используйте команды /today, /tomorrow, /week или напишите день недели (например: Понедельник).",
    )
async def greet_on_open(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Приветствует пользователя при открытии чата и показывает кнопку с командами."""
    if not update.my_chat_member:
        return
    if update.my_chat_member.chat.type != "private":
        return
    new_status = update.my_chat_member.new_chat_member.status
    if new_status in ["member", "administrator", "creator"]:
        # Создаем кнопку "Показать команды"
        keyboard = [
            [InlineKeyboardButton("📋 Показать команды", callback_data="show_commands")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.my_chat_member.from_user.send_message(
            text=(
                "👋 Привет! Я твой бот-расписание.\n\n"
                "📅 Нажми на кнопку ниже, чтобы увидеть список команд."
            ),
            reply_markup=reply_markup
        )

async def show_commands_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Отправляет список команд при нажатии на кнопку."""
    query = update.callback_query
    await query.answer()  # Убираем "часики" на кнопке
    await query.message.reply_text(
        "📋 Список команд:\n"
        "/today — расписание на сегодня\n"
        "/tomorrow — расписание на завтра\n"
        "/week — расписание на неделю\n\n"
        "📝 Или просто напиши день недели (например: Понедельник) — и я покажу пары."
    )

def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        logger.error("Не найден TELEGRAM_BOT_TOKEN")
        return

    app = ApplicationBuilder().token(token).build()

    # Добавляем обработчики
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CommandHandler("tomorrow", tomorrow))
    app.add_handler(CommandHandler("week", week))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(show_commands_callback, pattern="show_commands"))
    app.add_handler(ChatMemberHandler(greet_on_open, ChatMemberHandler.MY_CHAT_MEMBER))

    # Запуск в режиме Webhook (если задан URL) или Polling
    webhook_url = os.getenv("WEBHOOK_URL")
    webhook_secret = os.getenv("WEBHOOK_SECRET")
    port = int(os.getenv("PORT", 10000))

    if webhook_url:
        logger.info(f"Запуск в режиме Webhook: {webhook_url}")
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            webhook_url=webhook_url,
            secret_token=webhook_secret,
            drop_pending_updates=True,
            close_loop=False,
        )
    else:
        logger.info("WEBHOOK_URL не задан. Запуск в режиме Polling")
        app.run_polling(drop_pending_updates=True, close_loop=False)


if __name__ == "__main__":
    main()
