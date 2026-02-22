import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler

from bot.config import SERVICES, MASTERS, ADMIN_ID, DB_NAME, logger
from bot.db.clients  import ClientRepository
from bot.db.bookings import BookingRepository
from bot.services.analytics     import AnalyticsService
from bot.services.notifications import NotificationService
from bot.utils.formatters import format_date_ru, format_price
from bot.utils import keyboards as KB
from bot.handlers.base import admin_only, log_admin_action, safe_answer
from bot.models.enums import BookingStatus, STATUS_LABELS, STATUS_ICONS
from bot.main_states import (
    MAIN_MENU, ADMIN_MENU, ADMIN_BOOKINGS, ADMIN_STATS, ADMIN_MANAGE_BOOKING,
    ADMIN_CLIENTS, ADMIN_CLIENT_DETAIL, ADMIN_CLIENT_NOTES, ADMIN_CLIENT_SEARCH, ADMIN_BROADCAST,
)

_clients   = ClientRepository(DB_NAME)
_bookings  = BookingRepository(DB_NAME)
_analytics = AnalyticsService(DB_NAME)

CLIENTS_PER_PAGE  = 8
BOOKINGS_PER_PAGE = 5


@admin_only
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    try:
        summary = await _analytics.get_dashboard_summary()
        ts = summary['today_stats']; cs = summary['client_stats']; risk = summary['high_risk_today']
    except Exception as e:
        logger.error(f"admin_panel: {e}")
        ts = cs = {}; risk = '?'
    text = (
        f"🔐 *Админ-панель*\n\n"
        f"📊 Записей сегодня: *{ts.get('total','?')}* (активных: {ts.get('active','?')}, завершено: {ts.get('completed','?')})\n"
        f"💰 Выручка: *{format_price(ts['revenue']) if isinstance(ts.get('revenue'), int) else '?'}*\n\n"
        f"👥 Клиентов: *{cs.get('total','?')}* (+{cs.get('new_week','?')} за неделю)\n"
        f"⭐ Лояльных (5+): *{cs.get('loyal','?')}*\n"
        f"⚠️ Риск no-show сегодня: *{risk}*"
    )
    await query.edit_message_text(text, parse_mode='Markdown', reply_markup=KB.admin_main_keyboard())
    return ADMIN_MENU


