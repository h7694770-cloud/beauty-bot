import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from typing import Optional, List, Dict
from datetime import datetime, timedelta
import aiosqlite
from bot.db.base import BaseRepository
from bot.config import SERVICES, MASTERS, DEFAULT_TIME_SLOTS
from bot.models.schemas import BookingOut
from bot.models.enums import BookingStatus


class BookingRepository(BaseRepository):

    async def create(self, user_id: int, name: str, phone: str,
                     service: str, master: str, date: str, time: str,
                     duration: int, price: int,
                     client_id: Optional[int] = None,
                     payment_status: str = "none") -> int:
        async with aiosqlite.connect(self.db_name) as db:
            cur = await db.execute("""
                INSERT INTO bookings
                  (user_id, user_name, phone, service, master, date, time,
                   duration, price, client_id, payment_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (user_id, name, phone, service, master, date, time,
                  duration, price, client_id, payment_status))
            await db.commit()
            return cur.lastrowid

    async def cancel(self, booking_id: int, user_id: Optional[int] = None) -> bool:
        query = ("UPDATE bookings SET status='cancelled', cancelled_at=CURRENT_TIMESTAMP "
                 "WHERE id=? AND status='active'")
        params: list = [booking_id]
        if user_id is not None:
            query += " AND user_id=?"
            params.append(user_id)
        async with aiosqlite.connect(self.db_name) as db:
            cur = await db.execute(query, params)
            await db.commit()
            return cur.rowcount > 0

    async def update_status(self, booking_id: int, status: BookingStatus):
        field = "completed_at" if status == BookingStatus.COMPLETED else "cancelled_at"
        await self._execute(
            f"UPDATE bookings SET status=?, {field}=CURRENT_TIMESTAMP WHERE id=?",
            (status.value, booking_id)
        )

    async def mark_reminder_sent(self, booking_id: int):
        await self._execute("UPDATE bookings SET reminder_sent=1 WHERE id=?", (booking_id,))

    async def update_payment(self, booking_id: int, payment_id: str, status: str):
        await self._execute(
            "UPDATE bookings SET payment_id=?, payment_status=? WHERE id=?",
            (payment_id, status, booking_id)
        )

    async def get_by_id(self, booking_id: int) -> Optional[BookingOut]:
        row = await self._fetchone("SELECT * FROM bookings WHERE id=?", (booking_id,))
        return self._to_model(row) if row else None

    async def get_user_bookings(self, user_id: int, active_only: bool = True) -> List[BookingOut]:
        q = "SELECT * FROM bookings WHERE user_id=?"
        if active_only:
            q += " AND status='active' AND date >= date('now')"
        q += " ORDER BY date, time"
        rows = await self._fetchall(q, (user_id,))
        return [self._to_model(r) for r in rows]

    async def get_last(self, user_id: int) -> Optional[BookingOut]:
        row = await self._fetchone(
            "SELECT * FROM bookings WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,)
        )
        return self._to_model(row) if row else None

    async def get_admin_list(self, today_only: bool, per_page: int, offset: int) -> list:
        if today_only:
            q = "SELECT * FROM bookings WHERE date=date('now') ORDER BY time LIMIT ? OFFSET ?"
        else:
            q = "SELECT * FROM bookings WHERE date>=date('now') ORDER BY date,time LIMIT ? OFFSET ?"
        return await self._fetchall(q, (per_page, offset))

    async def check_duplicate(self, user_id: int, master: str, date: str, time: str) -> bool:
        row = await self._fetchone("""
            SELECT COUNT(*) FROM bookings
            WHERE status='active' AND date=? AND time=? AND (user_id=? OR master=?)
        """, (date, time, user_id, master))
        return (row[0] if row else 0) > 0

    async def get_due_reminders_1day(self) -> list:
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        return await self._fetchall("""
            SELECT b.*, c.user_id AS tg_id
            FROM bookings b LEFT JOIN clients c ON b.client_id = c.id
            WHERE b.date=? AND b.status='active' AND b.reminder_sent=0
        """, (tomorrow,))

    async def get_due_reminders_1hour(self) -> list:
        now    = datetime.now()
        target = (now + timedelta(hours=1)).strftime("%H:%M")
        today  = now.strftime("%Y-%m-%d")
        return await self._fetchall("""
            SELECT b.*, c.user_id AS tg_id
            FROM bookings b LEFT JOIN clients c ON b.client_id = c.id
            WHERE b.date=? AND b.time=? AND b.status='active' AND b.reminder_sent < 2
        """, (today, target))

    async def get_due_followups(self) -> list:
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        return await self._fetchall("""
            SELECT b.*, c.user_id AS tg_id
            FROM bookings b LEFT JOIN clients c ON b.client_id = c.id
            WHERE b.date=? AND b.status='completed'
        """, (yesterday,))

    async def get_stats(self, period: str = "month") -> Dict:
        filters = {
            "today": "date=date('now')",
            "week":  "date>=date('now','-7 days')",
            "month": "date>=date('now','-30 days')",
        }
        clause = filters.get(period, "1=1")
        row = await self._fetchone(f"""
            SELECT COUNT(*),
                SUM(CASE WHEN status='active'    THEN 1 ELSE 0 END),
                SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status='cancelled' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status='no_show'   THEN 1 ELSE 0 END),
                COALESCE(SUM(CASE WHEN status='completed' THEN price ELSE 0 END), 0)
            FROM bookings WHERE {clause}
        """)
        return {
            "total": row[0] or 0, "active": row[1] or 0, "completed": row[2] or 0,
            "cancelled": row[3] or 0, "no_show": row[4] or 0, "revenue": row[5] or 0,
        }

    async def get_available_slots(self, master_key: str, date_str: str,
                                   service_duration: int) -> List[str]:
        base_date   = datetime.strptime(date_str, "%Y-%m-%d")
        day_of_week = base_date.weekday()

        schedule = await self._fetchone("""
            SELECT is_working, start_time, end_time, break_start, break_end
            FROM master_schedules WHERE master_key=? AND day_of_week=?
        """, (master_key, day_of_week))

        exception = await self._fetchone("""
            SELECT is_working FROM schedule_exceptions
            WHERE master_key=? AND exception_date=?
        """, (master_key, date_str))

        is_working = True
        if exception is not None:
            is_working = bool(exception[0])
        elif schedule is not None:
            is_working = bool(schedule[0])

        if not is_working:
            return []

        if schedule and schedule[1] and schedule[2]:
            start_wh = datetime.combine(base_date, datetime.strptime(schedule[1], "%H:%M").time())
            end_wh   = datetime.combine(base_date, datetime.strptime(schedule[2], "%H:%M").time())
            break_s  = (datetime.combine(base_date, datetime.strptime(schedule[3], "%H:%M").time())
                        if schedule[3] else None)
            break_e  = (datetime.combine(base_date, datetime.strptime(schedule[4], "%H:%M").time())
                        if schedule[4] else None)
        else:
            start_wh = end_wh = break_s = break_e = None

        booked_rows = await self._fetchall("""
            SELECT time, duration FROM bookings
            WHERE master=? AND date=? AND status='active'
        """, (master_key, date_str))

        booked_intervals = []
        for t_str, dur in booked_rows:
            dur = dur or 60
            s = datetime.combine(base_date, datetime.strptime(t_str, "%H:%M").time())
            booked_intervals.append((s, s + timedelta(minutes=dur)))

        available = []
        now = datetime.now()

        if start_wh and end_wh:
            slot_dt = start_wh
            while slot_dt + timedelta(minutes=service_duration) <= end_wh:
                time_str = slot_dt.strftime("%H:%M")
                req_end  = slot_dt + timedelta(minutes=service_duration)
                if slot_dt > now:
                    in_break = break_s and break_e and slot_dt < break_e and req_end > break_s
                    overlap  = any(slot_dt < be and req_end > bs for bs, be in booked_intervals)
                    if not in_break and not overlap:
                        available.append(time_str)
                slot_dt += timedelta(minutes=30)
        else:
            for slot in DEFAULT_TIME_SLOTS:
                req_start = datetime.combine(base_date, datetime.strptime(slot, "%H:%M").time())
                req_end   = req_start + timedelta(minutes=service_duration)
                if req_start <= now:
                    continue
                overlap = any(req_start < be and req_end > bs for bs, be in booked_intervals)
                if not overlap:
                    available.append(slot)

        return available

    async def get_date_load(self, master_key: str, date_str: str) -> int:
        row = await self._fetchone("""
            SELECT COUNT(*) FROM bookings
            WHERE master=? AND date=? AND status='active'
        """, (master_key, date_str))
        return row[0] if row else 0

    @staticmethod
    def _to_model(r) -> BookingOut:
        return BookingOut(
            id=r[0], user_id=r[1], user_name=r[2], phone=r[3],
            service=r[4], master=r[5], date=r[6], time=r[7],
            duration=r[8], status=BookingStatus(r[9]),
            price=r[14],
            client_id=r[15] if len(r) > 15 else None,
            service_name=SERVICES.get(r[4], {}).get("name", r[4]),
            master_name =MASTERS.get(r[5], {}).get("name", r[5]),
        )
