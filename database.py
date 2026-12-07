import secrets
import aiosqlite
from datetime import datetime, timedelta, timezone
import zoneinfo

try:
    TZ_GMT5 = zoneinfo.ZoneInfo("Asia/Tashkent")
except Exception:
    TZ_GMT5 = timezone(timedelta(hours=5))

TASHKENT_TZ = TZ_GMT5

# Streak muzlatish: oyiga necha kun va avtomatik muzlatish uchun minimal streak
FREEZES_PER_MONTH = 1
MIN_STREAK_TO_PROTECT = 3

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
                morning_time TEXT DEFAULT '08:00', -- Ertalabki kayfiyat so'rovi (NULL = o'chirilgan)
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            await db.execute("ALTER TABLE users ADD COLUMN morning_time TEXT DEFAULT '08:00'")
        except Exception:
            pass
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
        # --- Admin: faollik, hodisalar, fikr-mulohaza, boshqariladigan matnlar ---
        try:
            await db.execute("ALTER TABLE users ADD COLUMN blocked_at TEXT")  # botni bloklagan bo'lsa
        except Exception:
            pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_activity (
                user_id INTEGER NOT NULL,
                activity_date TEXT NOT NULL,       -- Toshkent sanasi
                PRIMARY KEY (user_id, activity_date)
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_activity_date ON user_activity(activity_date)")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS events (
                event TEXT NOT NULL,               -- heatmap_view, insights_view, template_used ...
                user_id INTEGER NOT NULL,
                event_date TEXT NOT NULL
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_events ON events(event, event_date)")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL,
                reply TEXT,
                replied_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS advice (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                energy TEXT NOT NULL,              -- high | focus | neutral | fatigued | low
                text TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS habit_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                habit_type TEXT NOT NULL,
                frequency TEXT DEFAULT 'every_day',
                check_in_time TEXT,
                required_energy TEXT,
                target_days INTEGER DEFAULT 30
            )
        """)
        # Guruh challenge'lari: umumiy qoidalar, qatnashchilar va turtkilar
        try:
            await db.execute("ALTER TABLE habits ADD COLUMN challenge_id INTEGER")
        except Exception:
            pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS challenges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,          -- yopiq taklif havolasi kodi (tasodifiy)
                owner_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                habit_type TEXT NOT NULL,           -- challenge | skill
                frequency TEXT DEFAULT 'every_day',
                check_in_time TEXT,
                required_energy TEXT,
                target_days INTEGER NOT NULL,
                start_date TEXT NOT NULL,
                mode TEXT DEFAULT 'simple',         -- simple (faqat kunlik natija) | team (jamoaviy zanjir)
                threshold INTEGER DEFAULT 80,       -- jamoaviy zanjir uchun foiz
                group_chat_id INTEGER,              -- ixtiyoriy: kunlik natija shu Telegram guruhiga yoziladi
                status TEXT DEFAULT 'active',       -- active | finished
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS challenge_members (
                challenge_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                habit_id INTEGER,                   -- tasdiqlangandan keyin yaratiladi
                display_name TEXT,
                joined_at TEXT,
                status TEXT DEFAULT 'pending',      -- pending | active | rejected | left | removed
                nudges_enabled INTEGER DEFAULT 1,
                PRIMARY KEY (challenge_id, user_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS challenge_nudges (
                challenge_id INTEGER NOT NULL,
                to_user INTEGER NOT NULL,
                nudge_date TEXT NOT NULL,
                from_user INTEGER NOT NULL,
                PRIMARY KEY (challenge_id, to_user, nudge_date)   -- bir odamga kuniga ko'pi bilan 1 turtki
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_chmembers_user ON challenge_members(user_id, status)")
        # "Nima xalaqit berdi?" izohi (faqat bajarilmagan kunlar uchun)
        try:
            await db.execute("ALTER TABLE habit_logs ADD COLUMN note TEXT")
        except Exception:
            pass
        # Kechiktirilgan eslatmalar ("30 daqiqadan keyin eslat") — bot qayta ishga tushsa ham yo'qolmaydi
        await db.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                habit_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                remind_at TEXT NOT NULL,   -- 'YYYY-MM-DD HH:MM' (Toshkent vaqti)
                log_date TEXT NOT NULL,    -- qaysi kun uchun eslatma
                sent INTEGER DEFAULT 0
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(sent, remind_at)")
        # Fokus sessiyalari (Pomodoro): odatga bog'lanishi mumkin; bot qayta ishga tushsa ham yo'qolmaydi
        await db.execute("""
            CREATE TABLE IF NOT EXISTS focus_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                habit_id INTEGER,                  -- NULL = odatga bog'lanmagan
                minutes INTEGER NOT NULL,          -- rejalashtirilgan davomiylik
                started_at TEXT NOT NULL,          -- 'YYYY-MM-DD HH:MM:SS' (Toshkent)
                end_at TEXT NOT NULL,
                log_date TEXT NOT NULL,            -- qaysi kunga tegishli
                status TEXT DEFAULT 'active',      -- active | done | stopped
                actual_minutes INTEGER DEFAULT 0
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_focus_user_status ON focus_sessions(user_id, status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_focus_status_end ON focus_sessions(status, end_at)")
        # Muzlatilgan kunlar: shu kun barcha odatlar uchun streak'ni uzmaydi
        await db.execute("""
            CREATE TABLE IF NOT EXISTS freeze_days (
                user_id INTEGER NOT NULL,
                freeze_date TEXT NOT NULL,
                is_auto INTEGER DEFAULT 1,  -- 1 = tunda avtomatik, 0 = foydalanuvchi o'zi
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, freeze_date)
            )
        """)
        # Tezlik uchun indekslar (har daqiqalik scheduler va statistika so'rovlari uchun)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_habits_user_active ON habits(user_id, is_active)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_habits_type_time ON habits(habit_type, check_in_time, is_active)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_logs_habit_date ON habit_logs(habit_id, log_date)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_moods_user_date ON mood_logs(user_id, log_date)")
        # WAL rejimi: o'qish va yozish bir-birini kamroq bloklaydi
        await db.execute("PRAGMA journal_mode=WAL")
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
                    frequency: str = "every_day", created_at: str = None, challenge_id: int = None):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            """INSERT INTO habits 
               (user_id, title, habit_type, check_in_time, required_energy, target_days, resource_url, frequency, created_at, challenge_id) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            # created_at Toshkent sanasi bilan (SQLite CURRENT_DATE UTC bo'lgani uchun 00:00-05:00 oralig'ida kecha bo'lib qolardi)
            (user_id, title, habit_type, check_in_time, required_energy, target_days, resource_url, frequency,
             created_at or get_today_tashkent(), challenge_id)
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

# --- Chastota yordamchilari ---
# Chastota qiymatlari: every_day, alternate, odd_days, even_days, once_week,
#   "days:0,2,4"  — foydalanuvchi tanlagan hafta kunlari (0 = dushanba ... 6 = yakshanba)
#   "weekly:3"    — haftada N marta, istalgan kunlari
BASE_FREQUENCIES = {"every_day", "alternate", "odd_days", "even_days", "once_week"}

def _freq(habit) -> str:
    try:
        return (habit["frequency"] if "frequency" in habit.keys() else None) or "every_day"
    except Exception:
        return "every_day"

def custom_days(freq):
    """'days:0,2,4' -> {0, 2, 4}. Boshqa chastota bo'lsa None."""
    if not freq or not str(freq).startswith("days:"):
        return None
    try:
        days = {int(x) for x in str(freq)[5:].split(",") if x.strip() != ""}
    except ValueError:
        return None
    days = {d for d in days if 0 <= d <= 6}
    return days or None

def weekly_n(habit_or_freq):
    """'weekly:3' -> 3. Boshqa chastota bo'lsa None."""
    freq = habit_or_freq if isinstance(habit_or_freq, str) else _freq(habit_or_freq)
    if freq and freq.startswith("weekly:"):
        try:
            n = int(freq.split(":", 1)[1])
        except ValueError:
            return None
        return n if 1 <= n <= 7 else None
    return None

def is_valid_frequency(freq) -> bool:
    return freq in BASE_FREQUENCIES or weekly_n(freq) is not None or custom_days(freq) is not None

def streak_unit(habit) -> str:
    """Haftada N marta odatlarida streak haftalarda o'lchanadi."""
    return "hafta" if weekly_n(habit) else "kun"

def week_start(d):
    return d - timedelta(days=d.weekday())

def _weekly_expected(n: int, start, end, open_end: bool) -> int:
    """
    "Haftada N marta" odati uchun [start, end] oralig'idagi kutilgan bajarilishlar soni.
    Qisman haftalar uchun me'yor kunlar soniga mutanosib kamaytiriladi. Joriy (tugamagan) haftada
    faqat endi ulgurib bo'lmaydigan qismi talab qilinadi: chorshanba kuni 3 martadan 0 tasi "qarz" emas.
    """
    total = 0
    w = week_start(start)
    while w <= end:
        w_end = w + timedelta(days=6)
        s, e = max(w, start), min(w_end, end)
        avail = (e - s).days + 1
        left = (w_end - e).days if open_end and e == end else 0
        span = avail + left
        quota = n if span >= 7 else min(n, int(n * span / 7 + 0.5))
        total += max(0, quota - left)
        w += timedelta(days=7)
    return total

def is_open_on(habit, d, week_counts: dict, logs_for_day: dict = None) -> bool:
    """
    Odat shu kuni ro'yxatlarda (check-in, reja, eslatma) ko'rinishi kerakmi.
    Haftada N marta odati — haftalik me'yor bajarilmaguncha har kuni ochiq.
    """
    if "created_at" in habit.keys() and habit["created_at"] and get_habit_start_date(habit) > _to_date(d):
        return False  # odat hali boshlanmagan (masalan, kelasi dushanbadan boshlanadigan challenge)
    n = weekly_n(habit)
    if n:
        if logs_for_day and habit["id"] in logs_for_day:
            return True
        return week_counts.get(habit["id"], 0) < n
    return is_habit_scheduled_for_date(habit, d)

def _weekly_streak(habit, n: int, logs: dict, ref_date, open_current: bool) -> int:
    """Haftada N marta odatlari uchun: me'yori bajarilgan ketma-ket haftalar soni."""
    counts = {}
    for d, done in logs.items():
        if done:
            counts[week_start(d)] = counts.get(week_start(d), 0) + 1
    habit_start = get_habit_start_date(habit)
    first_week = week_start(min(min(logs), habit_start))
    current = week_start(ref_date)
    streak = 0
    w = current
    while w >= first_week:
        quota = n
        if w <= habit_start <= w + timedelta(days=6):  # odat hafta o'rtasida boshlangan
            quota = min(n, max(1, int(n * (7 - habit_start.weekday()) / 7 + 0.5)))
        if counts.get(w, 0) >= quota:
            streak += 1
        elif not (w == current and open_current):
            break  # joriy hafta hali tugamagan bo'lsa zanjir uzilmaydi
        w -= timedelta(days=7)
    return streak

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
    if freq.startswith("weekly:"):
        return True  # istalgan kuni bajarish mumkin; haftalik me'yor alohida hisoblanadi
    chosen = custom_days(freq)
    if chosen is not None:
        return target_date.weekday() in chosen
    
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

    n = weekly_n(habit)
    if n:
        return max(1, _weekly_expected(n, start_date, start_date + timedelta(days=calc_days - 1), open_end=False))

    count = 0
    for i in range(calc_days):
        d = start_date + timedelta(days=i)
        if is_habit_scheduled_for_date(habit, d):
            count += 1
    return max(1, count)

def _to_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if hasattr(value, "year") and not isinstance(value, str):
        return value
    return datetime.fromisoformat(str(value)).date()

def get_habit_start_date(habit):
    """Odat boshlangan sana (created_at). Topilmasa bugungi sana."""
    try:
        created = habit["created_at"] if "created_at" in habit.keys() else None
        return _to_date(created) if created else datetime.now(TZ_GMT5).date()
    except Exception:
        return datetime.now(TZ_GMT5).date()

def get_expected_in_period(habit, period_start, period_end) -> int:
    """
    Berilgan davr ichida odat necha marta bajarilishi kerakligini hisoblaydi.
    Davr odat boshlangan sanadan, muddati tugagan sanadan va bugundan tashqariga chiqmaydi,
    shuning uchun oy o'rtasida qo'shilgan odatdan to'liq oylik reja talab qilinmaydi.
    """
    period_start = _to_date(period_start)
    period_end = _to_date(period_end)
    habit_start = get_habit_start_date(habit)
    target_days = habit["target_days"] or 30
    habit_end = habit_start + timedelta(days=target_days - 1)
    today = datetime.now(TZ_GMT5).date()

    start = max(period_start, habit_start)
    end = min(period_end, habit_end, today)
    if end < start:
        return 0
    n = weekly_n(habit)
    if n:
        return _weekly_expected(n, start, end, open_end=(end == today))
    count = 0
    d = start
    while d <= end:
        if is_habit_scheduled_for_date(habit, d):
            count += 1
        d += timedelta(days=1)
    return count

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
            SELECT COUNT(CASE WHEN l.status IN (1, 2, '1', '2') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status IN (2, '2') THEN 1 END) as micro_count,
                   COUNT(CASE WHEN l.status IN (0, '0') THEN 1 END) as failed_count
            FROM habit_logs l
            JOIN habits h ON h.id = l.habit_id
            WHERE l.habit_id = ? AND h.user_id = ? AND l.log_date >= h.created_at
        """, (habit_id, user_id))
        return await cursor.fetchone()

async def log_habit_status(habit_id: int, user_id: int, status: int, log_date: str = None):
    if not log_date:
        log_date = get_today_tashkent()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            """INSERT INTO habit_logs (habit_id, user_id, log_date, status)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(habit_id, log_date) DO UPDATE SET
                   status = excluded.status,
                   -- bajarildi deb o'zgartirilsa, "nima xalaqit berdi" izohi endi kerak emas
                   note = CASE WHEN excluded.status = 0 THEN habit_logs.note ELSE NULL END""",
            (habit_id, user_id, log_date, status)
        )
        await db.commit()

async def set_log_note(habit_id: int, user_id: int, log_date: str, note: str) -> bool:
    """Bajarilmagan kun uchun sabab yozadi. Shu kun ❌ belgilangan bo'lmasa False."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "UPDATE habit_logs SET note = ? WHERE habit_id = ? AND user_id = ? AND log_date = ? AND status IN (0, '0')",
            (note, habit_id, user_id, log_date)
        )
        await db.commit()
        return cursor.rowcount > 0

