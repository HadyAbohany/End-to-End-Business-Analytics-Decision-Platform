# Olist decision platform

A local FastAPI backend for shipping, customer service, weekly planning and operational reporting. The training notebook fits the first model for delivery delays and freezes it for historical replay.

## Run locally

Use Python 3.11+ and PostgreSQL 17 on macOS or Linux. Put the nine Olist CSV files in `data/raw/` or pass their directory to the loader.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
sh db.sh start
python sql/prepare.py --data-dir data/raw
jupyter lab notebooks/02_train_delay.ipynb
```

Run the notebook from top to bottom. It creates the validation and test CSVs next to the training CSV and writes the frozen model to `models/delay_v1.json`. Use a second terminal in the project to start the API.

```sh
source .venv/bin/activate
python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

Open [the local API](http://127.0.0.1:8000/docs), create a run with `POST /runs`, then call `POST /runs/{run_id}/advance` with `{"until":"2018-06-04T12:00:00"}`. Use the same run ID for queues, forecasts and KPIs. Run `python scripts/check_replay.py` to verify a complete replay against the source database.

## Chronological splits

| Split | Purchase window | Delivery observed before |
|---|---|---|
| Development train | 2017 | January 1, 2018 |
| Validation | January–March 2018 | June 1, 2018 |
| Final test | June 1–August 26, 2018 | October 30, 2018 |

The [feature notebook](notebooks/01_delivery_delay.ipynb) reviews all nine source tables. The [training notebook](notebooks/02_train_delay.ipynb) evaluates the candidate on validation, refits on eligible pre-June history, freezes the model, and evaluates the held-out period. The API scores all replay arrivals and reveals outcomes as the clock advances.

## تصميم الباك إند للمشروع كله

اخترنا **Modular Monolith**. FastAPI بيشغّل وحدات المشروع في تطبيق واحد، وPostgreSQL بيحفظ الطلبات والساعة والتوقعات وإجراءات الفريق. الوحدات محتاجة تتفق على نفس الطلب ونفس اللحظة. قاعدة واحدة بتخلّي تسجيل دفعة توقعات وتحريك الساعة يحصلوا في معاملة واحدة. تدريب النماذج بيشتغل بشكل مستقل عن خدمة الويب.

```mermaid
flowchart LR
    CSV[Olist CSVs] --> DB[(PostgreSQL)]
    DB --> NB[Training notebook]
    NB --> Model[Frozen model JSON]
    Model --> Replay
    Client[Local API client] --> API[FastAPI]
    API --> Replay[Replay and scoring]
    API --> Teams[Shipping, customer service and cases]
    API --> Insights[Weekly planning and operations]
    Replay --> DB
    Teams --> DB
    Insights --> DB
```

| الوحدة | مسؤوليتها في النسخة الحالية |
|---|---|
| [المحاكاة](app/replay.py) | إنشاء تشغيل مستقل، حفظ نسخة الموديل، تقديم الساعة وتسجيل توقع واحد لكل طلب. إعادة نفس الخطوة لا تكرر التوقع. |
| [الشحن](app/shipping.py) | طلبات الشراء وترتيب الطلبات المفتوحة حسب مخاطر التأخير من الموديل الأول. |
| [خدمة العملاء](app/customer_service.py) | عرض الطلبات المسلّمة اللي لسه مظهرلهاش تقييم لحد ساعة التشغيل. |
| [الحالات](app/cases.py) | تسجيل متابعة أو إغلاق حالة للشحن أو خدمة العملاء وحفظ الملاحظة داخل التشغيل. |
| [التخطيط](app/planning.py) | توقع عدد الطلبات للأسبوع من عددها في الأسبوع السابق المكتمل. يظهر الفعلي بعد إغلاق الأسبوع. |
| [التشغيل](app/analytics.py) | مؤشرات الطلبات وقيمة السلع وتغطية التسليم، تاريخ الطلب، وجودة الموديل على النتائج اللي ظهرت. |

الساعة بتستخدم توقيت المصدر. وقت النهاية لكل خطوة مستبعد، فالحدث اللي وقته يساوي الساعة هيظهر في الخطوة التالية. الشحن بيسجّل توقعات للمشتريات من 1 يونيو إلى 26 أغسطس 2018 شاملًا. بعدها بتقدر تقدم الساعة لمتابعة التسليم والتقييم حتى بداية 30 أكتوبر. مؤشرات الإدارة وخدمة العملاء بتشمل التاريخ السابق اللي كان معروف وقت بداية التجربة. النسخة دي محلية لمستخدم واحد.
