# سه تمرین Durable Execution با DBOS و SQLite

سه فایل Python در پوشه‌ی `flows` قرار دارند. هر سه از DBOS واقعی استفاده می‌کنند. در حالت پیش‌فرض، پاسخ‌های مدل برای ورودی‌های نمونه آماده شده‌اند تا بتوانی بازیابی و اجرای مجدد را بدون API key آزمایش کنی. در حالت Live درخواست‌ها به یک مدل سازگار با OpenAI Chat Completions ارسال می‌شوند. فروشگاه، برگشت پول و ارسال ایمیل در هر دو حالت شبیه‌سازی‌شده‌اند.

## شروع با Docker Desktop در ویندوز

Docker Desktop را با Linux containers اجرا کن. ZIP را استخراج کن و در PowerShell داخل پوشه‌ای برو که `compose.yaml` در آن است. بار اول برای دریافت image و وابستگی‌ها اینترنت لازم است.

```powershell
docker compose up -d --build
docker compose logs app
```

سرویس `app` سه مثال را اجرا می‌کند و با کد صفر خارج می‌شود. بعد سرویس `viewer` بالا می‌آید. پایان طبیعی `app` یعنی دمو تمام شده. خروجی پیش‌فرض شامل پاسخ فارسی به تیکت، تأیید refund شبیه‌سازی‌شده و گزارش سه investigator است.

**مشاهده‌ی دیتابیس در مرورگر**