async def get_notes(user_id: int, start_str: str, end_str: str):
    """Davrdagi sabablar: [(habit_id, note)]."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            """SELECT habit_id, note FROM habit_logs
               WHERE user_id = ? AND log_date BETWEEN ? AND ? AND status IN (0, '0') AND note IS NOT NULL AND note != ''""",
            (user_id, start_str, end_str)
        )
        return [(row[0], row[1]) for row in await cursor.fetchall()]

async def get_habit_streak(habit_id: int, as_of=None) -> int:
    """
    Odatning uzluksiz bajarilgan kunlar (streak) sonini hisoblaydi.
    Faqat odat REJALASHTIRILGAN kunlar tekshiriladi: masalan "Toq kunlar" (D-Ch-J) odatida
    seshanba va payshanba kunlari zanjirni uzmaydi. Muzlatilgan (❄️) kunlar ham zanjirni uzmaydi.
    as_of berilsa, streak o'sha kun holatiga hisoblanadi (avtomatik muzlatish uchun).
    """
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM habits WHERE id = ?", (habit_id,))
        habit = await cursor.fetchone()
        if not habit:
            return 0
        cursor = await db.execute("SELECT freeze_date FROM freeze_days WHERE user_id = ?", (habit["user_id"],))
        freezes = {_to_date(row["freeze_date"]) for row in await cursor.fetchall()}
        cursor = await db.execute(
            "SELECT log_date, status FROM habit_logs WHERE habit_id = ?",
            (habit_id,)
        )
        logs = {}
        for row in await cursor.fetchall():
            try:
                # 1 = to'liq, 2 = mikro versiya — ikkalasi ham zanjirni davom ettiradi
                logs[_to_date(row["log_date"])] = row["status"] in (1, 2, "1", "2")
            except Exception:
                continue
    if not logs:
        return 0

    n = weekly_n(habit)
    if n:
        ref = _to_date(as_of) if as_of else datetime.now(TZ_GMT5).date()
        return _weekly_streak(habit, n, logs, ref, open_current=as_of is None)

    start = _to_date(as_of) if as_of else datetime.now(TZ_GMT5).date()
    open_start = as_of is None  # bugun hali tugamagan: belgilanmagani zanjirni uzmaydi
    earliest = min(logs)
    streak = 0
    d = start
    while d >= earliest:
        if is_habit_scheduled_for_date(habit, d):
            done = logs.get(d)
            if done:
                streak += 1
            elif d in freezes:
                pass  # ❄️ Muzlatilgan kun — zanjir uzilmaydi (lekin streak'ga ham qo'shilmaydi)
            elif d == start and open_start and done is None:
                pass  # Bugun hali belgilanmagan — zanjir uzilmaydi
            else:
                break  # Rejalashtirilgan kun bajarilmagan yoki o'tkazib yuborilgan
        d -= timedelta(days=1)
    return streak

# --- Admin: faollik va hodisalar ---
_activity_seen = set()  # (user_id, sana) — bir kunda bazaga bir marta yoziladi

async def record_activity(user_id: int):
    day = get_today_tashkent()
    key = (user_id, day)
    if key in _activity_seen:
        return
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT OR IGNORE INTO user_activity (user_id, activity_date) VALUES (?, ?)", (user_id, day))
        # Bot bilan qayta gaplashgan bo'lsa — demak bloklamagan
        await db.execute("UPDATE users SET blocked_at = NULL WHERE user_id = ? AND blocked_at IS NOT NULL", (user_id,))
        await db.commit()
    if len(_activity_seen) > 50000:
        _activity_seen.clear()
    _activity_seen.add(key)

async def mark_user_blocked(user_id: int):
    if user_id <= 0:
        return  # guruh chat'lari
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE users SET blocked_at = ? WHERE user_id = ? AND blocked_at IS NULL", (get_today_tashkent(), user_id))
        await db.commit()

async def log_event(event: str, user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT INTO events (event, user_id, event_date) VALUES (?, ?, ?)", (event, user_id, get_today_tashkent()))
        await db.commit()

async def fetch_all(sql: str, params=()):
    """Analitika uchun umumiy o'qish yordamchisi."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(sql, params)
        return await cursor.fetchall()

