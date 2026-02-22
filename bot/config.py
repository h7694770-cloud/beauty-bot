import os
import logging
from dotenv import load_dotenv
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", 0))
PROXY_URL = os.getenv("PROXY_URL")
DB_NAME = os.getenv("DB_NAME", "beauty_studio.db")
PREPAYMENT_THRESHOLD = int(os.getenv("PREPAYMENT_THRESHOLD", 2000))
PREPAYMENT_PERCENT = int(os.getenv("PREPAYMENT_PERCENT", 50))
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)
SERVICES = {
    'haircut': {
        'name': '✂️ Стрижка', 'price': 1500, 'duration': 60,
        'description': 'Женская/мужская стрижка любой сложности'
    },
    'coloring': {
        'name': '🎨 Окрашивание', 'price': 3500, 'duration': 120,
        'description': 'Однотонное, сложное окрашивание'
    },
    'styling': {
        'name': '💇 Укладка', 'price': 800, 'duration': 30,
        'description': 'Повседневная и вечерняя укладка'
    },
    'care': {
        'name': '💆 Уход за волосами', 'price': 2000, 'duration': 45,
        'description': 'Лечение, восстановление, кератин'
    }
}

MASTERS = {
    'anna': {
        'name': '👩 Анна', 'specialty': 'Стрижки, окрашивание',
        'bio': 'Опыт 8 лет. Сертифицированный колорист.', 'works': ['haircut', 'coloring']
    },
    'maria': {
        'name': '👩‍🦰 Мария', 'specialty': 'Укладки, уход',
        'bio': 'Опыт 5 лет. Эксперт по кератину.', 'works': ['styling', 'care']
    },
    'elena': {
        'name': '👱‍♀️ Елена', 'specialty': 'Сложное окрашивание',
        'bio': 'Опыт 10 лет. Специалист по Airtouch.', 'works': ['coloring', 'haircut']
    }
}
TIME_SLOTS = ['10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00', '17:00', '18:00']
DEFAULT_TIME_SLOTS = TIME_SLOTS
STUDIO_NAME = "Beauty Studio"
STUDIO_ADDRESS = "ул. Красная, 42"
STUDIO_PHONE = "+7 (999) 123-45-67"