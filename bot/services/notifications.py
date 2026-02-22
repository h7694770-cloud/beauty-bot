import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from telegram.ext import Application
from bot.config import SERVICES, MASTERS, STUDIO_NAME, STUDIO_ADDRESS, ADMIN_ID, DB_NAME, logger
from bot.utils.formatters import format_date_ru, format_price

class NotificationService:
    def __init__(self, app: Application):
        self.app = app

    @staticmethod
    def reminder_text(b, when: str = "завтра") -> str:
        service_name = SERVICES.get(b[4], {}).get('name', b[4])
        master_name  = MASTERS.get(b[5], {}).get('name', b[5])
        price_label  = format_price(b[14]) if b[14] else ""
        return (
            f"🔔 *Напоминание о записи*\n\n"
            f"📅 {when.capitalize()}, {format_date_ru(b[6])} в {b[7]}\n"
            f"✂️ {service_name}{' — ' + price_label if price_label else ''}\n"
            f"👩‍🎨 Мастер: {master_name}\n\n"
            f"📍 {STUDIO_NAME}\n{STUDIO_ADDRESS}\n\n"
            f"❌ Отменить: /cancel\\_booking\\_{b[0]}"
        )

    @staticmethod
    def followup_text(b) -> str:
        service_name = SERVICES.get(b[4], {}).get('name', b[4])
        return (f"💅 *Спасибо за визит!*\n\nНадеемся, вам понравилась услуга «{service_name}».\n"
                f"Будем рады вашему отзыву 💬\n\n📅 Записаться снова — /start")

    async def send_to_user(self, user_id: int, text: str, **kwargs):
        try:
            await self.app.bot.send_message(user_id, text, parse_mode='Markdown', **kwargs)
        except Exception as e:
            logger.warning(f"NotificationService: не удалось отправить user={user_id}: {e}")

    async def notify_admin(self, text: str):
        try:
            await self.app.bot.send_message(ADMIN_ID, text, parse_mode='Markdown')
        except Exception as e:
            logger.warning(f"NotificationService: не удалось уведомить admin: {e}")

    async def job_reminder_1day(self, context):
        from bot.db.bookings import BookingRepository
        from bot.db.clients  import ClientRepository
        bookings_repo = BookingRepository(DB_NAME)
        clients_repo  = ClientRepository(DB_NAME)
        rows = await bookings_repo.get_due_reminders_1day()
        sent = 0
        for row in rows:
            user_id = row[-1] or row[1]
            prefs = await clients_repo.get_preferences(user_id)
            if not prefs.get('reminder_1day', True): continue
            await self.send_to_user(user_id, self.reminder_text(row, "завтра"))
            await bookings_repo.mark_reminder_sent(row[0])
            sent += 1
        if sent: logger.info(f"job_reminder_1day: отправлено {sent}")

    async def job_reminder_1hour(self, context):
        from bot.db.bookings import BookingRepository
        from bot.db.clients  import ClientRepository
        bookings_repo = BookingRepository(DB_NAME)
        clients_repo  = ClientRepository(DB_NAME)
        rows = await bookings_repo.get_due_reminders_1hour()
        sent = 0
        for row in rows:
            user_id = row[-1] or row[1]
            prefs = await clients_repo.get_preferences(user_id)
            if not prefs.get('reminder_1hour', True): continue
            await self.send_to_user(user_id, self.reminder_text(row, "через час"))
            await bookings_repo._execute("UPDATE bookings SET reminder_sent=2 WHERE id=?", (row[0],))
            sent += 1
        if sent: logger.info(f"job_reminder_1hour: отправлено {sent}")

    async def job_followup(self, context):
        from bot.db.bookings import BookingRepository
        bookings_repo = BookingRepository(DB_NAME)
        rows = await bookings_repo.get_due_followups()
        for row in rows:
            user_id = row[-1] or row[1]
            await self.send_to_user(user_id, self.followup_text(row))
        if rows: logger.info(f"job_followup: {len(rows)} сообщений")

    async def broadcast(self, user_ids: list, text: str, rate: int = 25) -> dict:
        import asyncio
        sent = failed = 0
        for i, uid in enumerate(user_ids):
            try:
                await self.app.bot.send_message(uid, text, parse_mode='Markdown')
                sent += 1
            except Exception as e:
                logger.debug(f"broadcast: {uid}: {e}")
                failed += 1
            if (i+1) % rate == 0: await asyncio.sleep(1)
        return {'sent': sent, 'failed': failed}

    def register_jobs(self):
        from datetime import time as dtime
        jq = self.app.job_queue
        jq.run_daily(self.job_reminder_1day,  time=dtime(9, 0),  name="reminder_1day")
        jq.run_repeating(self.job_reminder_1hour, interval=1800, first=60, name="reminder_1hour")
        jq.run_daily(self.job_followup,       time=dtime(12, 0), name="followup")
        logger.info("✅ Задачи уведомлений зарегистрированы.")