async def fetch_one(sql: str, params=()):
    rows = await fetch_all(sql, params)
    return rows[0] if rows else None

# --- Fikr-mulohaza ---
async def add_feedback(user_id: int, text: str) -> int:
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "INSERT INTO feedback (user_id, text, created_at) VALUES (?, ?, ?)",
            (user_id, text, datetime.now(TZ_GMT5).strftime("%Y-%m-%d %H:%M"))
        )
        await db.commit()
        return cursor.lastrowid

async def count_feedback_today(user_id: int) -> int:
    row = await fetch_one("SELECT COUNT(*) FROM feedback WHERE user_id = ? AND created_at LIKE ?",
                          (user_id, get_today_tashkent() + "%"))
    return row[0] if row else 0

async def get_feedback(fid: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT f.*, u.full_name, u.username FROM feedback f LEFT JOIN users u ON u.user_id = f.user_id WHERE f.id = ?
        """, (fid,))
        return await cursor.fetchone()

async def get_recent_feedback(limit: int = 10):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT f.*, u.full_name, u.username FROM feedback f LEFT JOIN users u ON u.user_id = f.user_id
            ORDER BY f.reply IS NOT NULL, f.id DESC LIMIT ?
        """, (limit,))
        return await cursor.fetchall()

async def set_feedback_reply(fid: int, reply: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE feedback SET reply = ?, replied_at = ? WHERE id = ?",
                         (reply, datetime.now(TZ_GMT5).strftime("%Y-%m-%d %H:%M"), fid))
        await db.commit()

