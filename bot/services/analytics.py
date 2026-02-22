import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typing import Optional, Dict
from bot.config import DB_NAME, SERVICES, logger
from bot.db.clients  import ClientRepository
from bot.db.bookings import BookingRepository

class AnalyticsService:
    def __init__(self, db_name: str = None):
        name = db_name or DB_NAME
        self.clients  = ClientRepository(name)
        self.bookings = BookingRepository(name)

    async def get_no_show_probability(self, client_id: int) -> float:
        stats = await self.clients.get_cancellation_stats(client_id)
        total = stats['total']
        if total == 0: return 0.25
        probability = (stats['cancelled'] * 0.4 + stats['no_show'] * 1.0) / total
        return round(min(probability * 1.2, 0.95), 2)

    async def get_risk_label(self, client_id: int) -> str:
        p = await self.get_no_show_probability(client_id)
        if p < 0.2: return "🟢 Низкий"
        if p < 0.5: return "🟡 Средний"
        return "🔴 Высокий"

    async def suggest_upsell(self, client_id: int, current_service: str) -> Optional[str]:
        history = await self.clients.get_service_history(client_id)
        rules = {
            'haircut':  ('care',    "💆 Добавьте уход за волосами (+2 000₽)"),
            'coloring': ('styling', "💇 Укладка после окрашивания (+800₽)"),
            'care':     ('haircut', "✂️ Обновите стрижку (+1 500₽)"),
        }
        suggestion = rules.get(current_service)
        if suggestion and suggestion[0] not in history:
            return suggestion[1]
        return None

    async def get_dashboard_summary(self) -> Dict:
        today_stats  = await self.bookings.get_stats('today')
        client_stats = await self.clients.get_stats()
        today_rows   = await self.bookings.get_admin_list(today_only=True, per_page=50, offset=0)
        high_risk = 0
        for b in today_rows:
            client_id = b[15] if len(b) > 15 else None
            if client_id:
                prob = await self.get_no_show_probability(client_id)
                if prob >= 0.5: high_risk += 1
        return {'today_stats': today_stats, 'client_stats': client_stats, 'high_risk_today': high_risk}
