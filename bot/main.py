"""
main.py — точка входа бота.

Запуск:
    python bot/main.py          # из папки beauty_bot/
    python -m bot.main          # тоже работает
"""
import sys
import os

# Автоматически добавляем корень проекта в sys.path,
# чтобы работал и прямой запуск `python bot/main.py`,
# и запуск через `python -m bot.main`
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ConversationHandler, filters,
)
from telegram.request import HTTPXRequest

from bot.config import BOT_TOKEN, ADMIN_ID, PROXY_URL, logger
from bot.db.base import run_migrations
from bot.services.notifications import NotificationService

from bot.main_states import *

from bot.handlers.client import (
    start, show_info, show_services_selection, select_master,
    select_date, select_time, get_client_name, get_client_phone, process_phone,
    save_booking, my_bookings, confirm_cancel_booking, process_cancel_booking,
    fast_book_start, fast_book_service, back_handler, cancel_command,
)
from bot.handlers.admin import (
    admin_panel, admin_bookings, admin_manage_booking, admin_update_status,
    admin_stats, admin_clients, admin_clients_list, admin_client_detail,
    admin_client_notes_prompt, admin_client_notes_save,
    admin_clients_search_prompt, admin_clients_search_run,
    admin_broadcast_prompt, admin_broadcast_send,
)


def build_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler('start', start),
            CallbackQueryHandler(start, pattern='^back_to_start$'),
            CallbackQueryHandler(my_bookings, pattern='^my_bookings$'),
        ],
        states={
            MAIN_MENU: [
                CallbackQueryHandler(show_services_selection, pattern='^book$'),
                CallbackQueryHandler(fast_book_start, pattern='^fast_book$'),
                CallbackQueryHandler(show_info, pattern='^(services|masters|contacts)$'),
                CallbackQueryHandler(my_bookings, pattern='^my_bookings$'),
                CallbackQueryHandler(admin_panel, pattern='^admin$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            SELECT_SERVICE: [
                CallbackQueryHandler(select_master, pattern='^service_'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            SELECT_MASTER: [
                CallbackQueryHandler(select_date, pattern='^master_'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            SELECT_DATE: [
                CallbackQueryHandler(select_time, pattern='^date_'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            SELECT_TIME: [
                CallbackQueryHandler(get_client_name, pattern='^time_'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            GET_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_client_phone),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            GET_PHONE: [
                MessageHandler(filters.CONTACT | (filters.TEXT & ~filters.COMMAND), process_phone),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            CONFIRM: [
                CallbackQueryHandler(save_booking, pattern='^(confirm|cancel)$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            MY_BOOKINGS: [
                CallbackQueryHandler(confirm_cancel_booking, pattern='^cancel_booking_'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
                CallbackQueryHandler(start, pattern='^back_to_start$'),
            ],
            CANCEL_CONFIRM: [
                CallbackQueryHandler(process_cancel_booking, pattern='^confirm_cancel$'),
                CallbackQueryHandler(my_bookings, pattern='^my_bookings$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            FAST_BOOK: [
                CallbackQueryHandler(fast_book_service, pattern='^(fast_service_|service_)'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            FAST_CONFIRM: [
                CallbackQueryHandler(save_booking, pattern='^fast_confirm$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],

            # ── Админ ──────────────────────────────────────────────────────
            ADMIN_MENU: [
                CallbackQueryHandler(admin_bookings, pattern='^admin_(bookings|today)'),
                CallbackQueryHandler(admin_stats, pattern='^admin_stats$'),
                CallbackQueryHandler(admin_clients, pattern='^admin_clients$'),
                CallbackQueryHandler(admin_broadcast_prompt, pattern='^admin_broadcast$'),
                CallbackQueryHandler(admin_panel, pattern='^admin$'),  # Для кнопки "Назад в панель"
                CallbackQueryHandler(back_handler, pattern='^back_'),
                CallbackQueryHandler(start, pattern='^back_to_start$'),
            ],
            ADMIN_BOOKINGS: [
                CallbackQueryHandler(admin_manage_booking, pattern='^admin_booking_\\d+$'),
                CallbackQueryHandler(admin_bookings, pattern='^admin_bookings_\\d+$'),
                CallbackQueryHandler(admin_panel, pattern='^admin$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            ADMIN_MANAGE_BOOKING: [
                CallbackQueryHandler(admin_update_status, pattern='^admin_(complete|cancel|noshow)$'),
                CallbackQueryHandler(admin_bookings, pattern='^back_admin_list$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            ADMIN_STATS: [
                CallbackQueryHandler(admin_panel, pattern='^admin$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
                CallbackQueryHandler(start, pattern='^back_to_start$'),
            ],
            ADMIN_CLIENTS: [
                CallbackQueryHandler(admin_clients_list, pattern='^clients_list_\\d+$'),
                CallbackQueryHandler(admin_clients_search_prompt, pattern='^clients_search$'),
                CallbackQueryHandler(admin_panel, pattern='^admin$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            ADMIN_CLIENT_DETAIL: [
                CallbackQueryHandler(admin_client_detail, pattern='^client_detail_\\d+$'),
                CallbackQueryHandler(admin_client_notes_prompt, pattern='^client_notes_\\d+$'),
                CallbackQueryHandler(admin_clients_list, pattern='^clients_list_\\d+$'),
                CallbackQueryHandler(admin_clients, pattern='^admin_clients$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            ADMIN_CLIENT_NOTES: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_client_notes_save),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            ADMIN_CLIENT_SEARCH: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_clients_search_run),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
            ADMIN_BROADCAST: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, admin_broadcast_send),
                CallbackQueryHandler(admin_panel, pattern='^admin$'),
                CallbackQueryHandler(back_handler, pattern='^back_'),
            ],
        },
        fallbacks=[
            CommandHandler('cancel', cancel_command),
            CommandHandler('start', start),
            CallbackQueryHandler(start, pattern='^back_to_start$'),
        ],
        name="main_conversation",
        allow_reentry=True,
    )


async def on_startup(application: Application):
    await run_migrations()
    logger.info("✅ БД инициализирована.")
    notif = NotificationService(application)
    notif.register_jobs()
    try:
        await application.bot.send_message(ADMIN_ID, "🤖 Бот запущен и готов к работе.")
    except Exception:
        pass


async def on_shutdown(application: Application):
    logger.info("Shutdown...")
    try:
        await application.bot.send_message(ADMIN_ID, "🛑 Бот остановлен.")
    except Exception:
        pass


def main():
    builder = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(on_startup)
        .post_shutdown(on_shutdown)
    )
    if PROXY_URL:
        builder = builder.request(HTTPXRequest(proxy=PROXY_URL))

    app = builder.build()
    app.add_handler(build_conversation())

    logger.info("🤖 Запуск бота...")
    print("🤖 Бот запущен!")
    app.run_polling(bootstrap_retries=-1, drop_pending_updates=True)


if __name__ == '__main__':
    main()