# --- Admin boshqaradigan matnlar: kayfiyat maslahatlari va odat shablonlari ---
_advice_cache = {}

async def get_advice(energy: str):
    if energy not in _advice_cache:
        rows = await fetch_all("SELECT text FROM advice WHERE energy = ? ORDER BY id", (energy,))
        _advice_cache[energy] = [r[0] for r in rows]
    return _advice_cache[energy]

async def get_advice_items(energy: str):
    return await fetch_all("SELECT id, text FROM advice WHERE energy = ? ORDER BY id", (energy,))

async def add_advice(energy: str, text: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT INTO advice (energy, text) VALUES (?, ?)", (energy, text))
        await db.commit()
    _advice_cache.pop(energy, None)

async def delete_advice(advice_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM advice WHERE id = ?", (advice_id,))
        await db.commit()
    _advice_cache.clear()

async def get_templates():
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM habit_templates ORDER BY id")
        return await cursor.fetchall()

async def get_template(tid: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM habit_templates WHERE id = ?", (tid,))
        return await cursor.fetchone()

async def add_template(title, habit_type, frequency, check_in_time, required_energy, target_days):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            """INSERT INTO habit_templates (title, habit_type, frequency, check_in_time, required_energy, target_days)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (title, habit_type, frequency, check_in_time, required_energy, target_days)
        )
        await db.commit()

async def delete_template(tid: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM habit_templates WHERE id = ?", (tid,))
        await db.commit()

async def seed_content(default_advice: dict, default_templates: list):
    """Birinchi ishga tushishda koddagi standart matnlarni bazaga yozadi (keyin admin paneldan tahrirlanadi)."""
    async with aiosqlite.connect(DB_NAME) as db:
        if (await (await db.execute("SELECT COUNT(*) FROM advice")).fetchone())[0] == 0:
            for energy, items in default_advice.items():
                for text in items:
                    await db.execute("INSERT INTO advice (energy, text) VALUES (?, ?)", (energy, text))
        if (await (await db.execute("SELECT COUNT(*) FROM habit_templates")).fetchone())[0] == 0:
            for t in default_templates:
                await db.execute(
                    """INSERT INTO habit_templates (title, habit_type, frequency, check_in_time, required_energy, target_days)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (t["title"], t["habit_type"], t.get("frequency", "every_day"), t.get("check_in_time"),
                     t.get("required_energy"), t.get("target_days", 30))
                )
        await db.commit()
    _advice_cache.clear()

# --- Guruh challenge'lari ---
MAX_CHALLENGE_MEMBERS = 30      # bitta challenge'da ko'pi bilan
MAX_ACTIVE_CHALLENGES = 3       # bir foydalanuvchi bir vaqtda ko'pi bilan
JOIN_GRACE_DAYS = 3             # boshlangandan keyin necha kun ichida qo'shilish mumkin

def challenge_end_date(ch):
    return _to_date(ch["start_date"]) + timedelta(days=ch["target_days"] - 1)

def challenge_as_habit(ch) -> dict:
    """Challenge qoidalarini is_habit_scheduled_for_date kabi funksiyalarga berish uchun."""
    return {"frequency": ch["frequency"], "created_at": ch["start_date"], "target_days": ch["target_days"]}

_MEMBER_SELECT = """
    SELECT m.*, h.is_active AS habit_active FROM challenge_members m
    LEFT JOIN habits h ON h.id = m.habit_id
"""

async def create_challenge(owner_id: int, owner_name: str, title: str, habit_type: str, frequency: str,
                           check_in_time, required_energy, target_days: int, start_date: str, mode: str) -> int:
    code = secrets.token_hex(5)
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            """INSERT INTO challenges (code, owner_id, title, habit_type, frequency, check_in_time, required_energy,
                                       target_days, start_date, mode)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (code, owner_id, title, habit_type, frequency, check_in_time, required_energy, target_days, start_date, mode)
        )
        await db.commit()
        cid = cursor.lastrowid
    habit_id = await add_habit(owner_id, title, habit_type, check_in_time, required_energy, target_days,
                               frequency=frequency, created_at=start_date, challenge_id=cid)
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            """INSERT INTO challenge_members (challenge_id, user_id, habit_id, display_name, joined_at, status)
               VALUES (?, ?, ?, ?, ?, 'active')""",
            (cid, owner_id, habit_id, owner_name, get_today_tashkent())
        )
        await db.commit()
    return cid

async def get_challenge(cid: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM challenges WHERE id = ?", (cid,))
        return await cursor.fetchone()

async def get_challenge_by_code(code: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM challenges WHERE code = ?", (code,))
        return await cursor.fetchone()

async def get_active_challenges():
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM challenges WHERE status = 'active'")
        return await cursor.fetchall()

async def get_member(cid: int, user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(_MEMBER_SELECT + " WHERE m.challenge_id = ? AND m.user_id = ?", (cid, user_id))
        return await cursor.fetchone()

async def get_challenge_members(cid: int):
    """Faol qatnashchilar (odatini o'chirib yuborganlar hisobga olinmaydi)."""
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            _MEMBER_SELECT + " WHERE m.challenge_id = ? AND m.status = 'active' AND h.is_active = 1 ORDER BY m.joined_at",
            (cid,)
        )
        return await cursor.fetchall()

async def get_pending_requests(cid: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM challenge_members WHERE challenge_id = ? AND status = 'pending'", (cid,)
        )
        return await cursor.fetchall()

async def get_user_challenges(user_id: int):
    """Foydalanuvchi qatnashayotgan (yoki so'rov yuborgan) faol va yaqinda tugagan challenge'lar."""
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT c.*, m.status AS member_status FROM challenges c
            JOIN challenge_members m ON m.challenge_id = c.id
            WHERE m.user_id = ? AND m.status IN ('active', 'pending')
            ORDER BY c.status = 'active' DESC, c.start_date DESC
            LIMIT 10
        """, (user_id,))
        return await cursor.fetchall()

async def count_user_active_challenges(user_id: int) -> int:
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("""
            SELECT COUNT(*) FROM challenge_members m JOIN challenges c ON c.id = m.challenge_id
            WHERE m.user_id = ? AND m.status IN ('active', 'pending') AND c.status = 'active'
        """, (user_id,))
        return (await cursor.fetchone())[0]

async def add_join_request(cid: int, user_id: int, display_name: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            INSERT INTO challenge_members (challenge_id, user_id, display_name, status) VALUES (?, ?, ?, 'pending')
            ON CONFLICT(challenge_id, user_id) DO UPDATE SET status = 'pending', display_name = excluded.display_name
        """, (cid, user_id, display_name))
        await db.commit()

async def approve_member(cid: int, user_id: int):
    """So'rovni tasdiqlaydi: qatnashchiga challenge qoidalari bilan odat yaratiladi. Habit id yoki None."""
    ch = await get_challenge(cid)
    member = await get_member(cid, user_id)
    if not ch or not member or member["status"] != "pending":
        return None
    today = datetime.now(TZ_GMT5).date()
    start = max(_to_date(ch["start_date"]), today)
    days_left = (challenge_end_date(ch) - start).days + 1
    if days_left <= 0:
        return None
    # Kech qo'shilgan bo'lsa ham odat challenge bilan birga tugaydi
    habit_id = await add_habit(user_id, ch["title"], ch["habit_type"], ch["check_in_time"], ch["required_energy"],
                               days_left, frequency=ch["frequency"], created_at=start.isoformat(), challenge_id=cid)
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE challenge_members SET status = 'active', habit_id = ?, joined_at = ? WHERE challenge_id = ? AND user_id = ?",
            (habit_id, today.isoformat(), cid, user_id)
        )
        await db.commit()
    return habit_id

