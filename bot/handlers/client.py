import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from telegram import Update, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler

from bot.config import SERVICES, MASTERS, STUDIO_NAME, STUDIO_ADDRESS, STUDIO_PHONE, ADMIN_ID, DB_NAME, logger
from bot.db.clients  import ClientRepository
from bot.db.bookings import BookingRepository
from bot.services.booking   import BookingService
from bot.services.analytics import AnalyticsService
from bot.utils.validators   import validate_name, validate_phone, format_phone, clean_phone_for_url
from bot.utils.formatters   import format_date_ru, format_price
from bot.utils               import keyboards as KB
from bot.handlers.base       import rate_limit, safe_answer
from bot.main_states import (
    MAIN_MENU, SELECT_SERVICE, SELECT_MASTER, SELECT_DATE, SELECT_TIME,
    GET_NAME, GET_PHONE, CONFIRM, MY_BOOKINGS, CANCEL_CONFIRM, FAST_BOOK, FAST_CONFIRM,
)

_clients     = ClientRepository(DB_NAME)
_bookings    = BookingRepository(DB_NAME)
_booking_svc = BookingService(DB_NAME)
_analytics   = AnalyticsService(DB_NAME)


@rate_limit(max_calls=20, period=60)
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    context.user_data.clear()
    try:
        client_id = await _clients.upsert(user_id=user.id, username=user.username,
                                           first_name=user.first_name or "—", last_name=user.last_name)
        context.user_data['client_id'] = client_id
    except Exception as e:
        logger.error(f"start: upsert failed: {e}")
    try:
        active = await _bookings.get_user_bookings(user.id, active_only=True)
    except Exception:
        active = []
    text = (f"✨ *Добро пожаловать в {STUDIO_NAME}*!\n\n"
            f"📍 {STUDIO_ADDRESS}\n📞 {STUDIO_PHONE}\n\n_Выберите действие:_")
    markup = KB.main_menu_keyboard(bool(active), user.id == ADMIN_ID)
    if update.message:
        await update.message.reply_text(text, reply_markup=markup, parse_mode='Markdown')
    else:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode='Markdown')
    return MAIN_MENU


async def show_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    if query.data == 'services':
        text = "💅 *Наши услуги*\n\n" + "".join(
            f"*{s['name']}*\n📝 {s['description']}\n💰 {format_price(s['price'])} | ⏱ {s['duration']} мин\n\n"
            for s in SERVICES.values())
        markup = KB.back_button('back_to_start')
    elif query.data == 'masters':
        text = "👩‍🎨 *Наши мастера*\n\n" + "".join(
            f"*{m['name']}*\n🎯 {m['specialty']}\n📋 {m['bio']}\n\n" for m in MASTERS.values())
        markup = KB.back_button('back_to_start')
    else:
        text = (f"📍 *{STUDIO_NAME}*\n🗺 {STUDIO_ADDRESS}\n📞 `{STUDIO_PHONE}`\n\n"
                "🕐 Пн-Пт: 10:00–19:00\n🕐 Сб: 10:00–17:00\n🕐 Вс: Выходной")
        clean = clean_phone_for_url(STUDIO_PHONE)
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("📞 Позвонить", url=f"tel:{clean}")],
                                        [InlineKeyboardButton("🔙 Назад", callback_data='back_to_start')]])
    await query.edit_message_text(text, parse_mode='Markdown', reply_markup=markup)
    return MAIN_MENU


async def show_services_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    if not await _booking_svc.can_book(update.effective_user.id):
        await query.edit_message_text(
            "❌ У вас уже 3 активные записи. Отмените одну, чтобы добавить новую.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📋 Мои записи", callback_data='my_bookings')],
                [InlineKeyboardButton("🔙 Назад", callback_data='back_to_start')],
            ]))
        return MAIN_MENU
    await query.edit_message_text("✨ *Шаг 1/5: Выберите услугу*",
                                   parse_mode='Markdown', reply_markup=KB.services_keyboard(SERVICES))
    return SELECT_SERVICE


