# ⚡ Holatni Boshqarish — Intellektual Habit & Mood Tracker Bot

Ushbu Telegram bot insonning kayfiyati, energiya darajasi va kunlik holatiga mos ravishda odat hamda ko‘nikmalarni shakllantirishga yordam beruvchi shaxsiy intellektual yordamchidir. 

Bot qat’iy va quruq majburiyatlar o‘rniga, **Atomic Habits** (Atom odatlar) va zamonaviy xulq-atvor psixologiyasi tamoyillari asosida ishlaydi: yuqori quvvatda katta marralarni, charchoq paytida esa **mikro-qadamlar**ni taklif qiladi.

---

## 🌟 Asosiy imkoniyatlar va xususiyatlar

### 1. ⚡ Kayfiyat va Energiya darajasiga mos tavsiyalar
Foydalanuvchi hozirgi holatini belgilaydi:
* ⚡ **Yuqori energiya (Super)** — Katta kuch va chuqur diqqat talab qiluvchi vazifalar.
* 🎯 **Fokuslangan & Xotirjam** — Chuqur diqqat, kitob mutolaasi, ta'lim.
* 😐 **Oddiy / Rutina** — Rejadagi kundalik odatiy mashg‘ulotlar.
* 😴 **Charchagan / Kam quvvat** — O‘zingizni zo‘riqtirmaydigan yengil vazifalar.
* 😔 **Tushkun / Stress** — Ruhiy dam olish, o‘zingizni tiklash va xotirjamlik.

### 2. 💡 Zaxira tavsiyalar (Default Advice) & Mikro-odatlar
* Agar foydalanuvchi tanlagan kayfiyat bo‘yicha shaxsiy odati bo‘lmasa, bot quruq qolmasdan o‘sha holat uchun psixologik, aqliy yoki jismoniy **zaxira maslahatlar** beradi.
* **Mikro-odatlar qoidasi:** Charchoq yoki stress paytida bot foydalanuvchiga odatni butunlay tashlab qo‘ymaslik uchun uning kichik variantini taklif qiladi (*"Atigi 5 daqiqa bajaring yoki 1 bet o‘qing — zanjir (streak) uzilmasin!"*).

### 3. 📅 Odat chastotasi (Qaytarilish tartibi)
Har bir odatning o‘ziga xos takrorlanish tartibi bor:
* 🔄 **Har kuni** (Dushanba–Yakshanba)
* 🔀 **Kun ora** (1 kun tashlab)
* 📅 **Toq kunlar** (Dushanba, Chorshanba, Juma)
* 📅 **Juft kunlar** (Seshanba, Payshanba, Shanba)
* 🗓 **Haftada 1 kun** (Yakshanba)

> 💡 **Avtomatik aniq hisoblash:** Bot odat muddatiga (masalan: 30 kun) qarab siz tanlagan chastota necha marta kelishini mustaqil sanab chiqadi (masalan: 30 kunda "Haftada 1 kun" = 4 marta). Natijada 4 ta yakshanbada bajarsangiz, natijangiz 13% emas, **100% adolatli** hisoblanadi!

### 4. 🏆 Odat muddati yakunlanishi (Habit Graduation)
* Odat muddati to‘lgan kuni (masalan, 30 kunlik reja o‘tgach) soat **21:55** da bot tantanali xulosa yuboradi.
* Umumiy reja, haqiqiy bajarilgan soni, foizi va erishilgan mukofoti (Oltin, Kumush, Bronza kuboklari) ko‘rsatiladi.
* Tugmalar orqali odatni **yana yangi muddatga uzaytirish** yoki **faxriy arxivga o‘tkazish** mumkin.

### 5. 🔥 Streak (Uzluksizlik zanjiri)
* Odatlar ketma-ket bajarilgan kunlar soni kuzatib boriladi.
* `🔥 2 kunlik streak!` yoki `🔥🔥 7 kunlik uzluksizlik!` kabi motivatsion bildirishnomalar taqdim etiladi.

### 6. ⏱ Fokus rejimi (Pomodoro Timer)
* 🟢 **25 daqiqa** (Klassik Pomodoro)
* 🔵 **50 daqiqa** (Chuqur fokus)
* 🟡 **15 daqiqa** (Tezkor sessiya)
* Tugash vaqti hisoblanadi, xohlagan paytda to‘xtatish mumkin. Vaqt tugagach bot ovozli va matnli bildirishnoma beradi.

### 7. 📊 Avtomatik Haftalik va Oylik Excel hisobotlar
* **Har yakshanba 22:00 da:** Haftalik kayfiyatlar taqsimoti, odatlar samaradorligi va diagrammali Excel fayl yuboriladi.
* **Har oyning 1-sanasida 09:00 da:** O‘tgan oy uchun to‘liq Excel hisoboti va erishilgan medallar topshiriladi.

### 8. ⚙️ Minimalist va xavfsiz boshqaruv
* Asosiy ekranda faqat eng muhim kundalik 5 ta tugma bo‘ladi.
* Yangi odat qo‘shish, mavjud odatlarni to‘liq tahrirlash (nom, vaqt, energiya, havola, chastota, muddat) va o‘chirish xavfsiz **`⚙️ Sozlamalar`** bo‘limiga jamlangan.
* **Super Admin tekshiruvi:** Bot egasi (Admin) Sozlamalar menyusi orqali istalgan paytda haftalik va oylik hisobotlarni test qilib ko‘rishi mumkin.

---

## 📁 Loyiha tuzilishi

