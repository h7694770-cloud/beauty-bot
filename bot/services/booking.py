import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typing import Optional, List
from datetime import datetime, timedelta
from bot.config import DB_NAME, SERVICES, DEFAULT_TIME_SLOTS
from bot.db.bookings import BookingRepository
from bot.db.clients import ClientRepository

class BookingService:
    def __init__(self, db_name: str = DB_NAME):
        self.db_name = db_name
        self.bookings = BookingRepository(db_name)
        self.clients = ClientRepository(db_name)

    async def can_book(self, user_id: int) -> bool:
        """Проверка: может ли пользователь создать новую запись (макс 3 активных)"""
        active = await self.bookings.get_user_bookings(user_id, active_only=True)
        return len(active) < 3

    async def create(self, user_id: int, client_name: str, phone: str,
                     service: str, master: str, date: str, time: str,
                     client_id: Optional[int] = None) -> object:
        """Создание записи"""
        s = SERVICES[service]
        booking_id = await self.bookings.create(
            user_id=user_id,
            name=client_name,
            phone=phone,
            service=service,
            master=master,
            date=date,
            time=time,
            duration=s['duration'],
            price=s['price'],
            client_id=client_id
        )
        if client_id:
            await self.clients.record_visit(user_id)
        
        return type('Booking', (), {'id': booking_id})()

    async def get_date_load_map(self, master_key: str) -> dict:
        """Получить загруженность дат для отображения"""
        return {}

    async def get_available_slots(self, master_key: str, date_str: str, 
                                   duration: int) -> List[object]:
        """Получить доступные слоты времени"""
        slots = await self.bookings.get_available_slots(master_key, date_str, duration)
        result = []
        for i, slot in enumerate(slots):
            is_rec = i == 0
            result.append(type('SlotInfo', (), {
                'time': slot,
                'is_recommended': is_rec
            })())
        return result

    async def find_fast_slot(self, user_id: int, service_key: str) -> Optional[tuple]:
        """Найти ближайший свободный слот для быстрой записи"""
        from bot.config import MASTERS
        
        service = SERVICES.get(service_key)
        if not service:
            return None
        
        for day_offset in range(14):
            date_obj = datetime.now() + timedelta(days=day_offset)
            date_str = date_obj.strftime("%Y-%m-%d")
            
            for master_key, master_info in MASTERS.items():
                if service_key not in master_info.get('works', []):
                    continue
                
                slots = await self.bookings.get_available_slots(
                    master_key, date_str, service['duration']
                )
                if slots:
                    return (master_key, date_str, slots[0])
        
        return None