async def select_master(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    if query.data.startswith('service_'):
        context.user_data['service'] = query.data.replace('service_', '')
    service_key = context.user_data.get('service')
    if not service_key or service_key not in SERVICES:
        await query.edit_message_text("⚠️ Выберите услугу заново.")
        return await show_services_selection(update, context)
    service   = SERVICES[service_key]
    available = [(k, m) for k, m in MASTERS.items() if service_key in m.get('works', [])]
    if not available:
        await query.edit_message_text(f"😔 Для «{service['name']}» нет мастеров.",
                                       reply_markup=KB.back_button('back_to_start'))
        return SELECT_SERVICE
    upsell = None
    client_id = context.user_data.get('client_id')
    if client_id:
        upsell = await _analytics.suggest_upsell(client_id, service_key)
    text = f"✨ *Шаг 2/5: Выберите мастера*\n\n✂️ {service['name']}"
    if upsell: text += f"\n\n💡 *Совет:* {upsell}"
    await query.edit_message_text(text, parse_mode='Markdown', reply_markup=KB.masters_keyboard(available))
    return SELECT_MASTER


async def select_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    if query.data.startswith('master_'):
        context.user_data['master'] = query.data.replace('master_', '')
    master_key = context.user_data.get('master', '')
    try:
        load_map = await _booking_svc.get_date_load_map(master_key)
    except Exception:
        load_map = {}
    await query.edit_message_text(
        "✨ *Шаг 3/5: Выберите дату*\n\n🟢 Много мест  🟡 1–2 места  🔴 Нет мест",
        parse_mode='Markdown', reply_markup=KB.dates_keyboard(load_map=load_map))
    return SELECT_DATE


async def select_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    if query.data.startswith('date_'):
        context.user_data['date'] = query.data.replace('date_', '')
    service_key = context.user_data.get('service')
    master_key  = context.user_data.get('master')
    date_str    = context.user_data.get('date')
    if not all([service_key, master_key, date_str]):
        await query.edit_message_text("⚠️ Данные потеряны. Начните заново /start")
        return ConversationHandler.END
    try:
        slot_infos = await _booking_svc.get_available_slots(master_key, date_str, SERVICES[service_key]['duration'])
    except Exception as e:
        logger.error(f"select_time: {e}")
        await query.edit_message_text("⚠️ Не удалось загрузить слоты.", reply_markup=KB.back_button('back_date', "🔙 К датам"))
        return SELECT_DATE
    if not slot_infos:
        await query.edit_message_text(f"😔 На {format_date_ru(date_str)} нет свободного времени.",
                                       reply_markup=KB.back_button('back_date', "🔙 К датам"))
        return SELECT_DATE
    slots_dict = [{'time': s.time, 'is_recommended': s.is_recommended} for s in slot_infos]
    hint = "\n\n⭐ — оптимальное время" if any(s.is_recommended for s in slot_infos) else ""
    await query.edit_message_text(f"✨ *Шаг 4/5: Выберите время*\n📅 {format_date_ru(date_str)}{hint}",
                                   parse_mode='Markdown', reply_markup=KB.times_keyboard(slots_dict))
    return SELECT_TIME


async def get_client_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    if query.data.startswith('time_'):
        context.user_data['time'] = query.data.replace('time_', '')
    await query.edit_message_text("✨ *Шаг 5/5: Контактные данные*\n\nВведите ваше имя:", parse_mode='Markdown')
    return GET_NAME


async def get_client_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if not validate_name(name):
        await update.message.reply_text("❌ Введите корректное имя (минимум 2 символа).")
        return GET_NAME
    context.user_data['client_name'] = name
    markup = ReplyKeyboardMarkup([[KeyboardButton("📱 Отправить контакт", request_contact=True)]],
                                  resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text(f"👋 {name}, введите номер телефона или нажмите кнопку:", reply_markup=markup)
    return GET_PHONE


async def process_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.contact:
        phone = update.message.contact.phone_number
    else:
        phone = update.message.text.strip()
        if not validate_phone(phone):
            await update.message.reply_text("❌ Неверный формат. Пример: +7 999 123-45-67",
                                             reply_markup=ReplyKeyboardRemove())
            return GET_PHONE
    context.user_data['phone'] = format_phone(phone)
    s = SERVICES[context.user_data['service']]
    m = MASTERS[context.user_data['master']]
    text = (f"📋 *Проверьте данные:*\n\n✂️ {s['name']}\n👩‍🎨 {m['name']}\n"
            f"📅 {format_date_ru(context.user_data['date'])}\n⏰ {context.user_data['time']}\n"
            f"👤 {context.user_data['client_name']}\n📱 {context.user_data['phone']}\n"
            f"💰 {format_price(s['price'])}\n\nВсё верно?")
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=ReplyKeyboardRemove())
    await update.message.reply_text("👇", reply_markup=KB.confirm_keyboard())
    return CONFIRM


async def save_booking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    if query.data not in ('confirm', 'fast_confirm'):
        await query.edit_message_text("❌ Запись отменена.", reply_markup=KB.back_button('back_to_start', "🏠 Главное меню"))
        context.user_data.clear()
        return ConversationHandler.END
    try:
        user_id    = update.effective_user.id
        master_key = context.user_data['master']
        date_str   = context.user_data['date']
        time_str   = context.user_data['time']
        if await _bookings.check_duplicate(user_id, master_key, date_str, time_str):
            await query.edit_message_text("⚠️ На это время уже есть запись.", reply_markup=KB.back_button('back_to_start', "🏠 Главное меню"))
            return ConversationHandler.END
        booking = await _booking_svc.create(
            user_id=user_id, client_name=context.user_data['client_name'],
            phone=context.user_data['phone'], service=context.user_data['service'],
            master=master_key, date=date_str, time=time_str, client_id=context.user_data.get('client_id'),
        )
        s = SERVICES[context.user_data['service']]
        await query.edit_message_text(
            f"🎉 *Запись #{booking.id} подтверждена!*\n\n"
            f"📅 {format_date_ru(date_str)} в {time_str}\n✂️ {s['name']}\n"
            f"👩‍🎨 {MASTERS[master_key]['name']}\n\nЖдём вас в {STUDIO_NAME}! 💕",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📋 Мои записи",   callback_data='my_bookings')],
                [InlineKeyboardButton("🏠 Главное меню", callback_data='back_to_start')],
            ]))
        try:
            await context.bot.send_message(ADMIN_ID,
                f"🔔 *Новая запись #{booking.id}*\n"
                f"👤 {context.user_data['client_name']} ({context.user_data['phone']})\n"
                f"✂️ {s['name']} | {MASTERS[master_key]['name']}\n"
                f"📅 {format_date_ru(date_str)} в {time_str}", parse_mode='Markdown')
        except Exception: pass
        context.user_data.clear()
    except Exception as e:
        logger.error(f"save_booking: {e}", exc_info=True)
        await query.edit_message_text("❌ Ошибка при сохранении. Позвоните нам: " + STUDIO_PHONE,
                                       reply_markup=KB.back_button('back_to_start', "🏠 Главное меню"))
    return ConversationHandler.END


