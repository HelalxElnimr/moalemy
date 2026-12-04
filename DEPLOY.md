# دليل النشر والتشغيل (معلّمي)

> ما تم التحقق منه فعليًا مذكور في PHASE8.md. أي خطوة هنا تخص Supabase أو Render لم تُجرَّب على حسابك بعد لأنها تحتاج صلاحياتك.

## 000) المسار المجاني بدون بطاقة دفع (الموصى به للديمو، بيانات وهمية فقط)
**التركيب:** كل شيء مجاني ولا يحتاج بطاقة: **Supabase Free** (قاعدة البيانات فقط) + **Vercel Hobby** مشروعان من نفس المستودع (الـ API بـ Django كدالة Python، والموقع Next.js) + **Upstash Redis Free** (عدادات محاولات الدخول). لم نغيّر بنية التطبيق ولا أمانه: لم ننقل المنطق إلى Supabase Auth/Edge Functions لأن ذلك إعادة كتابة كاملة وإضعاف لقواعد الصلاحيات والـ RLS التي بنيناها واختبرناها (122 اختبار)؛ التعديل كان في إعدادات الاتصال فقط.

**الحدود (فُحصت 25 نوفمبر 2026):**
- Vercel Hobby: مجاني بدون بطاقة، لكن **للاستخدام الشخصي/غير التجاري فقط** (الديمو بلا مشكلة؛ أي استخدام تجاري يتطلب Pro 20$/شهر). الدالة: أقصى زمن طلب 300 ثانية، ذاكرة 2GB، حد الاستخدام الشهري (4 ساعات CPU فعّالة، 100GB نقل، مليون طلب). لا نوم طويل: أول طلب بعد خمول يتأخر ثواني (بداية باردة) وليس دقيقة.
- Upstash Redis Free: 250MB و500 ألف أمر شهريًا، بدون بطاقة للقواعد المجانية.
- Supabase Free: 500MB، يتوقف بعد 7 أيام خمول (يُعاد من اللوحة)، لا نسخ احتياطي يومي.
- لا مهام خلفية ولا ملفات محلية دائمة (التطبيق لا يحتاجها).

**ما تم اختباره هنا:** كل الاختبارات (122) تنجح في وضع الخوادم اللحظية (DB_CONN_MAX_AGE=0 + مجمّع اتصالات بوضع transaction + بدون prepared statements) وأيضًا مع Redis (جُرّب على خادم Redis محاكى). **لم يُختبر هنا:** النشر الفعلي على Vercel (لا حساب)، سلوك مجمّع Supabase مع `SET LOCAL ROLE`، Upstash الحقيقي، وأن Vercel يطلب أو لا يطلب تحقق هاتف عند التسجيل. افترض أول نشر يحتاج مراجعة.

**الخطوات:**
1. Supabase: مشروع جديد (Frankfurt)، نفّذ `ops/supabase_setup.sql`، غيّر كلمة مرور `moalemy_login`، أوقف Data API. من Connect انسخ: Session pooler (للترحيل، منفذ 5432) و **Transaction pooler** (للتطبيق، منفذ 6543).
2. الترحيل وإنشاء السوبر أدمن من جهازك مرة واحدة: نفس الخطوتين 3 و4 في القسم 00 بالأسفل (المتغيرات نفسها، مع منفذ 5432 ودور المالك).
3. Upstash: أنشئ قاعدة Redis مجانية، انسخ رابط `rediss://...` (هذا سر).
4. GitHub: مستودع **خاص** للمشروع بدون ملفات .env. (حساب GitHub مجاني بلا بطاقة.)
5. Vercel > Add New Project > اختر المستودع، **Root Directory = `apps/api`** (Framework: Django يُكتشف تلقائيًا من manage.py). المتغيرات: `MOALEMY_ENV=prod`، `SECRET_KEY`، `FIELD_ENCRYPTION_KEY` (نفس قيمة الخطوة 4 في القسم 00)، `ALLOWED_HOSTS=<دومين المشروع>.vercel.app`، `PUBLIC_WEB_URL=https://<دومين الموقع>.vercel.app`، `DB_HOST/DB_USER=moalemy_login.<project-ref>/DB_PASSWORD`، `DB_PORT=6543`، `DB_NAME=postgres`، `DB_SSLMODE=require`، `DB_SCHEMA=moalemy`، `DB_POOLER_TRANSACTION_MODE=1`، `DB_CONN_MAX_AGE=0`، `RLS_APP_ROLE=moalemy_app`، `REDIS_URL`، `WHATSAPP_PROVIDER=wa_me`، `WHATSAPP_SENDER`.
6. مشروع Vercel ثانٍ من نفس المستودع، **Root Directory = `apps/web`** (Next.js)، متغير واحد: `API_ORIGIN=https://<دومين API>.vercel.app` (يُقرأ وقت البناء، فأعد النشر لو غيّرته). المتصفح يكلّم الموقع فقط والموقع يحوّل `/api` للـ API فتبقى الكوكيز same-site.
7. اختبر: `<API>/api/v1/public/settings` ثم الموقع ثم دخول السوبر أدمن.

