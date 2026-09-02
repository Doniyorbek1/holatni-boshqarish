import aiosqlite
from datetime import date, timedelta

DB_NAME = "bot_database.db"

async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # resource_url ustuni qo'shildi
        await db.execute("""
            CREATE TABLE IF NOT EXISTS habits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                habit_type TEXT NOT NULL,
                check_in_time TEXT,
                required_energy TEXT,
                resource_url TEXT,         -- Yangi havola ustuni
                target_days INTEGER DEFAULT 30,
                is_active INTEGER DEFAULT 1,
                created_at DATE DEFAULT CURRENT_DATE
            )
        """)
        # Agar baza avval yaratilgan bo'lsa, ustunni qo'shib qo'yish (xavfsiz migratsiya)
        try:
            await db.execute("ALTER TABLE habits ADD COLUMN resource_url TEXT")
        except Exception:
            pass

        await db.execute("""
            CREATE TABLE IF NOT EXISTS habit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                habit_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                log_date DATE NOT NULL,
                status INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(habit_id, log_date)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS mood_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                mood_type TEXT NOT NULL,
                log_date DATE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

async def add_user(user_id: int, username: str, full_name: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, username, full_name) VALUES (?, ?, ?)",
            (user_id, username, full_name)
        )
        await db.commit()

# add_habit ga resource_url qo'shildi:
async def add_habit(user_id: int, title: str, habit_type: str, check_in_time: str = None, 
                    required_energy: str = None, target_days: int = 30, resource_url: str = None):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            """INSERT INTO habits 
               (user_id, title, habit_type, check_in_time, required_energy, target_days, resource_url) 
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, title, habit_type, check_in_time, required_energy, target_days, resource_url)
        )
        await db.commit()
        return cursor.lastrowid
    
async def get_user_habits(user_id: int, habit_type: str = None):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        if habit_type:
            cursor = await db.execute(
                "SELECT * FROM habits WHERE user_id = ? AND habit_type = ? AND is_active = 1",
                (user_id, habit_type)
            )
        else:
            cursor = await db.execute(
                "SELECT * FROM habits WHERE user_id = ? AND is_active = 1",
                (user_id,)
            )
        return await cursor.fetchall()

async def log_habit_status(habit_id: int, user_id: int, status: int, log_date: str = None):
    if not log_date:
        log_date = date.today().isoformat()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            """INSERT INTO habit_logs (habit_id, user_id, log_date, status)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(habit_id, log_date) DO UPDATE SET status = excluded.status""",
            (habit_id, user_id, log_date, status)
        )
        await db.commit()

async def log_mood(user_id: int, mood_type: str):
    today = date.today().isoformat()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO mood_logs (user_id, mood_type, log_date) VALUES (?, ?, ?)",
            (user_id, mood_type, today)
        )
        await db.commit()

# database.py dagi get_habit_stats funksiyasini shunga almashtiring:

async def get_habit_stats(user_id: int, days: int = 30):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        start_date = (date.today() - timedelta(days=days)).isoformat()
        
        cursor = await db.execute("""
            SELECT h.id, h.title, h.habit_type, h.target_days,
                   COUNT(CASE WHEN l.status IN (1, '1') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status IN (0, '0') THEN 1 END) as failed_count,
                   COUNT(l.id) as total_logged
            FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date >= ?
            WHERE h.user_id = ? AND h.is_active = 1
            GROUP BY h.id
        """, (start_date, user_id))
        return await cursor.fetchall()

# Alohida bitta odatni ID bo'yicha olish:
async def get_habit_by_id(habit_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM habits WHERE id = ?", (habit_id,))
        return await cursor.fetchone()

# Odatni safdan chiqarish (o'chirish):
async def deactivate_habit(habit_id: int, user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE habits SET is_active = 0 WHERE id = ? AND user_id = ?",
            (habit_id, user_id)
        )
        await db.commit()

# Bugun tasdiqlanmagan (belgilanmagan) faol skillarni olish:
async def get_unconfirmed_skills_for_today(today_str: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT h.* FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date = ?
            WHERE h.habit_type = 'skill' AND h.is_active = 1 AND l.id IS NULL
        """, (today_str,))
        return await cursor.fetchall()

# Foydalanuvchining ma'lum oydagi barcha odatlari bo'yicha hisoboti:
async def get_monthly_habit_data(user_id: int, start_date: str, end_date: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT h.id, h.title, h.habit_type, h.target_days,
                   COUNT(CASE WHEN l.status = 1 THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status = 0 THEN 1 END) as failed_count
            FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date >= ? AND l.log_date <= ?
            WHERE h.user_id = ? AND h.is_active = 1
            GROUP BY h.id
        """, (start_date, end_date, user_id))
        return await cursor.fetchall()

# Barcha faol foydalanuvchilar ro'yxatini olish (oylik yuborish uchun):
async def get_all_users():
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT DISTINCT user_id, full_name FROM users")
        return await cursor.fetchall()