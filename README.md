# ABIBOZOR backend (Django 5.2 LTS + DRF)

Email yoki telefon va parol bilan kirish, kod bilan tasdiqlash va parol tiklash, e'lonlar va chat.

## Ishga tushirish
```bash
cd backend
virtualenv .venv            # yoki: python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createcachetable
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver
```
Admin panel: http://localhost:8000/admin/. Testlar: `.venv/bin/python manage.py test` (~30 soniya)

## API
Kirish holati HttpOnly sessiya cookie'sida turadi. Yozuvchi so'rovlarga `X-CSRFToken` sarlavhasi kerak,
qiymati `csrftoken` cookie'sida. Uni `GET me/` beradi, kirgandan keyin u yangilanadi.

| So'rov (`/api/auth/...`) | Yuboriladi | Qaytadi |
|---|---|---|
| `GET me/` | | `{"user": {...}}` yoki `{"user": null}` |
| `POST register/` | `login, password, name, accept_terms, marketing?, region?` | 204, kod yuboriladi |
| `POST register/` | o'shalar va `code` | 201 `{"user"}`, darrov kirgan holda |
| `POST login/` | `login, password` | `{"user"}` |
| `POST code/` | `login, purpose=reset` | 204 (hisob yo'q bo'lsa ham) |
| `POST reset/` | `login, code, password` | `{"user"}`, boshqa qurilmalar chiqib ketadi |
| `POST logout/` | | 204 |
| `PATCH me/` | `name?, region?` | `{"user"}` |
| `POST password/` | `current, new` | 204, boshqa qurilmalar chiqib ketadi |
| `DELETE me/` | | 204, hisob va e'lonlari o'chadi |

Xatolar kod bilan keladi, matnini sayt tanlaydi: `{"errors": {"login": "taken"}}`.
Maydonga bog'liq bo'lmagani `form` ichida: `wrong_credentials`, `throttled`, `not_authenticated`, `permission_denied`.

`login` email yoki `+998` raqam. Parol: kamida 9 belgi, katta va kichik harf, raqam.
Kod 6 xonali, 10 daqiqa, 5 urinish; qayta so'rash 60 soniyadan keyin, soatiga 5 tagacha.

### Kod yuborish
`.env` da `EMAIL_HOST...` yoki `ESKIZ_...` bo'sh bo'lsa, `DEBUG=1` da kod Django terminaliga chiqadi,
`DEBUG=0` da esa ro'yxatdan o'tib bo'lmaydi. Haqiqiy yuborish (SMTP va eskiz.uz) hali sinalmagan.
Eskiz'da SMS matni (`accounts/delivery.py`) oldindan tasdiqlatilishi kerak.

## E'lonlar
| So'rov (`/api/ads/...`) | Kim | Vazifasi |
|---|---|---|
| `GET ?q&cat&region&min&max&cur&condition&tag&seller&sort&page&limit&since` | hamma | qidiruv: `{"count", "more", "results", "fresh"?}` |
| `GET ?ids=1,2` | hamma | berilgan e'lonlar, nofaoli ham |
| `POST` | kirgan | yangi e'lon, soatiga 30 ta |
| `GET mine/` | kirgan | o'z e'lonlari |
| `GET counts/` | hamma | bo'limlardagi e'lon soni |
| `GET, PATCH, DELETE <id>/` | o'zgartirish faqat egasiga | bitta e'lon |
| `GET <id>/phone/` | hamma, soatiga 300 | raqam ro'yxatlarda berilmaydi |
| `POST <id>/view/` | hamma | ko'rish, bir odam kuniga bir marta |
| `POST <id>/report/` | hamma, soatiga 30 | shikoyat, admin panelda ko'rinadi |

Rasm `multipart/form-data` bilan keladi: fayllar `images` da, tartibi `order` da. `order=12,new,7` degani:
oldingi 12-rasm, yangi fayl, oldingi 7-rasm. Ro'yxatda yo'q eski rasm o'chadi, `order` yuborilmasa rasmlar tegilmaydi.
Rasm 1600 px JPEG qilib qayta yoziladi, `media/` ichida turadi, e'lon o'chsa fayli ham o'chadi.

## Chat
| So'rov (`/api/chats/...`) | Kim | Vazifasi |
|---|---|---|
| `GET` | kirgan | o'z suhbatlari, `unread` bilan. Bo'sh suhbat sotuvchiga ko'rinmaydi |
| `POST` `ad` | kirgan, soatiga 30 | e'lon bo'yicha suhbat ochadi yoki borini qaytaradi |
| `GET <id>/messages/?limit` | ishtirokchi | oxirgi xabarlar: `{"more", "results"}` |
| `POST <id>/messages/` `text` yoki `price` | ishtirokchi, daqiqasiga 30 | xabar. `price` (narx taklifi) faqat xaridordan |
| `POST <id>/read/` `last` | ishtirokchi | shu xabargacha o'qildi |

Boshqalarga suhbat 404 qaytaradi, admin panelda ham ko'rinmaydi. Sayt yangi xabarni davriy so'rov bilan oladi.

## Serverga qo'yishda (Railway)
- Postgres qo'shing: `DATABASE_URL` o'zi keladi.
- Volume qo'shing (masalan `/data`) va `MEDIA_ROOT=/data/media` qo'ying. Rasmlar shu yerda turadi, qayta ishga tushganda o'chmaydi.
- Sozlamalar: `DEBUG=0`, `SECRET_KEY` (uzun tasodifiy), `ALLOWED_HOSTS` va `CSRF_TRUSTED_ORIGINS` (sayt manzili, `https://` bilan), `TRUSTED_PROXIES=1`.
- `startCommand` (`railway.json`): migratsiya, kesh jadvali, keyin gunicorn. Statik fayllarni WhiteNoise beradi, rasmlarni Django beradi.
- Rasmlar Django orqali o'tadi: yuqori yuklama bo'lsa, keyinroq CDN yoki Railway'dan tashqari ombor kerak bo'ladi.
- Hali sinalmagan: Postgres'da ishlash (faqat SQLite'da sinalgan).

Sayt API'ga Next proksisi (`/api/...`) orqali murojaat qiladi. Bunda Django hamma tashrifchini bitta IP'da ko'radi
va urinishlar chegarasi hammaga umumiy bo'lib qoladi. Shuning uchun nginx `/api/` ni to'g'ridan-to'g'ri Django'ga
yuborsin, `X-Forwarded-For` ga haqiqiy IP'ni yozsin va `TRUSTED_PROXIES=1` qo'yilsin.
# abibozorbacent
