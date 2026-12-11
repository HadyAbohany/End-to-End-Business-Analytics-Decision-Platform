# Archived Olist SQL pipeline

This pipeline loaded the nine audited Olist CSV files into PostgreSQL 17 and exported the M1 delivery-delay training data from SQL. Source files, the PostgreSQL data directory and generated CSVs are stored locally. The archived development instance uses a Unix socket under `legacy/`. For the current platform, use the [root setup guide](../../README.md).

## Query the archived database

Run the following commands from `legacy/`. Check whether the archived instance is running. If it is stopped, start it before connecting.

```sh
pg_ctl -D .olist-db status
pg_ctl -D .olist-db -l .olist-db/server.log start
psql -h "$PWD/.olist-socket" -d postgres
```

In `psql`, use `\l` to list databases and `\connect <database_name>` to select the existing archive database. Run `\i sql/003_reconciliation.sql` for the reconciliation report, or inspect the source inventory, orders and quarantined events directly.

```sql
SELECT * FROM olist_meta.sources ORDER BY filename;
SELECT order_id, customer_state, item_count, item_value
FROM analytics.order_summary ORDER BY order_id LIMIT 5;
SELECT issue, count(*) FROM analytics.event_quarantine GROUP BY issue;
```

## Reload the snapshot

The Python scripts use psycopg2 2.9. On a new machine, create a dedicated empty PostgreSQL 17 database and set `DATABASE_URL` to a connection with permission to create schemas in it. On the original installation, the scripts default to the archive’s socket and configured database. From `legacy/`, run the loader and the fixture check.

```sh
python3 sql/load_olist.py --data-dir "$HOME/Downloads/archive-3"
python3 sql/check_fixture.py
```

The local archive listens on its Unix socket. To stop it, run `pg_ctl -D .olist-db stop`.

## Pipeline outputs

- **Source tables.** Orders, customers, products, sellers and category translations use entity keys. Order items use order and item IDs, payments use order ID and payment sequence, and reviews use review and order IDs. Geolocation retains every source observation. ZIP prefixes are text, monetary amounts are numeric, and timestamps preserve source time. [Source schema](001_raw_orders_items.sql)
- **Snapshot loading.** The loader computes each file’s SHA-256 hash and checks headers, keys and CSV row counts, including records with multiline comments. Each snapshot gets its own schema. `olist_meta.sources` records the filenames, hashes and counts. The `raw` and `analytics` schemas expose the new snapshot after loading and reconciliation succeed. Repeated imports reuse the same snapshot, and a transaction lock coordinates concurrent loads. [Loader](load_olist.py)
- **Analytical views.** The views provide one purchase summary per order, item details by state and category, historical payment reconciliation, and separate delivery and review outcomes. `delivery_features` captures information available at delivery for orders still awaiting a valid review. `business_events` records valid events at source time. `event_quarantine` retains the row key, event type and reason for exclusion. These views prepare historical data for replay. [Analytical schema](002_order_summary.sql)
- **M1 export.** The extract writes `sql/exports/m1_orders_<snapshot_id>.csv` with the snapshot ID on each order row. Arrival date and `is_late` are outcomes. Unknown outcomes remain missing. For Colab, upload the CSV and the starter notebook. The notebook also accepts the original orders file. [SQL extract](004_extract_m1.sql) · [M1 notebook](../notebooks/M1_LATE_DELIVERY_STARTER_AR.ipynb)

## Verification against the historical snapshot

The verified snapshot ID was `b348465849e0a8fd2d9e32dd5755a6465642e8cf9da1c21db6873bd07d3b6f75`. A repeat load returned `reused=true` and reproduced the exported CSV hash `a3d784146936a915d3da636fd1966900beedbadb396e92bce6f2e93a54ae89b7`.

| Check | SQL result |
|---|---:|
| Orders / distinct order IDs | 99,441 / 99,441 |
| Orders without items | 775 |
| Item value / freight charges | 13,591,643.70 / 2,251,909.54 |
| Total payments | 16,008,872.12 |
| Orders eligible for reconciliation / differences above 0.01 | 98,665 / 303 |
| Deliveries with known outcomes / late deliveries | 96,476 / 6,535 |
| Valid first reviews after delivery / negative reviews | 91,064 / 8,613 |
| Quarantined events by first recorded reason | 166 shipments before purchase, 1,193 before approval, 23 after delivery, 63 reviews before purchase |

The synthetic fixture covered an order with two items and two payments, an order without items, a missing delivery, an early review and a multiline comment. It rolled back its transaction and confirmed that the original snapshot was intact. Running the M1 notebook locally on the SQL export reproduced 40,930 training rows and 20,616 validation rows, with average precision of 0.141 for the baseline and 0.124 for logistic regression. [Fixture check](check_fixture.py)