async def set_member_status(cid: int, user_id: int, status: str):
    """rejected | left | removed. Chiqqan qatnashchining odati shaxsiy odat sifatida qoladi."""
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE challenge_members SET status = ? WHERE challenge_id = ? AND user_id = ?", (status, cid, user_id))
        await db.execute("UPDATE habits SET challenge_id = NULL WHERE challenge_id = ? AND user_id = ?", (cid, user_id))
        await db.commit()

async def set_challenge_group(cid: int, chat_id):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE challenges SET group_chat_id = ? WHERE id = ?", (chat_id, cid))
        await db.commit()

async def finish_challenge(cid: int) -> bool:
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("UPDATE challenges SET status = 'finished' WHERE id = ? AND status = 'active'", (cid,))
        await db.commit()
        return cursor.rowcount > 0

async def set_member_nudges(cid: int, user_id: int, enabled: bool):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE challenge_members SET nudges_enabled = ? WHERE challenge_id = ? AND user_id = ?",
                         (1 if enabled else 0, cid, user_id))
        await db.commit()

async def add_nudge(cid: int, from_user: int, to_user: int, date_str: str) -> bool:
    """Bir odamga kuniga bitta turtki: bugun allaqachon yuborilgan bo'lsa False."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "INSERT OR IGNORE INTO challenge_nudges (challenge_id, to_user, nudge_date, from_user) VALUES (?, ?, ?, ?)",
            (cid, to_user, date_str, from_user)
        )
        await db.commit()
        return cursor.rowcount > 0

async def get_nudged_today(cid: int, date_str: str) -> set:
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "SELECT to_user FROM challenge_nudges WHERE challenge_id = ? AND nudge_date = ?", (cid, date_str)
        )
        return {row[0] for row in await cursor.fetchall()}

async def get_logs_for_habits(habit_ids, start_str: str, end_str: str) -> dict:
    """{(habit_id, 'YYYY-MM-DD'): status}"""
    habit_ids = list(habit_ids)
    if not habit_ids:
        return {}
    marks = ",".join("?" * len(habit_ids))
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            f"SELECT habit_id, log_date, status FROM habit_logs WHERE habit_id IN ({marks}) AND log_date BETWEEN ? AND ?",
            (*habit_ids, start_str, end_str)
        )
        return {(row[0], str(row[1])): int(row[2]) for row in await cursor.fetchall()}

async def get_freezes_for_users(user_ids, start_str: str, end_str: str) -> set:
    """{(user_id, date)}"""
    user_ids = list(user_ids)
    if not user_ids:
        return set()
    marks = ",".join("?" * len(user_ids))
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            f"SELECT user_id, freeze_date FROM freeze_days WHERE user_id IN ({marks}) AND freeze_date BETWEEN ? AND ?",
            (*user_ids, start_str, end_str)
        )
        return {(row[0], _to_date(row[1])) for row in await cursor.fetchall()}

# --- Fokus sessiyalari ---
async def start_focus(user_id: int, habit_id, minutes: int, started_at: str, end_at: str, log_date: str) -> int:
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            """INSERT INTO focus_sessions (user_id, habit_id, minutes, started_at, end_at, log_date)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, habit_id or None, minutes, started_at, end_at, log_date)
        )
        await db.commit()
        return cursor.lastrowid

