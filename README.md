# صياد الألعاب المجانية | Free Games Hunter 🎮🏹

بوت Telegram احترافي يصطاد الألعاب المدفوعة التي أصبحت مجانية 100% (Free to Keep) على Steam و Epic Games Store و GOG، ويرسل إشعاراً فورياً للمستخدمين وللقناة العامة.

- البوت: `@FreeGamesHunterEG_bot`
- القناة المقترحة (غير مؤكدة بعد): `@FreeGamesHunterEG`
- اللغات: العربية والإنجليزية — المنطقة الافتراضية: مصر (EGP)، وقابلة للتغيير

## الفكرة باختصار

قوة البوت ليست في الأوامر، بل في **التحقق**. السعر الحالي = 0 وحده لا يكفي أبداً.
العرض لا يُنشر إلا إذا تحققت كل الشروط:

1. السعر الأصلي أكبر من صفر.
2. السعر الحالي صفر وخصم 100% حقيقي.
3. تاريخ الأسعار يثبت أن اللعبة كانت مدفوعة قبل ذلك (IsThereAnyDeal).
4. ليست Free to Play ولا Free Weekend ولا تجربة مؤقتة ولا عنواناً مؤقتاً مثل "Mystery Game".

تفاصيل التحقق الحي (Phase 0) موجودة في ملف `PHASE-0-VERIFICATION.md` — اقرأه أولاً.

## المميزات

- **اكتشاف تلقائي 24/7**: فحص متباعد (Epic كل 10 دقائق، Steam و GOG كل 15 دقيقة افتراضياً)، وكل منصة لها وقت فحص يقدر الأدمن يغيره من لوحة التحكم ويتطبق فوراً من غير Restart (الحد الأدنى: Epic 5 دقائق، Steam و GOG 10 دقائق).
- **اشتراك إجباري في القناة**: `/start` و `/help` و `/language` مجانية من غير اشتراك، وباقي الأوامر تتطلب العضوية في القناة. زر "اشترك" + زر "تحققت، اشتركت". الأدمن معفي. خيار "لعبة تذوق واحدة" موجود لكنه **مغلق افتراضياً** (`TEASER_ENABLED=false`).
- **بطاقات عروض احترافية**: صورة الغلاف، السعر الأصلي مشطوب، FREE 100% OFF، تاريخ الانتهاء والعد التنازلي، النوع، رابط المتجر الرسمي، شارة "لعبة كاملة / DLC" و "Free to Keep"، وأزرار: 🎁 احصل عليها مجاناً، 🔍 تفاصيل، 🌐 المتجر، ✅ خدتها.
- **زر "خدتها"**: يوقف تنبيهات الانتهاء لهذه اللعبة، ويضيف سعرها الأصلي لعداد توفيرك.
- **عداد "وفّرت كام؟"** (`/mysavings`): مجموع الأسعار الأصلية للألعاب التي أخذتها، بالجنيه، مع ترتيب شهري مجهول (للموافقين فقط).
- **لازم تلحق** (`/hurry`): العروض التي تنتهي خلال أقل من 24 ساعة في رسالة واحدة مرتبة من الأقرب، مع تنبيهات قبل الانتهاء بـ 24 و 6 و 1 ساعة.
- **Wishlist**: حتى 3 ألعاب للمستخدم العادي، ولا نهائي للأدمن، والحد قابل للتغيير من لوحة الأدمن. لكل لعبة نسبة تنبيه خاصة بها (100/90/75/50% أو مخصصة). تنبيه الخصم أقل من 100% يقول بوضوح إنه خصم وليس Free to Keep.
- **بحث ومقارنة** (`/search اسم اللعبة`): الحالة والسعر والتاريخ، وجدول مقارنة بين المنصات عبر ITAD plain id مع تمييز أفضل عرض.
- **خصومات** (`/deals`): خيارات متداخلة — اختر نسبة الخصم (50/75/90/95/100% أو مخصصة) ثم النوع (الكل أولاً، ثم Action, Adventure, RPG, Story Rich, Indie, Strategy, Horror, Simulation, Multiplayer).
- **إشعارات ذكية**: اختيار المنصات، حد أدنى للخصم، الأنواع المفضلة، منع التكرار (مفتاح فريد platform + external_id + offer_start + سجل إشعارات)، وطابور بث بحد ~20 رسالة/ثانية مع إعادة المحاولة.
- **ملخص يومي 19:00** بتوقيت القاهرة للقناة (و DM لمن فعّله).
- **لوحة أدمن جبارة** (`/admin`): لوحة معلومات (مستخدمون، عروض، حالة المصادر، آخر فحص)، بحث/حظر مستخدمين، حد Wishlist، تشغيل/إيقاف المصادر، وقت الفحص لكل منصة، إعادة فحص يدوي، بث جماعي مع معاينة، سجل آخر 20 خطأ.
- **مناطق متعددة**: EG (افتراضي)، SA، AE، US، TR، GB، DE، FR. الفحص المجدول على مصر دائماً؛ تغيير المنطقة للمستخدم يعمل تحققاً حياً للعبة نفسها فقط، وليس فحصاً كاملاً لـ 8 مناطق.
- **حدود استخدام (Rate Limiting)**: Cooldown لكل مستخدم (`/search` كل 10 ثوانٍ، `/free` كل 30 ثانية)، ونتائج `/free` و `/search` مخزنة 10–15 دقيقة، و Retry مع Exponential Backoff.