```text
holatni-boshqarish/
├── database.py         # SQLite ma'lumotlar bazasi, jurnallar, statistika va chastota hisobi
├── handlers.py         # Bot buyruqlari, menyular, FSM holatlari, fokus rejimi va sozlamalar
├── keyboards.py        # Reply va Inline klaviaturalar (minimalist dizayn)
├── states.py           # Aiogram FSM holatlari (AddHabitFSM, EditHabitFSM)
├── excel_reporter.py   # Haftalik va oylik professional Excel hisobotlari va diagrammalar
├── main.py             # Botni ishga tushirish, APScheduler eslatmalari (GMT+5)
├── requirements.txt    # Kerakli Python kutubxonalari ro‘yxati
├── .env                # Bot tokeni va Admin ID konfiguratsiyasi
├── .gitignore          # Git zaxira fayllari filtratsiyasi
├── mood_data.json      # Zaxira ma'lumotlar saqlagichi
└── reports/            # Generatsiya qilingan Excel fayllari jildi
```

---

## 🚀 O‘rnatish va Ishga tushirish yo‘riqnomasi

### 1. Repozitoriyani yuklab oling yoki oching:
```bash
cd holatni-boshqarish
```

### 2. Virtual muhit (Virtualenv) yarating va faollashtiring:
```bash
python3 -m venv venv
source venv/bin/activate  # macOS / Linux
# Windows uchun: venv\Scripts\activate
```

### 3. Barcha kutubxonalarni o‘rnating:
```bash
pip install -r requirements.txt
```

### 4. `.env` faylini to‘ldiring:
[`.env`](file:///Users/programmmerqetygmail.com/Gemini/holatni-boshqarish/.env) fayliga o‘zingizning Telegram BotFather'dan olgan tokeningiz va shaxsiy Telegram ID'ingizni yozing:
```env
BOT_TOKEN=123456789:ABCDEFGH_sizning_bot_tokeningiz
ADMIN_ID=123456789
```
*(Telegram ID'ingizni bilish uchun Telegram'da `@userinfobot` ga yozishingiz mumkin).*

### 5. Botni ishga tushiring:
```bash
python3 main.py
```

---

## ⏰ Rejalashtirilgan avtomatik eslatmalar jadvali (GMT+5):
* **Har daqiqada:** Aniq vaqtli Challenge odatlarini tekshirish va eslatma yuborish.
* **Har kuni 21:55 da:** Muddati to‘lgan odatlarni aniqlab, tantanali yakuniy hisobot (Graduation) yuborish.
* **Har kuni 22:00 da:** Bugun bajarilishi kerak bo‘lgan, lekin belgilanmagan skillar bo‘yicha kechki check-in.
* **Har yakshanba 22:00 da:** Haftalik tahlil, kayfiyat korrelyatsiyasi va Excel hisoboti.
* **Har oyning 1-kunida 09:00 da:** O‘tgan oy yakunlari, medallar va to‘liq oylik Excel jadvali.

---

## 👑 Super Admin Boshqaruv Paneli (Inline Tugmalar & Buyruqlar)

Botda `.env` faylidagi `ADMIN_ID` egasi uchun `⚙️ Sozlamalar` bo‘limi to‘liq **Super Admin Boshqaruv Paneli**ga aylanadi. Kundalik oddiy tugmalar menyuda allaqachon mavjud bo‘lgani sababli, sozlamalar bo‘limida faqat odatlarni boshqarish va maxsus administrator vositalari jamlangan:

| Bo‘lim / Funksiya | Inline Tugma | Slash Command | Tavsif |
|---|---|---|---|
| **Odat qo'shish** | `➕ Yangi odat qo'shish` | — | Yangi challenge yoki skill kiritish |
| **Odatlarni tahrirlash** | `📋 Odatlarni boshqarish & tahrirlash` | — | Odat nomi, chastotasi, vaqti, energiyasi, havolasi, muddatini tahrirlash va o'chirish |
| **Baza statistikasi** | `👥 Foydalanuvchilar soni & Statistika` | `/admin_stats`, `/admin_state`, `/admin_status` | Jami foydalanuvchilar, faol odatlar, bitiruvlar va qadamlar soni (shaxsiy ma'lumotlarsiz) |
| **Haftalik tahlil** | `📈 Haftalik Excel test` | `/test_weekly_report` | Haftalik korrelyatsiya va Excel jadvalini generatsiya qilish |
| **Oylik hisobot** | `📑 Oylik Excel test` | `/monthly_report` | Joriy oylik to'liq Excel hisoboti va diagrammani sinash |
| **Bitiruv tahlili** | `🏆 Bitiruv tahlili (/test_graduation)` | `/test_graduation` | Muddati to'lgan odatlarning yakuniy hisobotini test qilish |
| **Eslatmalarni sinash** | `🔔 Bildirishnomalarni sinash (/test_notifications)` | `/test_notifications` | Challenge va kechki 22:00 eslatma kartochkalarini adminga yuborib test qilish |

---

## 🛠 Ishlatilgan texnologiyalar
* **Python 3.9+**
* **Aiogram 3.x** — Asinxron Telegram bot freymvorki
* **aiosqlite** — Asinxron SQLite ma'lumotlar bazasi
* **APScheduler** — Vaqtga asoslangan asinxron rejalashtiruvchi
* **openpyxl** — Excel fayllari, formulalar va diagrammalar yaratish
* **python-dotenv** — Maxfiy o‘zgaruvchilarni boshqarish
* **tzdata** — Vaqt zonalarini (GMT+5) to‘liq ta'minlash