_FOCUS_SELECT = """
    SELECT f.*, h.title AS habit_title FROM focus_sessions f
    LEFT JOIN habits h ON h.id = f.habit_id
"""

async def get_active_focus(user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(_FOCUS_SELECT + " WHERE f.user_id = ? AND f.status = 'active' ORDER BY f.id DESC LIMIT 1", (user_id,))
        return await cursor.fetchone()

async def get_focus_by_id(session_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(_FOCUS_SELECT + " WHERE f.id = ?", (session_id,))
        return await cursor.fetchone()

async def get_overdue_focus(now_str: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(_FOCUS_SELECT + " WHERE f.status = 'active' AND f.end_at <= ?", (now_str,))
        return await cursor.fetchall()

async def finish_focus(session_id: int, status: str, actual_minutes: int) -> bool:
    """Sessiyani yakunlaydi. Faqat birinchi chaqiruv True qaytaradi (taymer va zaxira job ikki marta yakunlamasin)."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "UPDATE focus_sessions SET status = ?, actual_minutes = ? WHERE id = ? AND status = 'active'",
            (status, actual_minutes, session_id)
        )
        await db.commit()
        return cursor.rowcount > 0

async def get_focus_minutes(user_id: int, start_str: str, end_str: str) -> dict:
    """Davrdagi fokus daqiqalari: {habit_id (bog'lanmagan bo'lsa 0): daqiqa}."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("""
            SELECT COALESCE(habit_id, 0), SUM(actual_minutes) FROM focus_sessions
            WHERE user_id = ? AND status IN ('done', 'stopped') AND log_date BETWEEN ? AND ?
            GROUP BY COALESCE(habit_id, 0)
        """, (user_id, start_str, end_str))
        return {row[0]: row[1] or 0 for row in await cursor.fetchall()}

# --- Streak muzlatish ---
async def get_freeze_dates(user_id: int) -> set:
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT freeze_date FROM freeze_days WHERE user_id = ?", (user_id,))
        return {_to_date(row[0]) for row in await cursor.fetchall()}

async def count_freezes_in_month(user_id: int, year: int, month: int) -> int:
    prefix = f"{year}-{month:02d}-"
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM freeze_days WHERE user_id = ? AND freeze_date LIKE ?", (user_id, prefix + "%")
        )
        return (await cursor.fetchone())[0]

async def add_freeze_day(user_id: int, date_str: str, is_auto: bool) -> bool:
    """Kunni muzlatadi. Shu kun allaqachon muzlatilgan bo'lsa False."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "INSERT OR IGNORE INTO freeze_days (user_id, freeze_date, is_auto) VALUES (?, ?, ?)",
            (user_id, date_str, 1 if is_auto else 0)
        )
        await db.commit()
        return cursor.rowcount > 0

async def get_user_ids_with_active_habits():
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT DISTINCT user_id FROM habits WHERE is_active = 1")
        return [row[0] for row in await cursor.fetchall()]

async def update_habit_field(habit_id: int, user_id: int, field_name: str, value):
    """Odatning ma'lum maydonini xavfsiz yangilash (tahrirlash)."""
    allowed_fields = {"title", "check_in_time", "required_energy", "resource_url", "frequency", "target_days"}
    if field_name not in allowed_fields:
        raise ValueError(f"Field {field_name} not allowed for update")
    if field_name == "frequency" and not is_valid_frequency(value):
        raise ValueError(f"Noto'g'ri chastota: {value}")
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            f"UPDATE habits SET {field_name} = ? WHERE id = ? AND user_id = ?",
            (value, habit_id, user_id)
        )
        await db.commit()

async def get_user_period_data(user_id: int, start_str: str, end_str: str):
    """
    Tahlil uchun xom ma'lumot: faol odatlar, davrdagi belgilar {(habit_id, sana): status}
    va har kunning oxirgi kayfiyati {sana: mood_type}.
    """
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM habits WHERE user_id = ? AND is_active = 1", (user_id,))
        habits = await cursor.fetchall()
        cursor = await db.execute(
            "SELECT habit_id, log_date, status FROM habit_logs WHERE user_id = ? AND log_date BETWEEN ? AND ?",
            (user_id, start_str, end_str)
        )
        logs = {(row["habit_id"], str(row["log_date"])): int(row["status"]) for row in await cursor.fetchall()}
        cursor = await db.execute(
            "SELECT log_date, mood_type FROM mood_logs WHERE user_id = ? AND log_date BETWEEN ? AND ? ORDER BY id",
            (user_id, start_str, end_str)
        )
        moods = {}
        for row in await cursor.fetchall():
            moods[str(row["log_date"])] = row["mood_type"]  # kun ichida keyingi belgi oldingisini almashtiradi
    return habits, logs, moods

# --- Kechiktirilgan eslatmalar ---
async def add_reminder(habit_id: int, user_id: int, remind_at: str, log_date: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO reminders (habit_id, user_id, remind_at, log_date) VALUES (?, ?, ?, ?)",
            (habit_id, user_id, remind_at, log_date)
        )
        await db.commit()

async def count_reminders(habit_id: int, log_date: str) -> int:
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "SELECT COUNT(*) FROM reminders WHERE habit_id = ? AND log_date = ?", (habit_id, log_date)
        )
        return (await cursor.fetchone())[0]

