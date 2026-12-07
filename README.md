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

### 9. 🟡 Mikro-bajarish
* Har bir belgilash tugmasida **✅ Bajardim**, **🟡 Mikro (5 daq)** va **❌ Bajarmadim** bor.
* Mikro versiya streak'ni uzmaydi va foizda bajarilgan sanaladi, lekin statistikada va Excel'da alohida ko‘rsatiladi ("Shundan mikro").

### 10. 🌅 Ertalabki kayfiyat so‘rovi va bugungi reja
* Har kuni belgilangan vaqtda (standart 08:00) bot kayfiyat va energiyani so‘raydi. O‘sha kuni kayfiyat allaqachon belgilangan bo‘lsa, so‘ramaydi.
* Javobga qarab **bugungi reja** chiqadi: qat’iy vaqtli vazifalar, hozirgi holatga eng mos ko‘nikmalar (🎯) va yengilroq variantlar (🌿).
* **Energiya zinapoyasi:** Yuqori energiya → Fokus → Oddiy → Charchagan → Tushkun. Kuchli kunda yengilroq ko‘nikmalar ham taklif qilinadi, charchagan kunda og‘irlari yashiriladi.
* Vaqtni o‘zgartirish yoki o‘chirish: **⚙️ Sozlamalar → 🌅 Ertalabki so‘rov vaqti**.

### 11. 🧠 Kayfiyat va natija tahlili
* Har bir kun uchun o‘sha kungi kayfiyat (kunning oxirgi belgisi) va bajarilgan odatlar foizi yonma-yon hisoblanadi.
* Tahlil: kayfiyat bo‘yicha natija, eng ko‘p tushib qolgan va 100% barqaror odatlar, mikro versiya necha marta zanjirni saqlagani, hafta kunlari bo‘yicha farq va qisqa xulosa.
* Yakshanba hisobotida alohida xabar bo‘lib keladi; **📊 Statistika → 🧠 Kayfiyat va natija tahlili** orqali 30 kunlik tahlilni istalgan payt ko‘rish mumkin.
* Haftalik Excel'da "Kunlik ko‘rinish" jadvali: sana, hafta kuni, kayfiyat, reja, bajarildi, mikro, natija.

### 12. 📅 Kechagi kunni belgilash va ⏰ eslatmani kechiktirish
* Belgilash tugmasida sana saqlanadi: kechagi 22:00 xabaridagi tugma yarim tundan keyin bosilsa ham **kechaga** yoziladi. Faqat bugun va kecha uchun belgilash mumkin.
* **🌙 Kunlik hisobot** kecha belgilanmay qolgan odatlarni topib, ularni belgilashni taklif qiladi.
* Challenge eslatmasida **⏰ 30 daq keyin** tugmasi bor (kuniga ko‘pi bilan 3 marta). Kechiktirilgan eslatmalar bazada saqlanadi, bot qayta ishga tushsa ham yo‘qolmaydi.
* Jarayonni bekor qilish uchun istalgan payt **/cancel** buyrug‘i.

### 13. ❄️ Streak muzlatish
* Oyiga 1 kun (`database.FREEZES_PER_MONTH`) muzlatish mumkin: o‘sha kuni bajarilmagan odatlar zanjirni uzmaydi. Bitta muzlatish shu kundagi **barcha** odatlarni qoplaydi.
* Qo‘lda: **⚙️ Sozlamalar → ❄️ Streak muzlatish → Bugunni muzlatish** (kasallik, safar).
* Avtomatik: har kuni 00:05 da kecha qoldirilgan odatning streak'i kamida 3 kun bo‘lsa (`MIN_STREAK_TO_PROTECT`), bot kunni o‘zi muzlatadi va xabar beradi.
* Muzlatish faqat streak'ga ta’sir qiladi, foizlar halol qoladi.

### 14. ⏱ Fokus rejimi odatga bog‘langan
* Vaqt tanlangach bot qaysi ko‘nikma ustida ishlashni so‘raydi (yoki odatga bog‘lamasdan boshlash mumkin).
* Sessiya oxirigacha davom etsa, ko‘nikma bugun uchun avtomatik ✅ belgilanadi. Erta to‘xtatilsa, o‘tgan daqiqalar qayd etiladi va belgilash (🟡 mikro) taklif qilinadi.
* Sessiyalar bazada saqlanadi: bot qayta ishga tushsa ham taymer yo‘qolmaydi (har daqiqalik zaxira job yakunlaydi).
* Fokus daqiqalari statistikada (har ko‘nikma va jami) va haftalik tahlilda ko‘rinadi.

