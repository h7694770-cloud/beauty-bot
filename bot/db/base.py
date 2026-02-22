import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import aiosqlite
from bot.config import DB_NAME, logger


class BaseRepository:
    def __init__(self, db_name: str = DB_NAME):
        self.db_name = db_name

    async def _execute(self, query: str, params: tuple = ()) -> aiosqlite.Cursor:
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(query, params)
            await db.commit()
            return cursor

    async def _fetchone(self, query: str, params: tuple = ()):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute(query, params) as cur:
                return await cur.fetchone()

    async def _fetchall(self, query: str, params: tuple = ()):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.execute(query, params) as cur:
                return await cur.fetchall()


async def run_migrations(db_name: str = DB_NAME):
    async with aiosqlite.connect(db_name) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      BIGINT  UNIQUE NOT NULL,
                username     TEXT,
                first_name   TEXT    NOT NULL,
                last_name    TEXT,
                phone        TEXT,
                created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_visit   TIMESTAMP,
                total_visits INTEGER DEFAULT 0,
                notes        TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id        INTEGER NOT NULL,
                user_name      TEXT,
                phone          TEXT,
                service        TEXT,
                master         TEXT,
                date           TEXT,
                time           TEXT,
                duration       INTEGER,
                status         TEXT    DEFAULT 'active',
                created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                cancelled_at   TIMESTAMP,
                completed_at   TIMESTAMP,
                reminder_sent  INTEGER   DEFAULT 0,
                price          INTEGER,
                client_id      INTEGER REFERENCES clients(id),
                payment_id     TEXT,
                payment_status TEXT    DEFAULT 'none'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS admin_logs (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_id   INTEGER,
                action     TEXT,
                details    TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS master_schedules (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                master_key  TEXT    NOT NULL,
                day_of_week INTEGER NOT NULL,
                is_working  BOOLEAN DEFAULT 1,
                start_time  TEXT    DEFAULT '10:00',
                end_time    TEXT    DEFAULT '19:00',
                break_start TEXT,
                break_end   TEXT,
                UNIQUE(master_key, day_of_week)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS schedule_exceptions (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                master_key     TEXT NOT NULL,
                exception_date TEXT NOT NULL,
                is_working     BOOLEAN,
                reason         TEXT,
                UNIQUE(master_key, exception_date)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS client_preferences (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id              BIGINT UNIQUE NOT NULL,
                reminder_1day        BOOLEAN DEFAULT 1,
                reminder_1hour       BOOLEAN DEFAULT 1,
                notification_channel TEXT    DEFAULT 'telegram'
            )
        """)
        for sql in [
            "ALTER TABLE bookings ADD COLUMN client_id     INTEGER",
            "ALTER TABLE bookings ADD COLUMN payment_id    TEXT",
            "ALTER TABLE bookings ADD COLUMN payment_status TEXT DEFAULT 'none'",
        ]:
            try:
                await db.execute(sql)
            except Exception:
                pass
        await db.execute("CREATE INDEX IF NOT EXISTS idx_bookings_user     ON bookings (user_id, status, date)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_bookings_master   ON bookings (master, date, status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_bookings_reminder ON bookings (status, date, reminder_sent)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_clients_user      ON clients  (user_id)")
        await db.commit()
    logger.info("✅ Миграции применены.")