**متى لا يصلح:** عند أي بيانات حقيقية: Hobby غير تجاري، قاعدة Supabase المجانية تتوقف وبلا نسخ احتياطي، وFrankfurt = نقل بيانات خارج مصر. وقتها Supabase Pro + استضافة مدفوعة (القسم 1 وما بعده).

---
## 00) بديل: Render المجاني
(الوثائق الرسمية لـ Render تقول إن الخدمة المجانية لا تحتاج بطاقة، لكن منتدى Render يذكر أن البطاقة تُطلب أحيانًا للتحقق.)


**التوصية:** Supabase Free (قاعدة البيانات) + Render Free لخدمتين (API و Web) + Render Key Value Free (Redis)، كلها في منطقة **Frankfurt**، والملف الجاهز `render.free.yaml`. (المصادر وقت الفحص 25 نوفمبر 2026: render.com/docs/free, docs.railway.com/pricing/free-plan, pythonanywhere.com/whitelist)

حدود الخطة المجانية (من وثائق Render):
- الخدمة تنام بعد 15 دقيقة بدون زوار وتصحى في حوالي دقيقة (يظهر للمتصفح شاشة تحميل). الخدمتان بتناموا مع بعض، فأول فتح بعد خمول قد ياخد دقيقتين. افتح رابط الـ API ثم الموقع قبل أي عرض بدقيقتين.
- 750 ساعة تشغيل مجانية في الشهر للحساب كله؛ الخدمة النايمة لا تستهلك. لو خلصت تتوقف كل الخدمات المجانية لآخر الشهر. (لا تستخدم pinger دائم على الخدمتين لأن 2×744 ساعة أكبر من 750.)
- بدون Shell ولا pre-deploy job ولا disk دائم ولا نسخ احتياطي. لذلك الترحيل وإنشاء السوبر أدمن يتم من جهازك (الخطوة 3 و 4).
- Render ممكن يوقف خدمة مجانية تعمل ترافيك صادر كبير جدًا (مثل قاعدة بيانات خارجية)؛ للديمو غير مرجح.
- Render Postgres المجاني ينتهي بعد 30 يوم، فلا نستخدمه؛ نستخدم Supabase Free (500MB، يتوقف بعد 7 أيام خمول، بدون نسخ يومي).
- Redis المجاني في الذاكرة فقط: عدادات المحاولات تتصفّر عند إعادة تشغيله (لا يضر بالديمو).
- بريد SMTP صادر محجوب (لا نحتاجه، التنبيهات واتساب).

**غير مؤكد (لازم تجربه):** Render قد يطلب بطاقة دفع حتى للخدمات المجانية للتحقق، وبعض المستخدمين من مصر ذكروا رفض بطاقتهم في منتدى Render (أبريل 2025). لم أجد في وثائق Render قائمة دول مرفوضة. لو رفضت بطاقتك: جرّب بطاقة افتراضية دولار، أو الخيار البديل: الموقع (Next.js) على Vercel Hobby مجانًا (للاستخدام غير التجاري فقط) بدل الخدمة الثانية في Render.
بدائل فحصتها وغير مناسبة: Railway Free (دولار واحد شهريًا فقط ≈ 100MB رام طول الشهر، لا يكفي Django+Next)، PythonAnywhere Free (الإنترنت الخارج من قائمة سماح ومعه لا يصل لـ Supabase)، Fly.io (دولار تجريبي بلا بطاقة ثم 5$ شهريًا بعد إضافة بطاقة)، Google Cloud Run (يحتاج حساب فوترة ببطاقة).

