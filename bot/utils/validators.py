import re

def validate_phone(phone: str) -> bool:
    """Проверка валидности номера телефона"""
    pattern = r'^\+?[0-9\s\-\(\)]{10,20}$'
    return bool(re.match(pattern, phone))

def format_phone(phone: str) -> str:
    """Форматирование номера телефона"""
    digits = re.sub(r'\D', '', phone)
    if len(digits) == 11 and digits[0] == '8':
        digits = '7' + digits[1:]
    if len(digits) == 10:
        digits = '7' + digits
    return f"+{digits}"

def validate_name(name: str) -> bool:
    """Проверка валидности имени"""
    return bool(name and len(name.strip()) >= 2 and re.match(r'^[a-zA-Zа-яА-Я\s\-]+$', name.strip()))

def clean_phone_for_url(phone: str) -> str:
    """Очистка телефона для URL (только цифры)"""
    return re.sub(r'\D', '', phone)