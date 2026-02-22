import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typing import Optional, List, Dict
import aiosqlite
from bot.db.base import BaseRepository
from bot.models.schemas import ClientOut


class ClientRepository(BaseRepository):

    async def upsert(self, user_id: int, username: Optional[str],
                     first_name: str, last_name: Optional[str],
                     phone: Optional[str] = None) -> int:
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute("""
                INSERT INTO clients (user_id, username, first_name, last_name, phone)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username   = excluded.username,
                    first_name = excluded.first_name,
                    last_name  = excluded.last_name,
                    phone      = COALESCE(excluded.phone, clients.phone)
            """, (user_id, username, first_name, last_name, phone))
            await db.commit()
            async with db.execute("SELECT id FROM clients WHERE user_id = ?", (user_id,)) as cur:
                row = await cur.fetchone()
            return row[0] if row else 0

    async def get_by_user_id(self, user_id: int) -> Optional[ClientOut]:
        row = await self._fetchone("SELECT * FROM clients WHERE user_id = ?", (user_id,))
        return self._to_model(row) if row else None

    async def get_by_id(self, client_id: int) -> Optional[ClientOut]:
        row = await self._fetchone("SELECT * FROM clients WHERE id = ?", (client_id,))
        return self._to_model(row) if row else None

    async def update_phone(self, user_id: int, phone: str):
        await self._execute("UPDATE clients SET phone = ? WHERE user_id = ?", (phone, user_id))

    async def update_notes(self, client_id: int, notes: str):
        await self._execute("UPDATE clients SET notes = ? WHERE id = ?", (notes, client_id))

    async def record_visit(self, user_id: int):
        await self._execute("""
            UPDATE clients
            SET total_visits = total_visits + 1, last_visit = CURRENT_TIMESTAMP
            WHERE user_id = ?
        """, (user_id,))

    async def get_list(self, per_page: int, offset: int,
                       search: Optional[str] = None) -> List[ClientOut]:
        if search:
            like = f"%{search}%"
            rows = await self._fetchall("""
                SELECT * FROM clients
                WHERE first_name LIKE ? OR last_name LIKE ? OR username LIKE ? OR phone LIKE ?
                ORDER BY last_visit DESC, created_at DESC LIMIT ? OFFSET ?
            """, (like, like, like, like, per_page, offset))
        else:
            rows = await self._fetchall("""
                SELECT * FROM clients
                ORDER BY last_visit DESC, created_at DESC LIMIT ? OFFSET ?
            """, (per_page, offset))
        return [self._to_model(r) for r in rows]

    async def get_stats(self) -> Dict:
        row = await self._fetchone("""
            SELECT
                COUNT(*),
                SUM(CASE WHEN date(created_at) = date('now') THEN 1 ELSE 0 END),
                SUM(CASE WHEN date(created_at) >= date('now','-7 days') THEN 1 ELSE 0 END),
                SUM(CASE WHEN total_visits > 1 THEN 1 ELSE 0 END),
                SUM(CASE WHEN total_visits >= 5 THEN 1 ELSE 0 END),
                AVG(total_visits)
            FROM clients
        """)
        if not row:
            return {}
        return {
            "total": row[0] or 0, "new_today": row[1] or 0, "new_week": row[2] or 0,
            "returning": row[3] or 0, "loyal": row[4] or 0, "avg_visits": round(row[5] or 0, 1),
        }

    async def get_cancellation_stats(self, client_id: int) -> Dict:
        row = await self._fetchone("""
            SELECT COUNT(*),
                   SUM(CASE WHEN status='cancelled' THEN 1 ELSE 0 END),
                   SUM(CASE WHEN status='no_show'   THEN 1 ELSE 0 END),
                   SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END)
            FROM bookings WHERE client_id = ?
        """, (client_id,))
        if not row:
            return {"total": 0, "cancelled": 0, "no_show": 0, "completed": 0}
        return {"total": row[0], "cancelled": row[1], "no_show": row[2], "completed": row[3]}

    async def get_service_history(self, client_id: int) -> List[str]:
        rows = await self._fetchall(
            "SELECT DISTINCT service FROM bookings WHERE client_id=? AND status='completed'",
            (client_id,)
        )
        return [r[0] for r in rows]

    async def upsert_preferences(self, user_id: int, reminder_1day: bool = True,
                                  reminder_1hour: bool = True):
        await self._execute("""
            INSERT INTO client_preferences (user_id, reminder_1day, reminder_1hour)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                reminder_1day  = excluded.reminder_1day,
                reminder_1hour = excluded.reminder_1hour
        """, (user_id, int(reminder_1day), int(reminder_1hour)))

    async def get_preferences(self, user_id: int) -> Dict:
        row = await self._fetchone(
            "SELECT reminder_1day, reminder_1hour FROM client_preferences WHERE user_id=?",
            (user_id,)
        )
        if not row:
            return {"reminder_1day": True, "reminder_1hour": True}
        return {"reminder_1day": bool(row[0]), "reminder_1hour": bool(row[1])}

    @staticmethod
    def _to_model(row) -> ClientOut:
        return ClientOut(
            id=row[0], user_id=row[1], username=row[2],
            first_name=row[3], last_name=row[4], phone=row[5],
            created_at=str(row[6]) if row[6] else None,
            last_visit=str(row[7]) if row[7] else None,
            total_visits=row[8] or 0, notes=row[9],
        )
