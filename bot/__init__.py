# Validators and formatters are safe to import without external deps.
# keyboards requires python-telegram-bot — import it explicitly where needed.
# from bot.utils.validators import validate_phone, format_phone, validate_name, clean_phone_for_url
# from bot.utils.formatters import format_date_ru, format_price, format_duration, format_datetime_short

__all__ = [
    # "validate_phone", "format_phone", "validate_name", "clean_phone_for_url",
    # "format_date_ru", "format_price", "format_duration", "format_datetime_short",
]