async def pop_due_reminders(now_str: str):
    """
    Vaqti kelgan eslatmalarni qaytaradi va ularni yuborilgan deb belgilaydi.
    Odat o'chirilgan yoki o'sha kun allaqachon belgilangan bo'lsa, eslatma jim bekor qilinadi.
    """
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT r.id, r.habit_id, r.user_id, r.log_date, h.title,
                   (h.is_active = 1 AND l.id IS NULL) AS still_needed
            FROM reminders r
            JOIN habits h ON h.id = r.habit_id
            LEFT JOIN habit_logs l ON l.habit_id = r.habit_id AND l.log_date = r.log_date
            WHERE r.sent = 0 AND r.remind_at <= ?
        """, (now_str,))
        rows = await cursor.fetchall()
        if rows:
            await db.executemany("UPDATE reminders SET sent = 1 WHERE id = ?", [(r["id"],) for r in rows])
            await db.commit()
        return [r for r in rows if r["still_needed"]]

async def get_week_counts(user_id, any_date) -> dict:
    """Shu haftadagi (du–ya) bajarilishlar soni: {habit_id: soni}. user_id=None — barcha foydalanuvchilar."""
    mon = week_start(_to_date(any_date))
    sun = mon + timedelta(days=6)
    sql = """SELECT habit_id, COUNT(*) FROM habit_logs
             WHERE log_date BETWEEN ? AND ? AND status IN (1, 2, '1', '2')"""
    params = [mon.isoformat(), sun.isoformat()]
    if user_id is not None:
        sql += " AND user_id = ?"
        params.append(user_id)
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(sql + " GROUP BY habit_id", params)
        return {row[0]: row[1] for row in await cursor.fetchall()}

async def get_due_for_date(user_id: int, date_str: str):
    """Shu sanada rejada bo'lgan (muddati ichidagi) faol odatlar va ularning holati: [(habit, status yoki None)]."""
    target = _to_date(date_str)
    habits = await get_user_habits(user_id)
    logs = await get_logs_for_date(user_id, date_str)
    due = []
    for h in habits:
        if weekly_n(h):
            continue  # "haftada N marta" odati muayyan kunga bog'lanmagan
        start = get_habit_start_date(h)
        end = start + timedelta(days=(h["target_days"] or 30) - 1)
        if start <= target <= end and is_habit_scheduled_for_date(h, target):
            due.append((h, logs.get(h["id"])))
    return due

