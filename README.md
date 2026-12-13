# SmartDesk SaaS starter

Bu — Flask + PostgreSQL uchun boshlang‘ich ko‘p-do‘konli SaaS loyihasi. Login, ro‘yxatdan o‘tish, do‘konlar bo‘yicha ajratilgan mijozlar/buyurtmalar, CSV eksport, CSRF himoyasi, bekor qilingan buyurtmalarni balansdan chiqarish, 7 kunlik diagramma va Docker/Gunicorn sozlamalari bor.

## Muhim
- Bu boshlang‘ich versiya; eski SmartDesk interfeysingizdagi grafiklar, JSON backup/restore va boshqa mavjud funksiyalarni avtomatik ravishda ko‘chirib olmaydi.
- Hozir `db.create_all()` ishlatiladi. Haqiqiy ishlab chiqarish uchun keyin Flask-Migrate/Alembic migratsiyalarini qo‘shish kerak.
- Tarif/to‘lovlar, email tasdiqlash, parolni tiklash, rate limiting, audit log va administrator paneli hali yo‘q.
- Birinchi marta ommaga ochishdan oldin xavfsizlik tekshiruvi va boshqa tenant ma’lumotiga kirish testlarini bajaring.

## Lokal ishga tushirish (Windows)
1. Python 3.12 o‘rnating.
2. PowerShell’da loyiha papkasini oching.
3. Virtual muhit:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
4. `.env.example` nusxasini `.env` qiling va `SECRET_KEY` qiymatini uzun tasodifiy qiymatga almashtiring. Hozirgi kod `.env` faylini o‘zi yuklamaydi; o‘zgaruvchilarni hosting panelida kiriting yoki lokal PowerShell’da set qiling:
   ```powershell
   $env:SECRET_KEY = "uzun-tasodifiy-maxfiy-kalit"
   $env:DATABASE_URL = "sqlite:///smartdesk.db"
   $env:COOKIE_SECURE = "0"
   python app.py
   ```
5. Brauzerda http://127.0.0.1:5000 oching.

## Hostingga chiqarish
1. Python 3.12 web service yoki Docker qo‘llaydigan VPS tanlang.
2. PostgreSQL yarating va hosting bergan connection string’ni `DATABASE_URL` muhit o‘zgaruvchisiga joylang.
3. `SECRET_KEY` uchun noyob, tasodifiy va uzun qiymat o‘rnating; uni GitHub’ga yuklamang.
4. `COOKIE_SECURE=1` qiling, HTTPS yoqilganini tekshiring.
5. Start command: `gunicorn app:app --workers 2 --threads 4 --timeout 60`
6. Hostingdagi health-check path: `/health`.
7. Domen registratorida hosting bergan IP/target uchun A yoki CNAME yozuvini sozlang. IP’ni hosting provayder beradi; kod ichiga IP yozilmaydi.
8. HTTPS sertifikatini hosting yoki reverse proxy orqali yoqing.
9. Avtomatik PostgreSQL backup yoqing va alohida backup’dan tiklashni sinang.

## VPS’da qo‘lda ishlatish
- Python 3.12 va paketlarni o‘rnating.
- PostgreSQL yarating.
- `pip install -r requirements.txt`
- Muhit o‘zgaruvchilarini sozlang.
- `gunicorn app:app --bind 127.0.0.1:8000 --workers 2 --threads 4`
- Nginx reverse proxy va TLS sertifikati sozlang. Gunicorn’ni bevosita internetga ochmang.

## Domen va IP
Domen yoki hosting IP manzilini kod oldindan bilolmaydi. Hosting xarid qilingach, panelda berilgan IP/target DNS yozuvlariga qo‘yiladi. `.uz` domeni mavjudligini va narxini registratorda tekshiring.


## Balans va diagramma
- Dashboard balansi bekor qilinmagan buyurtmalar summasidan hisoblanadi.
- Buyurtma holati `cancelled` bo‘lsa, u balans va tushum diagrammasiga qo‘shilmaydi.
- Buyurtma yana boshqa holatga o‘tkazilsa, summa avtomatik ravishda qayta hisobga kiradi.
- Balans alohida pul hisobvarag‘i emas; u buyurtmalar summasining hisoblangan ko‘rinishi.
- Diagramma oxirgi 7 kunning tushumi va buyurtmalar sonini ko‘rsatadi. Chart.js kutubxonasi internet orqali yuklanadi.
