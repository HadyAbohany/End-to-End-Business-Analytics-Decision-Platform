"""Exercise the normal CSV loader with synthetic orders, then roll back the test transaction."""
import csv
import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg2

from load_olist import HERE, TABLES, load, source_file

# Two item rows and two payments on A, a pending order B, and a review before delivery.
ROWS = {
    "customers": [["c1", "u1", "01234", "city", "SP"], ["c2", "u2", "01234", "city", "SP"]],
    "sellers": [["s", "01234", "city", "SP"]],
    "products": [["p", "cat", 1, 1, 1, 1, 1, 1, 1]],
    "orders": [
        ["A", "c1", "delivered", "2018-01-01", None, None, "2018-01-05 22:00", "2018-01-05"],
        ["B", "c2", "processing", "2018-01-02", None, None, None, "2018-01-06"],
    ],
    "order_items": [["A", 1, "p", "s", None, 10, 2], ["A", 2, "p", "s", None, 20, 3]],
    "order_payments": [["A", 1, "voucher", 1, 5], ["A", 2, "credit_card", 1, 30]],
    "order_reviews": [
        ["r1", "A", 2, None, "two\nlines", "2018-01-03", "2018-01-04"],
        ["r2", "A", 1, None, None, "2018-01-05", "2018-01-06"],
        ["r3", "B", 1, None, None, "2017-12-01", "2017-12-02"],
    ],
}


def main():
    dsn = os.environ.get("DATABASE_URL")
    conn = psycopg2.connect(dsn) if dsn else psycopg2.connect(
        host=str(HERE.parent / ".olist-socket"), dbname="olist_depi_dev")
    with closing(conn), conn.cursor() as cur, TemporaryDirectory() as tmp:
        folder = Path(tmp)
        cur.execute("SELECT snapshot_id FROM olist_meta.current_snapshot")
        original = cur.fetchone()
        for table in TABLES:
            cur.execute(f"SELECT * FROM raw.{table} LIMIT 0")
            with (folder / source_file(table)).open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([c.name for c in cur.description])
                writer.writerows(ROWS.get(table, []))
        report = load(cur, folder)
        totals = report["reconciliation"]
        assert (totals["orders"], totals["without_items"], totals["item_value"]) == (2, 1, 30)
        assert (totals["payment_value"], totals["mismatches"]) == (35, 0)
        assert (totals["known_deliveries"], totals["late_deliveries"], totals["cx_labeled"]) == (1, 0, 0)
        assert report["quarantined"] == {"review_before_purchase": 1}
        cur.execute("SELECT item_value IS NULL FROM analytics.order_summary WHERE order_id='B'")
        assert cur.fetchone() == (True,)
        cur.execute("SELECT count(*) FROM analytics.delivery_features")
        assert cur.fetchone() == (0,)
        assert load(cur, folder)["reused"]
        conn.rollback()
        cur.execute("SELECT snapshot_id FROM olist_meta.current_snapshot")
        assert cur.fetchone() == original
        print("Synthetic checks passed. Original snapshot confirmed after rollback.")


if __name__ == "__main__":
    main()
