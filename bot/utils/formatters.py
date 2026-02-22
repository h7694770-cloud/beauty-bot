from datetime import datetime

def format_date_ru(date_obj) -> str:
    """Форматирование даты на русском"""
    if isinstance(date_obj, str):
        date_obj = datetime.fromisoformat(date_obj)
    months = ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 
              'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']
    return f"{date_obj.day} {months[date_obj.month-1]}"

def format_price(price: float) -> str:
    """Форматирование цены"""
    return f"{price:,.0f} ₽".replace(',', ' ')

def format_duration(minutes: int) -> str:
    """Форматирование длительности"""
    if minutes < 60:
        return f"{minutes} мин"
    hours = minutes // 60
    mins = minutes % 60
    if mins == 0:
        return f"{hours} ч"
    return f"{hours} ч {mins} мин"

def format_datetime_short(dt) -> str:
    """Краткое форматирование даты-времени"""
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return dt.strftime("%d.%m %H:%M")