from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from typing import List, Optional

def main_menu_keyboard(has_bookings=False, is_admin=False):
    """Главное меню"""
    buttons = [
        [InlineKeyboardButton("📅 Записаться", callback_data='book')],
        [InlineKeyboardButton("⚡ Быстрая запись", callback_data='fast_book')],
    ]
    if has_bookings:
        buttons.append([InlineKeyboardButton("📋 Мои записи", callback_data='my_bookings')])
    buttons.append([InlineKeyboardButton("ℹ️ Информация", callback_data='services')])
    if is_admin:
        buttons.append([InlineKeyboardButton("🔐 Админ", callback_data='admin')])
    return InlineKeyboardMarkup(buttons)

def services_keyboard(services):
    """Клавиатура выбора услуг"""
    buttons = [[InlineKeyboardButton(s['name'], callback_data=f"service_{k}")] 
               for k, s in services.items()]
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='back_to_start')])
    return InlineKeyboardMarkup(buttons)

def masters_keyboard(available):
    """Клавиатура выбора мастеров"""
    buttons = [[InlineKeyboardButton(m['name'], callback_data=f"master_{k}")] 
               for k, m in available]
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='back_services')])
    return InlineKeyboardMarkup(buttons)

def dates_keyboard(load_map=None):
    """Клавиатура выбора дат"""
    from datetime import datetime, timedelta
    buttons = []
    for i in range(14):
        date = datetime.now() + timedelta(days=i)
        date_str = date.strftime("%Y-%m-%d")
        display = date.strftime("%d.%m")
        indicator = ""
        if load_map:
            load = load_map.get(date_str, 0)
            if load == 0:
                indicator = " 🟢"
            elif load < 3:
                indicator = " 🟡"
            else:
                indicator = " 🔴"
        buttons.append([InlineKeyboardButton(f"{display}{indicator}", callback_data=f"date_{date_str}")])
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='back_masters')])
    return InlineKeyboardMarkup(buttons)

def times_keyboard(slots):
    """Клавиатура выбора времени"""
    buttons = []
    row = []
    for i, slot in enumerate(slots):
        time_str = slot['time'] if isinstance(slot, dict) else slot.time
        rec = " ⭐" if (slot.get('is_recommended') if isinstance(slot, dict) else slot.is_recommended) else ""
        row.append(InlineKeyboardButton(f"{time_str}{rec}", callback_data=f"time_{time_str}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='back_date')])
    return InlineKeyboardMarkup(buttons)

def confirm_keyboard():
    """Клавиатура подтверждения"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Подтвердить", callback_data='confirm')],
        [InlineKeyboardButton("❌ Отменить", callback_data='cancel')],
    ])

def my_bookings_keyboard(bookings):
    """Клавиатура моих записей"""
    buttons = []
    for b in bookings:
        buttons.append([InlineKeyboardButton(f"❌ Отменить #{b.id}", callback_data=f"cancel_booking_{b.id}")])
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='back_to_start')])
    return InlineKeyboardMarkup(buttons)

def cancel_confirm_keyboard(booking_id):
    """Подтверждение отмены"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Да, отменить", callback_data='confirm_cancel')],
        [InlineKeyboardButton("🔙 Нет, назад", callback_data='my_bookings')],
    ])

def back_button(callback_data='back_to_start', text="🔙 Назад"):
    """Кнопка назад"""
    return InlineKeyboardMarkup([[InlineKeyboardButton(text, callback_data=callback_data)]])

# ========== АДМИН КЛАВИАТУРЫ ==========

def admin_main_keyboard():
    """Главное меню админа"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Все записи", callback_data='admin_bookings_0')],
        [InlineKeyboardButton("📅 Сегодня", callback_data='admin_today_0')],
        [InlineKeyboardButton("📊 Статистика", callback_data='admin_stats')],
        [InlineKeyboardButton("👥 Клиенты", callback_data='admin_clients')],
        [InlineKeyboardButton("📢 Рассылка", callback_data='admin_broadcast')],
        [InlineKeyboardButton("🔙 Выйти", callback_data='back_to_start')],
    ])

def admin_booking_list_keyboard(rows, page, has_more):
    """Список записей для админа"""
    buttons = []
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"admin_bookings_{page-1}"))
    nav.append(InlineKeyboardButton(f"📄 {page+1}", callback_data='noop'))
    if has_more:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"admin_bookings_{page+1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='admin')])
    return InlineKeyboardMarkup(buttons)

def admin_booking_manage_keyboard(is_active):
    """Управление записью"""
    buttons = []
    if is_active:
        buttons.append([InlineKeyboardButton("✅ Завершена", callback_data='admin_complete')])
        buttons.append([InlineKeyboardButton("⚠️ Не пришёл", callback_data='admin_noshow')])
        buttons.append([InlineKeyboardButton("❌ Отменить", callback_data='admin_cancel')])
    buttons.append([InlineKeyboardButton("🔙 К списку", callback_data='back_admin_list')])
    return InlineKeyboardMarkup(buttons)

def admin_clients_keyboard():
    """Меню клиентов"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Список", callback_data='clients_list_0')],
        [InlineKeyboardButton("🔍 Поиск", callback_data='clients_search')],
        [InlineKeyboardButton("🔙 Назад", callback_data='admin')],
    ])

def clients_list_keyboard(clients, page, has_more):
    """Список клиентов"""
    buttons = []
    for c in clients:
        buttons.append([InlineKeyboardButton(f"👤 {c.full_name}", callback_data=f"client_detail_{c.id}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"clients_list_{page-1}"))
    if has_more:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"clients_list_{page+1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton("🔙 Назад", callback_data='admin_clients')])
    return InlineKeyboardMarkup(buttons)

def client_detail_keyboard(client_id):
    """Карточка клиента"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Заметки", callback_data=f"client_notes_{client_id}")],
        [InlineKeyboardButton("🔙 К списку", callback_data='clients_list_0')],
    ])