### 15. 🗓 Kalendar-heatmap
* So‘nggi 13 hafta GitHub uslubidagi rasm: har katak — bir kun. Umumiy (kunlik foiz) yoki bitta odat bo‘yicha (✅ / 🟡 / ❌ / ❄️).
* **📊 Statistika → 🗓 Kalendar** yoki odat kartasidagi **🗓 Kalendar** tugmasi. Rasm Pillow bilan xotirada chiziladi (kirill harflari ham qo‘llanadi).

### 16. 🚧 "Nima xalaqit berdi?"
* ❌ bosilganda ixtiyoriy sabab so‘raladi: Charchoq, Vaqt yetmadi, Kasallik, Unutdim, Kayfiyat yo‘q yoki o‘z matningiz.
* Tahlilda "asosiy to‘siqlar" sanaladi va eng ko‘p uchragan to‘siqqa mos amaliy maslahat beriladi.

### 17. ✅ Kunlarni o‘zi tanlash va 🔢 "Haftada N marta"
* Yangi chastotalar: istalgan hafta kunlari (masalan, Du, Ch, Sh) yoki haftada 1–6 marta istalgan kuni.
* "Haftada N marta" odati me’yor bajarilguncha har kuni check-in va eslatmalarda ko‘rinadi (`bu hafta 1/3`), streak **haftalarda** hisoblanadi, joriy hafta tugamaguncha bajarilmagan martalar "qarz" hisoblanmaydi.
* Odat qo‘shishda ham, tahrirlashda ham tanlash mumkin.

### 18. 👥 Guruh challenge (faqat tanishlar orasida)
* Asosiy menyudagi **👥 Guruh challenge** orqali yaratiladi: nom, turi, chastota, vaqt yoki energiya, muddat, boshlanish kuni (bugun / ertaga / keyingi dushanba) va **rejim**:
  * **📋 Oddiy** — har kuni kim bajargani va kim bajarmagani e’lon qilinadi, xolos;
  * **👥 Jamoaviy zanjir** — qo‘shimcha ravishda guruh zanjiri: kuni bilan qatnashchilarning kamida 80% i bajarsa davom etadi. Muzlatgan qatnashchi o‘sha kuni uzrli hisoblanadi.
* **Maxfiylik:** taklif havolasi yopiq (tasodifiy kod), har bir qo‘shilish so‘rovini yaratuvchi tasdiqlaydi. Qatnashchilar faqat shu challenge bo‘yicha belgilar va streak’ni ko‘radi — kayfiyat, boshqa odatlar va to‘siq izohlari hech kimga ko‘rinmaydi.
* Har bir qatnashchi uchun oddiy odat yaratiladi, shuning uchun mikro, muzlatish, kalendar va tahlil o‘zgarishsiz ishlaydi. Kech qolganlar boshlangandan keyin 3 kun ichida qo‘shila oladi; ularning odati challenge bilan birga tugaydi.
* **Kartada:** bajarilish foizi bo‘yicha reyting (🥇🥈🥉), streak, mikro soni, jamoaviy zanjir va "bugun zanjir uchun yana N kishi kerak".
* **👋 Turtki:** bugun hali belgilamagan qatnashchiga bir bosishda eslatma (bir odamga kuniga ko‘pi bilan 1 ta; xohlagan odam turtkilarni o‘chirib qo‘yadi). Turtki xabarida darhol belgilash tugmalari bor.
* **Kunlik natija (22:30):** challenge Telegram guruhiga ulangan bo‘lsa — guruhga bitta xabar, aks holda har bir qatnashchiga shaxsan. Guruhga ulash ixtiyoriy: kartadagi **💬 Guruh chati** → "Guruhga qo‘shish" (yoki guruhda `/ulash KOD`). Ulashni faqat yaratuvchi qila oladi; bot guruhdan chiqarilsa natijalar avtomatik shaxsiy xabarlarga qaytadi.
* Oxirgi kuni yakuniy natija: reyting, guruhning umumiy foizi va jamoaviy zanjir. Yaratuvchi qatnashchini chiqara oladi yoki challenge’ni muddatidan oldin yakunlay oladi; chiqqan qatnashchining odati shaxsiy odat sifatida qoladi.
* Cheklovlar: bitta challenge’da 30 kishigacha, bir kishi bir vaqtda 3 tagacha challenge’da.