@admin_only
async def admin_bookings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    parts     = query.data.split('_')
    page      = int(parts[-1]) if parts[-1].isdigit() else 0
    today_only = 'today' in query.data
    rows = await _bookings.get_admin_list(today_only, BOOKINGS_PER_PAGE, page * BOOKINGS_PER_PAGE)
    if not rows:
        await query.edit_message_text("Записей нет.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data='admin')]]))
        return ADMIN_MENU
    title = "📅 Сегодня:\n\n" if today_only else "📋 Предстоящие:\n\n"
    text  = title
    for b in rows:
        icon         = STATUS_ICONS.get(BookingStatus(b[9]), '❓')
        service_name = SERVICES.get(b[4], {}).get('name', b[4])
        master_name  = MASTERS.get(b[5], {}).get('name', b[5])
        text += f"{icon} #{b[0]} | {format_date_ru(b[6])} {b[7]}\n{service_name} | {master_name}\n\n"
    await query.edit_message_text(text, reply_markup=KB.admin_booking_list_keyboard(rows, page, len(rows)==BOOKINGS_PER_PAGE))
    return ADMIN_BOOKINGS


@admin_only
async def admin_manage_booking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    booking_id = int(query.data.replace('admin_booking_', ''))
    context.user_data['manage_id'] = booking_id
    b = await _bookings.get_by_id(booking_id)
    if not b:
        await query.edit_message_text("❌ Запись не найдена.", reply_markup=KB.back_button('back_admin_list', "🔙 К списку"))
        return ADMIN_BOOKINGS
    status_label = STATUS_LABELS.get(b.status, b.status)
    risk_label = ""
    if b.client_id:
        risk_label = f"\n⚠️ Риск no-show: {await _analytics.get_risk_label(b.client_id)}"
    text = (f"🔍 *Запись #{booking_id}*\n\n📋 {b.service_name}\n👩‍🎨 {b.master_name}\n"
            f"📅 {b.date} {b.time}\n👤 {b.user_name} | 📱 {b.phone or '—'}\n"
            f"💰 {format_price(b.price) if b.price else '—'}\n📌 {status_label}{risk_label}")
    await query.edit_message_text(text, parse_mode='Markdown',
                                   reply_markup=KB.admin_booking_manage_keyboard(b.status == BookingStatus.ACTIVE))
    return ADMIN_MANAGE_BOOKING


@admin_only
async def admin_update_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    booking_id = context.user_data.get('manage_id')
    if 'complete' in query.data:   new_status = BookingStatus.COMPLETED
    elif 'noshow' in query.data:   new_status = BookingStatus.NO_SHOW
    else:                          new_status = BookingStatus.CANCELLED
    await _bookings.update_status(booking_id, new_status)
    await log_admin_action(ADMIN_ID, f"status→{new_status.value}", f"Booking #{booking_id}")
    label = STATUS_LABELS.get(new_status, new_status.value)
    await query.edit_message_text(f"{label}: запись #{booking_id} обновлена.",
                                   reply_markup=KB.back_button('back_admin_list', "🔙 К списку"))
    return ADMIN_BOOKINGS


@admin_only
async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    text = "📊 *Статистика*\n\n"
    for period, name in [('today','Сегодня'),('week','Неделя'),('month','Месяц')]:
        st = await _bookings.get_stats(period)
        text += (f"*{name}:*\n  Всего: {st['total']} | Активных: {st['active']}\n"
                 f"  Завершено: {st['completed']} | Отмен: {st['cancelled']}\n"
                 f"  Выручка: {format_price(st['revenue'])}\n\n")
    cs = await _clients.get_stats()
    text += f"*Клиенты:*\n  Всего: {cs.get('total',0)} | Постоянных: {cs.get('loyal',0)}\n  Ср. визитов: {cs.get('avg_visits',0)}"
    await query.edit_message_text(text, parse_mode='Markdown', reply_markup=KB.back_button('admin', "🔙 Назад"))
    return ADMIN_MENU


@admin_only
async def admin_clients(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    stats = await _clients.get_stats()
    text = (f"👥 *Управление клиентами*\n\n📊 Всего: *{stats.get('total',0)}*\n"
            f"🆕 Новых сегодня: *{stats.get('new_today',0)}*\n📅 За неделю: *{stats.get('new_week',0)}*\n"
            f"🔄 Постоянных: *{stats.get('returning',0)}*\n⭐ Лояльных: *{stats.get('loyal',0)}*\n"
            f"📈 Среднее визитов: *{stats.get('avg_visits',0)}*")
    await query.edit_message_text(text, parse_mode='Markdown', reply_markup=KB.admin_clients_keyboard())
    return ADMIN_CLIENTS


@admin_only
async def admin_clients_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    page   = int(query.data.split('_')[-1])
    search = context.user_data.get('client_search')
    clients = await _clients.get_list(CLIENTS_PER_PAGE, page * CLIENTS_PER_PAGE, search)
    if not clients and page == 0:
        msg = "👥 Клиентов пока нет." if not search else f"🔍 Ничего не найдено по «{search}»."
        await query.edit_message_text(msg, reply_markup=KB.back_button('admin_clients'))
        return ADMIN_CLIENTS
    header = f"🔍 Результаты: «{search}»\n\n" if search else "👥 *Список клиентов*\n\n"
    text   = header
    for c in clients:
        text += f"👤 {c.full_name} | {c.phone or '—'} | {c.total_visits} визит(а)\n   {c.display_username}\n\n"
    await query.edit_message_text(text, parse_mode='Markdown',
                                   reply_markup=KB.clients_list_keyboard(clients, page, len(clients)==CLIENTS_PER_PAGE))
    return ADMIN_CLIENT_DETAIL


@admin_only
async def admin_client_detail(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    client_id = int(query.data.replace('client_detail_', ''))
    context.user_data['view_client_id'] = client_id
    c = await _clients.get_by_id(client_id)
    if not c:
        await query.edit_message_text("❌ Клиент не найден.", reply_markup=KB.back_button('clients_list_0'))
        return ADMIN_CLIENT_DETAIL
    last = c.last_visit[:10] if c.last_visit else "никогда"
    since = c.created_at[:10] if c.created_at else "—"
    notes = c.notes or "_заметок нет_"
    risk_label = await _analytics.get_risk_label(client_id)
    text = (f"👤 *{c.full_name}*\n\n🆔 TG ID: `{c.user_id}`\n📲 {c.display_username}\n"
            f"📱 {c.phone or 'не указан'}\n\n📅 Клиент с: {since}\n🕐 Последний визит: {last}\n"
            f"🔢 Всего визитов: {c.total_visits}\n⚠️ Риск no-show: {risk_label}\n\n📝 *Заметки:*\n{notes}")
    await query.edit_message_text(text, parse_mode='Markdown', reply_markup=KB.client_detail_keyboard(client_id))
    return ADMIN_CLIENT_DETAIL


@admin_only
async def admin_client_notes_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    client_id = int(query.data.replace('client_notes_', ''))
    context.user_data['edit_client_id'] = client_id
    c = await _clients.get_by_id(client_id)
    current = c.notes or "пока нет"
    await query.edit_message_text(
        f"✏️ *Заметки о {c.full_name}*\n\nТекущая:\n_{current}_\n\n"
        "Введите новый текст (или «-» чтобы очистить):", parse_mode='Markdown')
    return ADMIN_CLIENT_NOTES


async def admin_client_notes_save(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text      = update.message.text.strip()
    client_id = context.user_data.get('edit_client_id')
    if not client_id:
        await update.message.reply_text("⚠️ Ошибка сессии.")
        return ADMIN_CLIENTS
    notes = "" if text == "-" else text
    await _clients.update_notes(client_id, notes)
    await log_admin_action(ADMIN_ID, "client_notes", f"client_id={client_id}")
    c = await _clients.get_by_id(client_id)
    await update.message.reply_text(f"✅ Заметка для *{c.full_name}* сохранена.", parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("👤 К карточке", callback_data=f"client_detail_{client_id}")],
            [InlineKeyboardButton("👥 К списку",   callback_data='clients_list_0')],
        ]))
    return ADMIN_CLIENT_DETAIL


@admin_only
async def admin_clients_search_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    context.user_data.pop('client_search', None)
    await query.edit_message_text("🔍 *Поиск клиента*\n\nВведите имя, @username или телефон:", parse_mode='Markdown')
    return ADMIN_CLIENT_SEARCH


async def admin_clients_search_run(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q_text = update.message.text.strip()
    context.user_data['client_search'] = q_text
    clients = await _clients.get_list(CLIENTS_PER_PAGE, 0, q_text)
    if not clients:
        await update.message.reply_text(f"😔 По «{q_text}» ничего не найдено.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔍 Новый поиск", callback_data='clients_search')],
                                               [InlineKeyboardButton("🔙 Назад", callback_data='admin_clients')]]))
        return ADMIN_CLIENTS
    text = f"🔍 Найдено по «{q_text}»:\n\n"
    for c in clients: text += f"👤 {c.full_name} | {c.phone or '—'} | {c.total_visits} визит(а)\n\n"
    kb = [[InlineKeyboardButton(f"📝 {c.full_name}", callback_data=f"client_detail_{c.id}")] for c in clients]
    kb.append([InlineKeyboardButton("🔙 Назад", callback_data='admin_clients')])
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=InlineKeyboardMarkup(kb))
    return ADMIN_CLIENT_DETAIL


@admin_only
async def admin_broadcast_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    await query.edit_message_text(
        "📢 *Рассылка*\n\nВведите текст для всех клиентов. Поддерживается Markdown.\n\n⚠️ Сообщение получат ВСЕ пользователи.",
        parse_mode='Markdown', reply_markup=KB.back_button('admin', "🔙 Отмена"))
    return ADMIN_BROADCAST


async def admin_broadcast_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    from bot.db.base import BaseRepository
    repo = BaseRepository(DB_NAME)
    rows = await repo._fetchall("SELECT user_id FROM clients", ())
    user_ids = [r[0] for r in rows]
    await update.message.reply_text(f"📢 Начинаю рассылку для {len(user_ids)} пользователей...")
    notif = NotificationService(context.application)
    result = await notif.broadcast(user_ids, text)
    await update.message.reply_text(
        f"✅ Рассылка завершена:\n  Отправлено: {result['sent']}\n  Ошибок: {result['failed']}",
        reply_markup=KB.back_button('admin', "🔙 Назад в панель"))
    await log_admin_action(ADMIN_ID, "broadcast", f"sent={result['sent']}, failed={result['failed']}")
    return ADMIN_MENU