## الأوامر

`/start` `/help` `/free` `/today` `/new` `/steam` `/epic` `/gog` `/ending` `/hurry` `/history` `/search <name>` `/deals` `/wishlist` `/mysavings` `/settings` `/language` `/region` `/subscribe` `/unsubscribe` `/status` `/admin` `/ban <user_id>`

## التشغيل

### 1) المتطلبات

Python 3.12+

### 2) الإعداد

```bash
cp .env.example .env
# املأ .env — انظر الجدول أدناه
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

| متغير | معناه |
|---|---|
| `BOT_TOKEN` | توكن البوت من @BotFather — **إلزامي للتشغيل، ولا يبدأ البوت بدونه** |
| `ITAD_API_KEY` | مفتاح مجاني من https://isthereanydeal.com/apps/my/ — **إلزامي لتاريخ أسعار Steam** |
| `ADMIN_IDS` | أرقام Telegram الخاصة بالأدمن، مفصولة بفواصل |
| `CHANNEL_USERNAME` | يوزر القناة العامة، مثلاً `@FreeGamesHunterEG` |
| `CHANNEL_ID` | اختياري — رقم القناة إن وجد |
| `DATABASE_URL` | افتراضياً `sqlite+aiosqlite:///./data/bot.db` — للانتقال لـ PostgreSQL ضع رابط `postgresql+asyncpg://...` |
| `DEFAULT_REGION` | `EG` افتراضياً |
| `DEFAULT_LANGUAGE` | `ar` افتراضياً |
| `TEASER_ENABLED` | `false` افتراضياً |
| `DIGEST_TIME` | `19:00` افتراضياً |

### 3) التشغيل

```bash
.venv/bin/python -m telegram_free_games_bot.main
# فحص الصحة من غير توكن:
.venv/bin/python -m telegram_free_games_bot.health
# الاختبارات:
.venv/bin/python -m pytest -q
```

### 4) Docker

```bash
docker compose up -d --build
# للانتقال لـ PostgreSQL: فعّل خدمة db في docker-compose.yml
# واضبط DATABASE_URL في .env
```

## هيكل المشروع

```
telegram_free_games_bot/
├── main.py                 # نقطة الدخول: DB + scheduler + dispatcher + polling
├── health.py               # فحص صحة من غير توكن
├── config/                 # settings (pydantic-settings) + regions
├── database/               # models + repositories (SQLAlchemy async)
├── services/               # epic.py steam.py gog.py itad.py verifier.py
│                           # normalizer.py dedup.py price_compare.py
│                           # wishlist_matcher.py savings.py notifications.py
│                           # scanner.py alerts.py http.py
├── scheduler/              # APScheduler + إعادة جدولة حية لوقت الفحص
├── bot/                    # handlers/ keyboards/ middlewares/ filters/ i18n/
├── admin/                  # إعادة تصدير لوحة الأدمن (التنفيذ في bot/handlers/admin.py)
└── utils/                  # formatting / time / cache / logging
tests/                      # pytest — كلها Mocked، لا شبكة حية
```

## الحدود الصادقة (من Phase 0)

- **Epic**: الفيد الرسمي يرجع الأسعار بالدولار حتى مع `country=EG` — سعر مصر يأتي من ITAD/صفحة المتجر. الفيد غير موثق رسمياً وقد يتغير شكله.
- **Steam**: لا يوجد Feed رسمي للألعاب المجانية. الاكتشاف من ITAD deals + التحقق من Steam Store API. **بدون مفتاح ITAD، فحص Steam يتوقف برسالة خطأ واضحة** ولا يخمن أي عرض.
- **GOG**: لا يوجد Feed رسمي. الاكتشاف من `giveaway/api/get` (404 = لا يوجد giveaway)، وكتالوج السعر صفر يشمل الألعاب المجانية دائماً فلا يصلح للاكتشاف وحده.
- **SteamDB**: ممنوع الـ scraping حسب FAQ الخاصة بهم — لا يوجد أي كود Scraping له في المشروع (ذكر الاسم موجود فقط في تعليق يمنع ذلك).
- لا توجد أي بيانات ألعاب مخترعة في كود الإنتاج. ملف `tests/fixtures/epic_sample.json` هو **TEST FIXTURE** فقط لاختبار الـ Parser.
- لم يتم التحقق الحي بالنشر (لا توكن حقيقي ولا قناة) — انظر `DELIVERY.md`.