### 19. ✉️ Taklif yoki shikoyat va 📚 odat shablonlari
* **/feedback** yoki **⚙️ Sozlamalar → ✉️ Taklif yoki shikoyat yozish**: xabar bot egasiga yetadi, javob shu chatga keladi (kuniga 5 tagacha).
* Yangi odat qo‘shishda **📚 Tayyor shablondan tanlash** — bir bosishda odat yaratiladi, keyin istalgan parametrini tahrirlash mumkin.

---

## 📁 Loyiha tuzilishi

```text
holatni-boshqarish/
├── database.py         # SQLite ma'lumotlar bazasi, jurnallar, statistika va chastota hisobi
├── handlers.py         # Bot buyruqlari, menyular, FSM holatlari, fokus rejimi va sozlamalar
├── keyboards.py        # Reply va Inline klaviaturalar (minimalist dizayn)
├── states.py           # Aiogram FSM holatlari (AddHabitFSM, EditHabitFSM)
├── excel_reporter.py   # Haftalik va oylik professional Excel hisobotlari va diagrammalar
├── reports.py          # Haftalik/oylik hisobotni tayyorlash (scheduler va tugmalar uchun yagona joy)
├── insights.py         # Kayfiyat va natija tahlili (kunlik ko'rinish, to'siqlar, xulosalar)
├── challenges.py       # Guruh challenge'lari: taklif, tasdiq, reyting, jamoaviy zanjir, turtki, guruhga ulash
├── admin.py            # Admin: xato xabarlari, analitika, fikr-mulohaza, maslahat va shablonlarni boshqarish
├── heatmap.py          # 13 haftalik kalendar-heatmap rasmi (Pillow)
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
# Bir nechta admin kerak bo'lsa (ixtiyoriy):
# ADMIN_IDS=123456789,987654321
```
*(Telegram ID'ingizni bilish uchun Telegram'da `@userinfobot` ga yozishingiz mumkin).*

### 5. Botni ishga tushiring:
```bash
python3 main.py
```

---

## ⏰ Rejalashtirilgan avtomatik eslatmalar jadvali (GMT+5):
* **Har daqiqada:** Aniq vaqtli Challenge odatlarini tekshirish va eslatma yuborish.
* **Har daqiqada:** Ertalabki kayfiyat so‘rovi vaqti kelgan foydalanuvchilarga so‘rov va kechiktirilgan (⏰ 30 daq) eslatmalarni yuborish.
* **Har daqiqada:** Bot qayta ishga tushgan bo‘lsa, muddati o‘tgan fokus sessiyalarini yakunlash.
* **Har kuni 00:05 da:** Kecha qoldirilgan odatlar uchun avtomatik streak muzlatish.
* **Har kuni 22:30 da:** Guruh challenge'larining kunlik natijasi (guruhga yoki shaxsan), oxirgi kuni yakuniy natija.
* **Har yakshanba 21:00 da:** Adminlarga haftalik analitika hisoboti.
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
| **Analitika** | `📈 Analitika` | `/analytics` | Faol foydalanuvchilar (kun/7/30), yangi foydalanuvchilar, 1/7/30-kun retention, yo'l (/start → odat → belgi → 7 kun), funksiyalar ishlatilishi. Har yakshanba 21:00 da avtomatik keladi. Faqat umumiy raqamlar |
| **Fikrlar** | `✉️ Fikrlar` | — | Foydalanuvchilarning taklif va shikoyatlari; `↩️ Javob berish` orqali bot nomidan javob qaytarish |
| **Maslahatlar** | `📝 Maslahatlar` | — | Har bir kayfiyat uchun zaxira maslahatlarni qo'shish va o'chirish (kodga tegmasdan) |
| **Odat shablonlari** | `📚 Odat shablonlari` | — | Shablon qo'shish (`Nomi \| skill \| focus \| 30 \| weekly:3`) va o'chirish |
| **Xato xabarlari** | — | — | Botda xato chiqsa barcha adminlarga Telegram'da traceback bilan xabar keladi (bir xil xato 10 daqiqada bir marta) |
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