الخطوات بالترتيب:
1. Supabase: أنشئ المشروع في Frankfurt، نفّذ `ops/supabase_setup.sql` من SQL Editor، غيّر كلمة مرور `moalemy_login` من اللوحة، أوقف Data API. من Connect انسخ بيانات **Session pooler** (host و port 5432). كلمات المرور تُكتب في لوحة Render أو في رابط vault فقط، ليس في الشات.
2. GitHub: ارفع المشروع في مستودع **خاص** (بدون ملفات .env).
3. الترحيل من جهازك (مرة واحدة، يحتاج Python 3.12): `pip install -r apps/api/requirements.txt` ثم في الطرفية: `MOALEMY_ENV=dev DB_SCHEMA=moalemy DB_HOST=<pooler host> DB_PORT=5432 DB_NAME=postgres DB_USER=postgres.<project-ref> DB_PASSWORD=<من مدير الأسرار> DB_SSLMODE=require python apps/api/manage.py migrate` (تحذير: dev هنا فقط لتجاوز حراسة prod على جهازك؛ لا تستخدمه على الخادم). دور المالك (postgres) لا يوضع على Render أبدًا.
4. أول سوبر أدمن من جهازك بنفس المتغيرات: `python apps/api/manage.py create_super_admin --phone 01XXXXXXXXX --name "اسمك"` (كلمة المرور تُكتب في سؤال الطرفية أو في MOALEMY_SA_PASSWORD). **مهم:** يجب أن تكون قيمة FIELD_ENCRYPTION_KEY على جهازك هي نفسها التي ستضعها في Render، وإلا لن يعمل التحقق بالتطبيق. سيظهر لك رابط otpauth مرة واحدة: أضفه في تطبيق المصادقة.
5. Render: New > Blueprint > اختر `render.free.yaml`. املأ الأسرار: SECRET_KEY, FIELD_ENCRYPTION_KEY (طريقة توليدهم في `apps/api/.env.example`), DB_HOST/DB_USER=`moalemy_login.<project-ref>`/DB_PASSWORD, ALLOWED_HOSTS=اسم خدمة الـ API على onrender.com, PUBLIC_WEB_URL=رابط الموقع https, API_ORIGIN للموقع=رابط الـ API, WHATSAPP_SENDER. (التسمية الدقيقة لمستخدم الـ pooler في Supabase: `<role>.<project-ref>`، تأكد منها في صفحة Connect.)
6. افتح `<رابط API>/api/v1/public/settings` ثم الموقع، وجرّب الدخول بحساب السوبر أدمن.

**متى لا يصلح:** عند أي بيانات طلاب حقيقية. المجاني بدون نسخ احتياطي يومي، قاعدة تتوقف بعد 7 أيام، خدمات تنام، لا SLA، ومنطقة Frankfurt تعني نقل بيانات خارج مصر (يحتاج ترخيص PDPL، راجع HOSTING.md). وقتها: Supabase Pro + Render Starter (القسم 1 وما بعده).

---
## 0) الخلاصة
- **قاعدة البيانات:** Supabase Postgres (قاعدة بيانات فقط، بدون Supabase Auth ولا Data API).
- **الباك إند (Django):** Render Web Service (Docker) خطة Starter (~7$/شهر) + Redis (Key Value) لحدود المحاولات.
- **الفرونت إند (Next.js):** Render Web Service ثاني (Docker) أو Vercel. الأبسط: Render لنفس المنطقة.
- **الدومين:** يفضّل دومين واحد للتطبيق (app.example.com) والـ API على دومين فرعي (api.example.com)؛ المتصفح يكلّم الفرونت فقط والفرونت يحوّل `/api` للباك إند، فالكوكيز تبقى same-site.

## 1) تجهيز Supabase (مرة واحدة)
1. اختر المنطقة الأقرب لك: Frankfurt أو Paris أو London (لا توجد منطقة في مصر/الشرق الأوسط). *(قانون حماية البيانات الشخصية 151/2020: نقل البيانات خارج مصر يحتاج ترخيصًا من مركز حماية البيانات، راجع HOSTING.md.)*
2. افتح SQL Editor ونفّذ `ops/supabase_setup.sql` (ينشئ schema خاص `moalemy` ودورًا للتشغيل `moalemy_login` بدون BYPASSRLS). غيّر كلمة المرور من لوحة التحكم، لا تكتبها في ملف.
3. Settings > API: أوقف الـ Data API أو تأكد أن `moalemy` ليس ضمن Exposed schemas. (المفتاح العام publishable الذي أرسلته **غير مستخدم** في الكود.)
4. استخدم **Session pooler** (المنفذ 5432، يعمل على IPv4) كـ `DB_HOST`/`DB_PORT`. لا تستخدم الاتصال المباشر (IPv6 فقط) ما لم تشترِ IPv4 add-on.
5. الخطة المجانية تتوقف تلقائيًا بعد 7 أيام خمول وسعتها 500MB وبدون نسخ احتياطي يومي: لأي استخدام حقيقي استخدم Pro (25$/شهر).

