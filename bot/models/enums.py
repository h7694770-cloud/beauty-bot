from enum import Enum

class BookingStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"

class ServiceKey(str, Enum):
    HAIRCUT = "haircut"
    COLORING = "coloring"
    STYLING = "styling"
    CARE = "care"

class NotificationChannel(str, Enum):
    TELEGRAM = "telegram"
    SMS = "sms"

STATUS_LABELS = {
    BookingStatus.ACTIVE: "🟢 Активна",
    BookingStatus.COMPLETED: "✅ Завершена",
    BookingStatus.CANCELLED: "❌ Отменена",
    BookingStatus.NO_SHOW: "⚠️ Не пришёл",
}

STATUS_ICONS = {
    BookingStatus.ACTIVE: "🟢",
    BookingStatus.COMPLETED: "✅",
    BookingStatus.CANCELLED: "❌",
    BookingStatus.NO_SHOW: "⚠️",
}