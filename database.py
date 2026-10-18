import aiosqlite
from datetime import datetime, timedelta, timezone
import zoneinfo

try:
    TZ_GMT5 = zoneinfo.ZoneInfo("Asia/Tashkent")
except Exception:
    TZ_GMT5 = timezone(timedelta(hours=5))

TASHKENT_TZ = TZ_GMT5

def get_today_tashkent() -> str:
    return datetime.now(TZ_GMT5).date().isoformat()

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
                frequency TEXT DEFAULT 'every_day', -- Yangi chastota ustuni
                target_days INTEGER DEFAULT 30,
                is_active INTEGER DEFAULT 1,
                is_graduated INTEGER DEFAULT 0, -- Muddat to'lib yakunlanganlik holati
                created_at DATE DEFAULT CURRENT_DATE
            )
        """)
        # Agar baza avval yaratilgan bo'lsa, ustunlarni qo'shib qo'yish (xavfsiz migratsiya)
        try:
            await db.execute("ALTER TABLE habits ADD COLUMN resource_url TEXT")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE habits ADD COLUMN frequency TEXT DEFAULT 'every_day'")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE habits ADD COLUMN is_graduated INTEGER DEFAULT 0")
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

# add_habit ga resource_url va frequency qo'shildi:
async def add_habit(user_id: int, title: str, habit_type: str, check_in_time: str = None, 
                    required_energy: str = None, target_days: int = 30, resource_url: str = None,
                    frequency: str = "every_day"):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            """INSERT INTO habits 
               (user_id, title, habit_type, check_in_time, required_energy, target_days, resource_url, frequency) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, title, habit_type, check_in_time, required_energy, target_days, resource_url, frequency)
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

def is_habit_scheduled_for_date(habit, target_date = None) -> bool:
    """Odat bugun bajarilishi kerakmi yoki yo'qligini chastotasi bo'yicha aniqlaydi."""
    if target_date is None:
        target_date = datetime.now(TZ_GMT5).date()
    elif isinstance(target_date, str):
        target_date = datetime.fromisoformat(target_date).date()
    elif isinstance(target_date, datetime):
        target_date = target_date.date()

    freq = habit["frequency"] if ("frequency" in habit.keys() and habit["frequency"]) else "every_day"
    if freq == "every_day":
        return True
    
    weekday = target_date.weekday() # 0 = Dush, 1 = Sesh, 2 = Chor, 3 = Pay, 4 = Juma, 5 = Shan, 6 = Yaksh
    if freq == "odd_days":
        return weekday in (0, 2, 4) # Dushanba, Chorshanba, Juma
    elif freq == "even_days":
        return weekday in (1, 3, 5) # Seshanba, Payshanba, Shanba
    elif freq == "once_week":
        return weekday == 6 # Yakshanba kunlari
    elif freq == "alternate":
        created_str = habit["created_at"] if "created_at" in habit.keys() else None
        if created_str:
            try:
                created_d = datetime.fromisoformat(str(created_str)).date()
            except Exception:
                created_d = target_date
        else:
            created_d = target_date
        diff = (target_date - created_d).days
        return diff % 2 == 0
    return True

def get_habit_expected_target(habit, days_limit: int = None, start_date = None) -> int:
    """
    Odat chastotasi va muddatiga qarab kutilgan aniq bajarilishlar sonini hisoblaydi.
    Masalan: 30 kunda 'haftada 1 kun' (Yakshanba) bo'lsa -> 4 marta.
    """
    target_days = habit["target_days"] or 30
    if days_limit is not None:
        calc_days = min(days_limit, target_days)
    else:
        calc_days = target_days

    freq = habit["frequency"] if ("frequency" in habit.keys() and habit["frequency"]) else "every_day"
    if freq == "every_day":
        return calc_days

    if start_date is None:
        try:
            created_str = habit["created_at"] if "created_at" in habit.keys() else None
            start_date = datetime.fromisoformat(str(created_str)).date() if created_str else datetime.now(TZ_GMT5).date()
        except Exception:
            start_date = datetime.now(TZ_GMT5).date()
    elif isinstance(start_date, str):
        start_date = datetime.fromisoformat(start_date).date()
    elif isinstance(start_date, datetime):
        start_date = start_date.date()

    count = 0
    for i in range(calc_days):
        d = start_date + timedelta(days=i)
        if is_habit_scheduled_for_date(habit, d):
            count += 1
    return max(1, count)