## 2) الترحيل (Migration) — يتم بدور المالك فقط
```
export MOALEMY_ENV=prod DB_SCHEMA=moalemy DB_USER=postgres DB_PASSWORD=...   # من مدير الأسرار، لا من الشات
python manage.py migrate
```
ثم نفّذ GRANT للدور `moalemy_login` عبر الدور `moalemy_app` (يفعلها الـ migration تلقائيًا). بعد ذلك يعمل التطبيق بـ `DB_USER=moalemy_login` فقط. دور المالك لا يوضع على خادم التطبيق.

## 3) المتغيرات (الأسماء فقط)
انظر `apps/api/.env.example` و `apps/web/.env.example`. التطبيق **يرفض الإقلاع** في prod إذا: ALLOWED_HOSTS غير محدد، SECRET_KEY أقل من 50 حرفًا، FIELD_ENCRYPTION_KEY مفقود، RLS_APP_ROLE فارغ، PUBLIC_WEB_URL ليس https، أو REDIS_URL مفقود.
- رقم واتساب الأعمال 01042084874 يوضع في `WHATSAPP_SENDER` فقط (إعداد، ليس في الكود). للإرسال التلقائي من الرقم اتبع `docs/WHATSAPP_SETUP.md` (قالب الكود Authentication). إلى أن تربط Cloud API تبقى الدعوات روابط wa.me يضغط عليها شخص (لا يُدّعى الإرسال التلقائي).
- `API_ORIGIN` للفرونت يُمرَّر وقت البناء (build arg) لأن Next يقرأه في `rewrites`.

## 4) النشر على Render
1. ارفع المشروع على GitHub (خاص).
2. Render > New > Blueprint > اختر `render.yaml`. اكتب الأسرار في اللوحة (لن تُحفظ في الملف).
3. بعد أول نشر: افتح `https://api.../api/v1/public/settings` (يجب أن يرجع JSON).
4. أنشئ أول سوبر أدمن بسكربت واحد من Shell الخدمة (لا توجد صفحة تسجيل للأدمن عن قصد). التفاصيل: `python manage.py shell` ثم `services.create_super_admin` (ملاحظة: يلزم تفعيل TOTP عند أول دخول).

## 5) النسخ الاحتياطي والاستعادة
- Supabase Pro: نسخ يومي تلقائي لمدة 7 أيام. بالإضافة: `ops/backup.sh` (نسخة منطقية، تشفير GPG اختياري، تحتفظ بآخر 14).
- الاستعادة دائمًا إلى قاعدة **فارغة**: `ops/restore.sh ملف.dump` ثم `ops/verify_restore.sql`.
- جُرّبت دورة (نشر في schema خاص ← نسخ ← استعادة ← مقارنة) محليًا: `ops/rehearsal.sh`. **اعمل تجربة استعادة على مشروعك كل 3 شهور.**
- لأن pg_dump يجب أن يكون إصداره ≥ إصدار الخادم، شغّله من Docker `postgres:17` أو من جهازك بنفس الإصدار.

## 6) المراقبة والتشغيل اليومي
- سجل التدقيق (audit_logs) لا يُحذف ولا يُعدّل (الدور التشغيلي بدون UPDATE/DELETE).
- أوقف مستخدمًا: لوحة الأدمن ← المستخدمون ← إيقاف (يلغي جلساته فورًا).
- تدوير الأسرار: غيّر SECRET_KEY ⇒ تنتهي كل الجلسات. غيّر FIELD_ENCRYPTION_KEY ⇒ يلزم إعادة تفعيل TOTP للأدمن (المفتاح القديم مطلوب لفك التشفير قبل التغيير).
- الاستجابة لحادث: (1) أوقف الخدمة، (2) خذ نسخة، (3) راجع audit_logs، (4) دوّر الأسرار، (5) أبلغ المعلمين المتأثرين.

## 7) ما لا يغطيه هذا الدليل بعد
اشتراكات/خطط مدفوعة/تجربة مجانية خارج النسخة الأولى. اختبار على أجهزة موبايل حقيقية لم يتم.