async def get_pending_for_date(user_id: int, date_str: str):
    """Shu sanada rejada bo'lgan, muddati ichida va hali belgilanmagan faol odatlar."""
    return [h for h, status in await get_due_for_date(user_id, date_str) if status is None]

# --- Ertalabki so'rov sozlamalari ---
async def get_user_morning_time(user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("SELECT morning_time FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        return row[0] if row else None

async def set_user_morning_time(user_id: int, value):
    """value: 'HH:MM' yoki None (o'chirish)."""
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE users SET morning_time = ? WHERE user_id = ?", (value, user_id))
        await db.commit()

async def get_users_for_morning_prompt(time_str: str, today_str: str):
    """Shu daqiqada so'rov vaqti kelgan va bugun hali kayfiyat belgilamagan foydalanuvchilar."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("""
            SELECT u.user_id FROM users u
            WHERE u.morning_time = ?
              AND NOT EXISTS (SELECT 1 FROM mood_logs m WHERE m.user_id = u.user_id AND m.log_date = ?)
        """, (time_str, today_str))
        return [row[0] for row in await cursor.fetchall()]

async def get_logs_for_date(user_id: int, date_str: str) -> dict:
    """Foydalanuvchining shu sanadagi belgilari: {habit_id: status}."""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "SELECT habit_id, status FROM habit_logs WHERE user_id = ? AND log_date = ?",
            (user_id, date_str)
        )
        return {row[0]: int(row[1]) for row in await cursor.fetchall()}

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
        start_date = (datetime.now(TASHKENT_TZ).date() - timedelta(days=days - 1)).isoformat()
        
        cursor = await db.execute("""
            SELECT h.id, h.title, h.habit_type, h.target_days, h.frequency, h.created_at,
                   COUNT(CASE WHEN l.status IN (1, 2, '1', '2') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status IN (2, '2') THEN 1 END) as micro_count,
                   COUNT(CASE WHEN l.status IN (0, '0') THEN 1 END) as failed_count,
                   COUNT(l.id) as total_logged
            FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date >= ?
            WHERE h.user_id = ? AND h.is_active = 1
            GROUP BY h.id
        """, (start_date, user_id))
        return await cursor.fetchall()

# Alohida bitta odatni ID bo'yicha olish:
async def get_habit_by_id(habit_id: int, user_id: int = None):
    """user_id berilsa, faqat shu foydalanuvchiga tegishli odat qaytariladi (begona odatga kirishning oldini oladi)."""
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        if user_id is None:
            cursor = await db.execute("SELECT * FROM habits WHERE id = ?", (habit_id,))
        else:
            cursor = await db.execute("SELECT * FROM habits WHERE id = ? AND user_id = ?", (habit_id, user_id))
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
    counts = await get_week_counts(None, today_date)
    return [s for s in skills if is_open_on(s, today_date, counts)]

# Ma'lum vaqtdagi faol challengelarni olish (chastotani inobatga olgan holda):
async def get_active_challenges_by_time(check_time: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        today_date = datetime.now(TZ_GMT5).date()
        cursor = await db.execute("""
            SELECT h.* FROM habits h
            LEFT JOIN habit_logs l ON h.id = l.habit_id AND l.log_date = ?
            WHERE h.habit_type = 'challenge' AND h.check_in_time = ? AND h.is_active = 1 AND l.id IS NULL
        """, (today_date.isoformat(), check_time))
        challenges = await cursor.fetchall()
    counts = await get_week_counts(None, today_date)
    return [c for c in challenges if is_open_on(c, today_date, counts)]

# Foydalanuvchining ma'lum oydagi barcha odatlari bo'yicha hisoboti:
async def get_monthly_habit_data(user_id: int, start_date: str, end_date: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT h.id, h.title, h.habit_type, h.target_days, h.frequency, h.created_at,
                   COUNT(CASE WHEN l.status IN (1, 2, '1', '2') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status IN (2, '2') THEN 1 END) as micro_count,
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
            SELECT h.id, h.title, h.habit_type, h.target_days, h.frequency, h.created_at,
                   COUNT(CASE WHEN l.status IN (1, 2, '1', '2') THEN 1 END) as completed_count,
                   COUNT(CASE WHEN l.status IN (2, '2') THEN 1 END) as micro_count,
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
        cursor = await db.execute("SELECT COUNT(*) FROM habit_logs WHERE status IN (1, 2, '1', '2')")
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