async def get_graduating_habits(today_date = None):
    """Muddati to'lgan va hali yakuniy hisoboti berilmagan faol odatlarni aniqlaydi."""
    if today_date is None:
        today_date = datetime.now(TZ_GMT5).date()
    elif isinstance(today_date, str):
        today_date = datetime.fromisoformat(today_date).date()
    elif isinstance(today_date, datetime):
        today_date = today_date.date()

    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM habits WHERE is_active = 1 AND is_graduated = 0")
        habits = await cursor.fetchall()
        
        graduating = []
        for h in habits:
            try:
                created_str = h["created_at"]
                if not created_str:
                    continue
                created_d = datetime.fromisoformat(str(created_str)).date()
                target_days = h["target_days"] or 30
                if (today_date - created_d).days >= target_days:
                    graduating.append(h)
            except Exception:
                pass
        return graduating

async def mark_habit_graduated(habit_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE habits SET is_graduated = 1 WHERE id = ?", (habit_id,))
        await db.commit()

async def extend_habit(habit_id: int, user_id: int, days: int = None):
    today_str = get_today_tashkent()
    async with aiosqlite.connect(DB_NAME) as db:
        if days:
            await db.execute(
                "UPDATE habits SET created_at = ?, is_graduated = 0, target_days = ?, is_active = 1 WHERE id = ? AND user_id = ?",
                (today_str, days, habit_id, user_id)
            )
        else:
            await db.execute(
                "UPDATE habits SET created_at = ?, is_graduated = 0, is_active = 1 WHERE id = ? AND user_id = ?",
                (today_str, habit_id, user_id)
            )
        await db.commit()

async def archive_habit(habit_id: int, user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE habits SET is_active = 0, is_graduated = 1 WHERE id = ? AND user_id = ?",
            (habit_id, user_id)
        )
        await db.commit()

async def get_habit_lifetime_stats(habit_id: int, user_id: int):
    """Odatning boshlanganidan beri barcha bajarilgan va qoldirilgan kunlarini hisoblaydi."""
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT COUNT(CASE WHEN status IN (1, '1') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN status IN (0, '0') THEN 1 END) as failed_count
            FROM habit_logs
            WHERE habit_id = ? AND user_id = ?
        """, (habit_id, user_id))
        return await cursor.fetchone()

async def log_habit_status(habit_id: int, user_id: int, status: int, log_date: str = None):
    if not log_date:
        log_date = get_today_tashkent()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            """INSERT INTO habit_logs (habit_id, user_id, log_date, status)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(habit_id, log_date) DO UPDATE SET status = excluded.status""",
            (habit_id, user_id, log_date, status)
        )
        await db.commit()

async def get_habit_streak(habit_id: int) -> int:
    """Odatning uzluksiz bajarilgan kunlar (streak) sonini hisoblaydi."""
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT log_date, status FROM habit_logs WHERE habit_id = ? ORDER BY log_date DESC",
            (habit_id,)
        )
        logs = await cursor.fetchall()
        if not logs:
            return 0
        
        today = datetime.now(TZ_GMT5).date()
        try:
            first_date = datetime.fromisoformat(logs[0]["log_date"]).date()
        except Exception:
            return 0
            
        if first_date < today - timedelta(days=1):
            return 0
            
        expected_date = first_date
        streak = 0
        for row in logs:
            try:
                row_date = datetime.fromisoformat(row["log_date"]).date()
            except Exception:
                break
                
            if row_date == expected_date:
                if row["status"] in (1, '1'):
                    streak += 1
                    expected_date -= timedelta(days=1)
                else:
                    break
            elif row_date < expected_date:
                break
        return streak

async def update_habit_field(habit_id: int, user_id: int, field_name: str, value):
    """Odatning ma'lum maydonini xavfsiz yangilash (tahrirlash)."""
    allowed_fields = {"title", "check_in_time", "required_energy", "resource_url", "frequency", "target_days"}
    if field_name not in allowed_fields:
        raise ValueError(f"Field {field_name} not allowed for update")
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            f"UPDATE habits SET {field_name} = ? WHERE id = ? AND user_id = ?",
            (value, habit_id, user_id)
        )
        await db.commit()

async def log_mood(user_id: int, mood_type: str):
    today = get_today_tashkent()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO mood_logs (user_id, mood_type, log_date) VALUES (?, ?, ?)",
            (user_id, mood_type, today)
        )
        await db.commit()