| آدرس محلی | چه چیزی می‌بینی؟ |
|---|---|
| [فهرست دیتابیس‌ها](http://localhost:8001) | دو فایل SQLite پروژه |
| [workflow_status](http://localhost:8001/dbos/workflow_status) | شناسه، وضعیت اجرا و رابطه‌ی parent/child |
| [operation_outputs](http://localhost:8001/dbos/operation_outputs) | اسم step، ترتیب اجرا، زمان ثبت و نتیجه؛ بر اساس `workflow_uuid` فیلتر کن |
| [effects](http://localhost:8001/desk/effects) | refund، پیش‌نویس و ایمیل شبیه‌سازی‌شده |

فایل‌های واقعی در `data/dbos.sqlite` و `data/desk.sqlite` کنار کد ساخته می‌شوند. DBOS خودش جدول‌های دیتابیس اول را ایجاد می‌کند. دیتابیس دوم نقش فروشگاه را دارد و کمک می‌کند اثر تجاری را جدا از checkpoint بررسی کنی. با `docker compose down` سرویس‌ها متوقف می‌شوند و فایل‌های پوشه‌ی `data` برای دفعه‌ی بعد می‌مانند.

## از کدام فایل شروع کنم؟

| سناریو | فایل | مسیر اجرا |
|---|---|---|
| Prompt Chaining | `flows/prompt_chaining.py` | خروجی `summarize_ticket` مستقیماً ورودی `draft_reply` می‌شود. هر دو step هستند. |
| Handoff | `flows/handoff.py` | triage دسته‌بندی می‌کند و با step به billing واگذار می‌کند. پیام‌ها طی replay بازسازی می‌شوند. فقط billing ابزار refund دارد. |
| Supervisor | `flows/supervisor.py` | supervisor پلن می‌سازد و برای هر investigator با `DBOS.start_workflow` یک child workflow شروع می‌کند. همه‌ی childها قبل از جمع‌آوری نتایج شروع می‌شوند. supervisor سپس یافته‌ها و شکست‌ها را به مرحله‌ی نوشتن پاسخ می‌دهد. |

در مثال Handoff، مدل در هر نوبت یک درخواست JSON شامل action و args می‌سازد. کد قبل از اجرای action دسترسی agent را چک می‌کند. ابزار `lookup` در این تمرین همان نقش بررسی پرداخت‌های مشتری را دارد. کلاینت مدل در `model.py` و ابزارهای فروشگاه در `desk.py` هستند.

## هر workflow را جدا اجرا کن

```powershell
docker compose run --rm app chain --id ticket-101
docker compose run --rm app handoff --id ticket-102
docker compose run --rm app supervisor --id ticket-103
docker compose run --rm app supervisor --id ticket-104 --fail-technical
```

در مثال آخر، شاخه‌ی technical شکست می‌خورد. انتظار می‌رود parent موفق شود، مقدار `reported` برابر ۲ باشد و `failed` شامل `technical` باشد. برای اجرای هر سه مثال با هم از `demo` استفاده کن. شناسه‌ی کامل از نام سناریو، حالت مدل و شناسه‌ی پرونده ساخته می‌شود؛ مثلاً `handoff-offline-ticket-102`. برای ادامه، همان ورودی و همان شناسه را بده. برای یک درخواست یا آزمایش جدید، شناسه‌ی تازه انتخاب کن؛ استفاده‌ی دوباره از شناسه‌ی تکمیل‌شده، نتیجه‌ی ثبت‌شده را برمی‌گرداند.

## آزمایش قطع و بازیابی

دستور اول هر جفت، عمداً فرایند Python را با exit code 86 متوقف می‌کند. در اجرای دوم پرچم قطع را حذف کن. هر جفت را با یک شناسه‌ی تازه امتحان کن. یک فرایند اجرایی در هر نوبت کافی است؛ viewer می‌تواند باز بماند.

**۱. قطع بین دو پرامپت**

```powershell
docker compose run --rm app chain --id crash-c1 --crash-at after-summary
docker compose run --rm app chain --id crash-c1
```

بعد از دستور اول، صفحه‌ی `operation_outputs` را باز کن و روی `workflow_uuid = chain-offline-crash-c1` فیلتر بگذار. خلاصه ثبت شده است. بعد از دستور دوم صفحه را تازه کن. حالا `draft_reply` هم ثبت شده و زمان ثبت خلاصه همان قبلی است. در لاگ اجرای دوم فقط `MODEL draft_reply` دیده می‌شود.

**۲. قطع بعد از Handoff و قطع پس از ثبت refund**

```powershell
docker compose run --rm app handoff --id crash-h1 --crash-at after-handoff
docker compose run --rm app handoff --id crash-h1

docker compose run --rm app handoff --id crash-h2 --crash-at after-refund
docker compose run --rm app handoff --id crash-h2
```

در آزمایش دوم، فرایند درست بعد از commit در دیتابیس فروشگاه و قبل از ثبت نتیجه‌ی step در DBOS می‌میرد. DBOS می‌تواند آن step را دوباره اجرا کند. فروشگاه آزمایشی با کلید یکتای `(workflow_id, action_key)` و یک تراکنش SQLite رسید قبلی را برمی‌گرداند. در جدول `effects` برای این پرونده باید دقیقاً یک `refund`، یک `draft` و یک `send` ببینی. در یک فروشگاه واقعی، شناسه‌ی عملیات مالی باید در سرویس پرداخت هم معنای پایدار داشته باشد؛ اینجا دامنه‌ی شبیه‌سازی یک پرونده است.

**۳. قطع بعد از جمع‌آوری گزارش‌ها**

```powershell
docker compose run --rm app supervisor --id crash-s1 --crash-at before-synthesis
docker compose run --rm app supervisor --id crash-s1
```

قبل از اجرای دوم، سه child تکمیل‌شده را با `parent_workflow_id = supervisor-offline-crash-s1` پیدا کن. اجرای دوم یافته‌های ثبت‌شده را بازیابی می‌کند و پاسخ نهایی را می‌سازد.

## تست یک‌دستوری

```powershell
docker compose run --rm --entrypoint python app verify.py
```

تست در یک پوشه‌ی موقتی، فرایندها را واقعاً قطع و دوباره اجرا می‌کند. پنج بررسی شامل چهار محل قطع، ثابت ماندن رکوردهای قبلی، تعداد اثرهای ثبت‌شده و پاسخ جزئی supervisor است. داده‌های دموی خودت دست‌نخورده می‌مانند.

## مدل واقعی (اختیاری)

`.env.example` را به `.env` کپی کن. `OPENAI_API_KEY`، `MODEL` و در صورت نیاز `OPENAI_BASE_URL` را تنظیم کن. ارائه‌دهنده باید Chat Completions و خروجی JSON object را پشتیبانی کند.

```powershell
docker compose run --rm app chain --mode live --id live-01 --ticket "برای یک سفارش دو بار از حسابم کم شده."
docker compose run --rm app handoff --mode live --id live-02
docker compose run --rm app supervisor --mode live --id live-03
```

حالت آفلاین برای سه ورودی نمونه‌ی درس طراحی شده است. در Live می‌توانی متن دلخواه را به chain و supervisor بدهی. Handoff در هر دو حالت از پرونده‌ی مشتری نمونه و داده‌های مالی شبیه‌سازی‌شده استفاده می‌کند.

## اجرای مستقیم با Python

برای اجرای مستقیم به Python 3.12 نیاز داری. از ریشه‌ی همین پروژه در PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py demo
.\.venv\Scripts\python.exe verify.py
.\.venv\Scripts\datasette.exe serve data/dbos.sqlite data/desk.sqlite --host 127.0.0.1 --port 8001
```

Docker Compose تنظیمات Live را از فایل `.env` می‌خواند. در اجرای مستقیم، همان مقادیر را به‌صورت متغیر محیطی در PowerShell تنظیم کن.

[مستندات workflow و step در DBOS](https://docs.dbos.dev/python/tutorials/workflow-tutorial) · [تنظیم دیتابیس SQLite](https://docs.dbos.dev/python/tutorials/database-connection/) · [Datasette](https://docs.datasette.io/)
