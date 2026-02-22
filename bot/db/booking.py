import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typing import Optional, List
from bot.db.bookings import BookingRepository
from bot.db.clients  import ClientRepository
from bot.config import SERVICES, MASTERS, MAX_ACTIVE_BOOKINGS, PREPAYMENT_THRESHOLD, DB_NAME, logger
from bot.models.schemas import BookingOut, SlotInfo
from bot.models.enums   import BookingStatus

class BookingService:
    def __init__(self, db_name: str = None):
        name = db_name or DB_NAME
        self.bookings = BookingRepository(name)
        self.clients  = ClientRepository(name)

    async def get_available_slots(self, master_key: str, date_str: str, service_duration: int) -> List[SlotInfo]:
        raw = await self.bookings.get_available_slots(master_key, date_str, service_duration)
        result = []
        for slot in raw:
            hour  = int(slot.split(':')[0])
            score = 100
            if service_duration >= 90 and 10 <= hour <= 12: score += 20
            elif service_duration <= 45 and 12 <= hour <= 14: score += 10
            result.append(SlotInfo(time=slot, score=score, is_recommended=(score>100),
                                   badge="⭐ Рекомендуем" if score>100 else None))
        return sorted(result, key=lambda s: s.score, reverse=True)

    async def get_date_load_map(self, master_key: str, days: int = 14) -> dict:
        from datetime import datetime, timedelta
        load = {}
        today = datetime.now()
        for i in range(days):
            d = (today + timedelta(days=i)).strftime('%Y-%m-%d')
            load[d] = await self.bookings.get_date_load(master_key, d)
        return load

    async def can_book(self, user_id: int) -> bool:
        active = await self.bookings.get_user_bookings(user_id, active_only=True)
        return len(active) < MAX_ACTIVE_BOOKINGS

    async def needs_prepayment(self, price: int) -> bool:
        return price > PREPAYMENT_THRESHOLD

    async def create(self, user_id: int, client_name: str, phone: str,
                     service: str, master: str, date: str, time: str,
                     client_id: Optional[int] = None) -> BookingOut:
        s = SERVICES[service]
        booking_id = await self.bookings.create(
            user_id=user_id, name=client_name, phone=phone,
            service=service, master=master, date=date, time=time,
            duration=s['duration'], price=s['price'], client_id=client_id,
        )
        if client_id:
            await self.clients.update_phone(user_id, phone)
            await self.clients.record_visit(user_id)
        logger.info(f"Новая запись #{booking_id}: user={user_id}, {service}, {date} {time}")
        return await self.bookings.get_by_id(booking_id)

    async def cancel(self, booking_id: int, user_id: Optional[int] = None) -> bool:
        return await self.bookings.cancel(booking_id, user_id)

    async def find_fast_slot(self, user_id: int, service_key: str):
        from datetime import datetime, timedelta
        duration = SERVICES[service_key]['duration']
        for i in range(14):
            date_str = (datetime.now() + timedelta(days=i)).strftime('%Y-%m-%d')
            for m_key, m_data in MASTERS.items():
                if service_key not in m_data.get('works', []): continue
                slots = await self.bookings.get_available_slots(m_key, date_str, duration)
                if slots:
                    return m_key, date_str, slots[0]
        return None