async def get_habit_stats(user_id: int, days: int = 30):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        start_date = (datetime.now(TASHKENT_TZ).date() - timedelta(days=days)).isoformat()
        
        cursor = await db.execute("""
            SELECT h.id, h.title, h.habit_type, h.target_days, h.frequency,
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

# Bugun tasdiqlanmagan (belgilanmagan) faol skillarni olish (chastotani inobatga olgan holda):
async def get_unconfirmed_skills_for_today(today_str: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT h.* FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date = ?
            WHERE h.habit_type = 'skill' AND h.is_active = 1 AND l.id IS NULL
        """, (today_str,))
        skills = await cursor.fetchall()
        today_date = datetime.fromisoformat(today_str).date()
        return [s for s in skills if is_habit_scheduled_for_date(s, today_date)]

# Ma'lum vaqtdagi faol challengelarni olish (chastotani inobatga olgan holda):
async def get_active_challenges_by_time(check_time: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM habits WHERE habit_type = 'challenge' AND check_in_time = ? AND is_active = 1",
            (check_time,)
        )
        challenges = await cursor.fetchall()
        today_date = datetime.now(TZ_GMT5).date()
        return [c for c in challenges if is_habit_scheduled_for_date(c, today_date)]

# Foydalanuvchining ma'lum oydagi barcha odatlari bo'yicha hisoboti:
async def get_monthly_habit_data(user_id: int, start_date: str, end_date: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT h.id, h.title, h.habit_type, h.target_days, h.frequency,
                   COUNT(CASE WHEN l.status IN (1, '1') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status IN (0, '0') THEN 1 END) as failed_count
            FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date >= ? AND l.log_date <= ?
            WHERE h.user_id = ? AND h.is_active = 1
            GROUP BY h.id
        """, (start_date, end_date, user_id))
        return await cursor.fetchall()

# Haftalik korrelyatsiya ma'lumotlarini olish:
async def get_weekly_correlation_data(user_id: int, start_date: str, end_date: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        # Kayfiyatlar statistikasi
        m_cursor = await db.execute("""
            SELECT mood_type, COUNT(*) as count 
            FROM mood_logs 
            WHERE user_id = ? AND log_date >= ? AND log_date <= ?
            GROUP BY mood_type
        """, (user_id, start_date, end_date))
        mood_counts = {row["mood_type"]: row["count"] for row in await m_cursor.fetchall()}
        
        # Odatlar bajarilishi
        h_cursor = await db.execute("""
            SELECT h.id, h.title, h.habit_type,
                   COUNT(CASE WHEN l.status IN (1, '1') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status IN (0, '0') THEN 1 END) as failed_count
            FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date >= ? AND l.log_date <= ?
            WHERE h.user_id = ? AND h.is_active = 1
            GROUP BY h.id
        """, (start_date, end_date, user_id))
        habits_data = await h_cursor.fetchall()
        
        return {
            "moods": mood_counts,
            "habits": habits_data
        }

# Barcha faol foydalanuvchilar ro'yxatini olish (oylik/haftalik yuborish uchun):
async def get_all_users():
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT DISTINCT user_id, full_name FROM users")
        return await cursor.fetchall()

# Super admin uchun umumiy tizim statistikasi (faqat agregat sonlar, shaxsiy ma'lumotlarsiz):
async def get_system_stats():
    async with aiosqlite.connect(DB_NAME) as db:
        # Barcha real foydalanuvchilarning umumiy soni:
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT user_id) FROM (
                SELECT user_id FROM users
                UNION
                SELECT user_id FROM habits
                UNION
                SELECT user_id FROM mood_logs
            )
        """)
        row = await cursor.fetchone()
        total_users = row[0] if row else 0

        # Jami faol odatlar soni:
        cursor = await db.execute("SELECT COUNT(*) FROM habits WHERE is_active = 1")
        row = await cursor.fetchone()
        active_habits = row[0] if row else 0

        # Jami yakunlangan (bitiruv) odatlar soni:
        cursor = await db.execute("SELECT COUNT(*) FROM habits WHERE is_graduated = 1")
        row = await cursor.fetchone()
        graduated_habits = row[0] if row else 0

        # Jami bajarilgan qadamlar:
        cursor = await db.execute("SELECT COUNT(*) FROM habit_logs WHERE status IN (1, '1')")
        row = await cursor.fetchone()
        completed_logs = row[0] if row else 0

        # Qayd etilgan kayfiyatlar soni:
        cursor = await db.execute("SELECT COUNT(*) FROM mood_logs")
        row = await cursor.fetchone()
        total_moods = row[0] if row else 0

        return {
            "total_users": total_users,
            "active_habits": active_habits,
            "graduated_habits": graduated_habits,
            "completed_logs": completed_logs,
            "total_moods": total_moods
        }