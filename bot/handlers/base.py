import functools
import time
from collections import defaultdict
from typing import Callable
from telegram import Update
from telegram.ext import ContextTypes
from bot.config import ADMIN_ID, DB_NAME, logger

_rate_buckets = defaultdict(list)

def rate_limit(max_calls: int = 5, period: int = 60):
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
            user_id = update.effective_user.id
            key = f"{user_id}:{func.__name__}"
            now = time.monotonic()
            _rate_buckets[key] = [t for t in _rate_buckets[key] if now - t < period]
            if len(_rate_buckets[key]) >= max_calls:
                if update.callback_query:
                    await update.callback_query.answer("⏳ Слишком много запросов.", show_alert=True)
                else:
                    await update.message.reply_text("⏳ Подождите немного.")
                return None
            _rate_buckets[key].append(now)
            return await func(update, context)
        return wrapper
    return decorator

def admin_only(func: Callable):
    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != ADMIN_ID:
            if update.callback_query:
                await update.callback_query.answer("⛔ Нет доступа", show_alert=True)
            else:
                await update.message.reply_text("⛔ Нет доступа.")
            return None
        return await func(update, context)
    return wrapper

async def log_admin_action(admin_id: int, action: str, details: str = ""):
    from bot.db.base import BaseRepository
    repo = BaseRepository(DB_NAME)
    await repo._execute(
        "INSERT INTO admin_logs (admin_id, action, details) VALUES (?, ?, ?)",
        (admin_id, action, details)
    )
    logger.info(f"Admin {admin_id}: {action} — {details}")

async def safe_answer(query, text: str = ""):
    try:
        await query.answer(text)
    except Exception:
        pass

async def safe_edit(query, text: str, **kwargs):
    try:
        await query.edit_message_text(text, **kwargs)
    except Exception as e:
        if "not modified" not in str(e).lower():
            logger.debug(f"safe_edit: {e}")