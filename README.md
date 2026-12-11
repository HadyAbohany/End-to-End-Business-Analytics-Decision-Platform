# Olist E-Commerce Decision Platform

Olist combines marketplace analytics with three operational decisions. Shipping teams prioritize open orders by delivery-delay risk. Customer service teams follow up on delivered orders at risk of a low review. Planners compare each seller’s weekly order forecast with actual demand. The platform replays historical Brazilian e-commerce data so teams can evaluate these decisions against known outcomes.

## Run locally

Use Python 3.11 or later and PostgreSQL 17 on macOS or Linux. Place the nine Olist CSV files in `data/raw/` and run the following commands from the repository root. If your files are elsewhere, pass their directory to `sql/prepare.py` with `--data-dir`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
sh db.sh start
python sql/prepare.py
python scripts/serve_models.py
```

Run database preparation on first setup and when the project schema changes. To resume an existing replay, start the database and services from the same checkout. The gateway listens on port 8000. The shipping, customer service and planning inference services listen on ports 8001, 8002 and 8003 respectively. Use `sh db.sh shell` to inspect the database through its local Unix socket and `sh db.sh stop` to stop PostgreSQL. [Service contracts and request examples](docs/model-api.md)

### Sign in and choose a workspace

A workspace administrator shares an invitation link. Open it to set your password, then sign in. Administrators manage invitations and roles under **Members & invitations**. Each workspace keeps a separate replay for each department. [Sign in](http://127.0.0.1:8000/sign-in) · [First administrator, employee accounts and workspace isolation](docs/workspace-access.md)

For a local demo, use `OLIST_LOCAL_DEMO=1 python scripts/serve_models.py` as the final startup command. Once the employee demo workspace is configured, the sign-in form offers nine role-based accounts. Each accepts any nonempty password in local demo mode.

## Explore the platform

The interface is in English and uses a petrol-green and lime theme.

| Workspace | What you can do |
|---|---|
| [Overview](http://127.0.0.1:8000/) | Review the last completed week, check department queues and open the executive dashboard for the same period. |
| [Executive Dashboard](http://127.0.0.1:8000/executive) | Explore orders, item sales and on-time delivery by purchase week and customer state. Open reports on products, retention, payments, sellers, regions and freight. |
| [Shipping](http://127.0.0.1:8000/shipping) | Review the queue across all sellers or filter by seller. **Review capacity** compares risk ranking with reviewing the oldest open orders first at the same daily capacity. **Performance** groups results by delivery date. |
| [Customer Service](http://127.0.0.1:8000/customer-service) | Prioritize follow-ups and inspect case age and observed reviews at the department’s replay time in **Insights**. |
| [Weekly Planning](http://127.0.0.1:8000/planning) | Select a seller to compare forecasts with order history. **Close forecast week** reveals the actual order count for that week. |
| [Model Performance](http://127.0.0.1:8000/models) | Inspect time-based test results for each department’s model. |

The shipping queue starts at the beginning of June 8, 2018, after the first replay week. It includes orders with a recorded seller. **Advance one day** adds purchases and reveals events from the next replay interval. A seller with no open orders has an empty queue. Seller filters preserve the department clock and team actions. Reopening the same workspace resumes its replay. [Shipping model release](models/shipping_v2.json)

## Repository guide

| Location | Contents |
|---|---|
| [app](app/) | The FastAPI gateway, [web interface](app/web/) and [inference services](app/inference/). |
| [sql](sql/) | Olist ingestion, analytical tables and PostgreSQL migrations. |
| [models](models/) and [notebooks](notebooks/README.md) | Model releases, exploratory analysis, training and evaluation. |
| [scripts](scripts/) | Service startup, access administration and integration checks. |
| [docs](docs/) | [Department models](docs/department-models.md), [architecture](docs/planning/06_SYSTEM_ARCHITECTURE.md), [planning documents](docs/planning/) and [design references](docs/design/). |
| [legacy](legacy/) | Archived notebooks, planning records and SQL from the first implementation. |

The design archive contains the [petrol-green and lime mockups](docs/design/petrol-lime/) and the [black and blue alternative](docs/design/black-blue/). The map uses simplified Brazilian state boundaries from [Click That ’Hood](https://github.com/codeforgermany/click_that_hood/blob/main/public/data/brazil-states.geojson).

## Analytics lifecycle

| Stage | Evidence |
|---|---|
| Business understanding | The [project plan](PROJECT_PLAN_AR.md) defines the decisions, users and delivery milestones. |
| Data collection | The [loader](sql/prepare.py) checks row counts and file hashes against the [source audit](docs/planning/01_DATASET_AUDIT.md). |
| Data preparation | The [order summary](sql/002_order_summary.sql) aggregates items and defines delivery and review outcomes. |
| Exploration and visualization | The [EDA notebook](notebooks/OLIST_EDA_VISUALIZATION.ipynb) analyzes all nine source files and generates the charts. |
| Modeling and evaluation | The [shipping lifecycle](notebooks/delivery_delay_lifecycle.ipynb) and [weekly planning notebook](notebooks/weekly_order_planning.ipynb) document training and historical comparisons. The [training audit](docs/model-training-audit-ar.md) summarizes the results. |
| Deployment | The local setup is documented above. The project plan tracks a hosted test from a second device as task 40. |
| Communication | Tasks 41–44 in the project plan cover the report, presentation rehearsal and final handoff. |

GitHub contains the notebook source. Raw CSVs, the replay database and order-level outputs are kept locally.

## Shipping outcome and time splits

The prediction unit is **one order at purchase time**. An order is late when its actual delivery date falls after the promised date. Delivery on the promised date counts as on time. The replay can score an order before its outcome is known. It enters evaluation once a valid outcome becomes available.

| Split | Purchase dates | Delivery outcome known before |
|---|---|---|
| Training | January–December 2017 | January 1, 2018 |
| Validation | January–March 2018 | June 1, 2018 |
| Test | June 1–August 26, 2018, inclusive | October 30, 2018 |

The loader imports all nine tables into PostgreSQL. The shipping feature query creates one row per order in `m1.shipping_checkout`. The `m1.shipping_model_dataset` table carries 13 features, the `is_late` label, the split, the order ID and the purchase timestamp. To inspect order and late-delivery counts, run the following query in the database. [Shipping feature definitions](sql/006_shipping_features.sql)

```sql
SELECT split, count(*) AS orders, sum(is_late) AS late
FROM m1.shipping_model_dataset
GROUP BY split;
```

## Verify a running installation

With the API running, open a second terminal in the repository root. The checks cover workspace isolation, case activity, dashboard totals, model contracts and replay behavior. The planning check also covers forecast issue dates, week closure, seller scope and repeated requests to advance time.

```sh
source .venv/bin/activate
psql -X -v ON_ERROR_STOP=1 -h "$PWD/.postgres" -d olist_delay -f sql/check_delay.sql
python scripts/check_workspace_access.py
python scripts/check_case_activity.py
python scripts/check_dashboard.py
python scripts/check_model_contracts.py
python scripts/check_customer_service.py
python scripts/check_shipping_workspace.py
python scripts/check_weekly_planning.py
python scripts/check_replay.py
```

To inspect a replay through the API, open a run with `POST /runs` and a `seller_id`, then advance it with `POST /runs/{run_id}/advance`. The interval excludes its endpoint. An event exactly at the new clock time appears in the next step. [Interactive API reference](http://127.0.0.1:8000/docs)