async def my_bookings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    bookings = await _bookings.get_user_bookings(update.effective_user.id, active_only=True)
    if not bookings:
        await query.edit_message_text("📋 У вас нет активных записей.", reply_markup=KB.back_button('back_to_start'))
        return MAIN_MENU
    text = "📋 *Ваши активные записи:*\n\n"
    for b in bookings:
        text += f"🆔 #{b.id} | {format_date_ru(b.date)} в {b.time}\n✂️ {b.service_name} | {b.master_name}\n\n"
    await query.edit_message_text(text, parse_mode='Markdown', reply_markup=KB.my_bookings_keyboard(bookings))
    return MY_BOOKINGS


async def confirm_cancel_booking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    booking_id = int(query.data.replace('cancel_booking_', ''))
    context.user_data['cancel_id'] = booking_id
    await query.edit_message_text(f"❓ Отменить запись #{booking_id}?", reply_markup=KB.cancel_confirm_keyboard(booking_id))
    return CANCEL_CONFIRM


async def process_cancel_booking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    booking_id = context.user_data.get('cancel_id')
    success = await _bookings.cancel(booking_id, update.effective_user.id)
    if success:
        try: await context.bot.send_message(ADMIN_ID, f"⚠️ Клиент отменил запись #{booking_id}")
        except Exception: pass
        await query.edit_message_text(f"✅ Запись #{booking_id} отменена.", reply_markup=KB.back_button('back_to_start', "🏠 Главное меню"))
    else:
        await query.edit_message_text("❌ Не удалось отменить.", reply_markup=KB.back_button('back_to_start'))
    return MAIN_MENU


async def fast_book_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    last = await _bookings.get_last(update.effective_user.id)
    if not last:
        await query.edit_message_text("⚡ У вас ещё не было записей.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📅 Записаться", callback_data='book')],
                                               [InlineKeyboardButton("🔙 Назад", callback_data='back_to_start')]]))
        return MAIN_MENU
    context.user_data.update({'client_name': last.user_name, 'phone': last.phone})
    await query.edit_message_text(
        f"⚡ *Быстрая запись*\n👤 {last.user_name} | 📱 {last.phone}\n\nВыберите услугу:",
        parse_mode='Markdown', reply_markup=KB.services_keyboard(SERVICES))
    return FAST_BOOK


async def fast_book_service(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await safe_answer(query)
    service_key = query.data.replace('fast_service_', '').replace('service_', '')
    context.user_data['service'] = service_key
    result = await _booking_svc.find_fast_slot(update.effective_user.id, service_key)
    if not result:
        await query.edit_message_text("😔 Нет свободного времени на 2 недели.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📅 Обычная запись", callback_data='book')],
                                               [InlineKeyboardButton("🔙 Меню", callback_data='back_to_start')]]))
        return MAIN_MENU
    m_key, date_str, time_str = result
    context.user_data.update({'master': m_key, 'date': date_str, 'time': time_str})
    s = SERVICES[service_key]
    await query.edit_message_text(
        f"⚡ *Быстрая запись*\n\n✂️ {s['name']}\n👩‍🎨 {MASTERS[m_key]['name']}\n"
        f"📅 {format_date_ru(date_str)} в {time_str}\n💰 {format_price(s['price'])}\n\nПодтвердить?",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ Да", callback_data='fast_confirm')],
                                           [InlineKeyboardButton("🔙 Отмена", callback_data='back_to_start')]]))
    return FAST_CONFIRM
async def back_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from bot.handlers.admin import admin_panel, admin_bookings, admin_clients
    query = update.callback_query
   
    
    data = query.data
    routes = {
        'back_to_start':   start,
        'back_services':   show_services_selection,
        'back_masters':    select_master,
        'back_date':       select_date,
        'back_admin_list': admin_bookings,
        'admin':           admin_panel,
        'admin_clients':   admin_clients,
        'my_bookings':     my_bookings,
        'fast_book':       fast_book_start,
    }
    
    handler = routes.get(data, start)
    return await handler(update, context)
    return await handler(update, context)
async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    if update.message:
        await update.message.reply_text("❌ Операция прервана.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END
