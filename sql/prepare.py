"""Load Olist CSV snapshots into PostgreSQL 17 and export an order-grain M1 dataset."""
import argparse
import csv
import hashlib
import io
import json
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

import psycopg2
from psycopg2 import sql

HERE = Path(__file__).resolve().parent
TABLES = (
    "customers", "products", "sellers", "category_translation", "geolocation",
    "orders", "order_items", "order_payments", "order_reviews",
)
AUDITED_ID = "b348465849e0a8fd2d9e32dd5755a6465642e8cf9da1c21db6873bd07d3b6f75"
AUDITED_TOTALS = {
    "orders": 99441, "unique_orders": 99441, "without_items": 775,
    "item_value": Decimal("13591643.70"), "freight_value": Decimal("2251909.54"),
    "payment_value": Decimal("16008872.12"), "matched_orders": 98665, "mismatches": 303,
    "known_deliveries": 96476, "late_deliveries": 6535, "cx_labeled": 91064, "cx_negative": 8613,
}


def source_file(table):
    if table == "category_translation":
        return "product_category_name_translation.csv"
    return f"olist_{table}_dataset.csv"


def load(cur, source):
    files = {table: source / source_file(table) for table in TABLES}
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files.values()}
    inventory = "".join(f"{name} {digest}\n" for name, digest in sorted(hashes.items()))
    snapshot = hashlib.sha256(inventory.encode()).hexdigest()
    schema = sql.Identifier("olist_src_" + snapshot[:48])
    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended('olist_sql_loader', 0))")
    cur.execute("""
        CREATE SCHEMA IF NOT EXISTS olist_meta;
        CREATE SCHEMA IF NOT EXISTS raw;
        CREATE TABLE IF NOT EXISTS olist_meta.sources (
            snapshot_id text, filename text, sha256 text NOT NULL, rows bigint NOT NULL,
            PRIMARY KEY (snapshot_id, filename)
        );
        CREATE TABLE IF NOT EXISTS olist_meta.current_snapshot (
            singleton boolean PRIMARY KEY CHECK (singleton), snapshot_id text NOT NULL
        );
    """)
    cur.execute("SELECT filename, rows FROM olist_meta.sources WHERE snapshot_id = %s", (snapshot,))
    counts = dict(cur.fetchall())
    reused = bool(counts)
    if not reused:
        cur.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        cur.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(schema))
        cur.execute((HERE / "001_raw_orders_items.sql").read_text())
        for table, path in files.items():
            payload = path.read_bytes()
            if hashlib.sha256(payload).hexdigest() != hashes[path.name]:
                raise ValueError(f"File changed during import: {path.name}")
            data = io.BytesIO(payload.removeprefix(b"\xef\xbb\xbf"))
            # Count CSV records independently; review text can span multiple lines.
            reader = io.TextIOWrapper(data, encoding="utf-8", newline="")
            records = csv.reader(reader, strict=True)
            next(records)
            expected = sum(1 for _ in records)
            reader.detach()
            data.seek(0)
            ident = sql.Identifier(table)
            copy = sql.SQL("COPY {} FROM STDIN WITH (FORMAT csv, HEADER MATCH, ENCODING 'UTF8')").format(ident)
            cur.copy_expert(copy.as_string(cur), data)
            cur.execute(sql.SQL("SELECT count(*) FROM {}").format(ident))
            actual = cur.fetchone()[0]
            if actual != expected:
                raise ValueError(f"{path.name}: CSV {expected}, PostgreSQL {actual}")
            counts[path.name] = actual
            cur.execute("INSERT INTO olist_meta.sources VALUES (%s, %s, %s, %s)",
                        (snapshot, path.name, hashes[path.name], actual))
        cur.execute("SET LOCAL search_path TO pg_catalog, public")
    elif set(counts) != set(hashes):
        raise ValueError("Stored snapshot manifest is incomplete")

    for table in TABLES:
        ident = sql.Identifier(table)
        cur.execute(sql.SQL("CREATE OR REPLACE VIEW raw.{} AS SELECT * FROM {}.{}").format(ident, schema, ident))
    cur.execute((HERE / "002_order_summary.sql").read_text())
    cur.execute("""
        INSERT INTO olist_meta.current_snapshot VALUES (true, %s)
        ON CONFLICT (singleton) DO UPDATE SET snapshot_id = excluded.snapshot_id
    """, (snapshot,))
    cur.execute((HERE / "003_reconciliation.sql").read_text())
    totals = dict(zip([c.name for c in cur.description], cur.fetchone()))
    if totals["orders"] != counts[source_file("orders")] or totals["unique_orders"] != totals["orders"]:
        raise ValueError("Order grain did not reconcile")
    cur.execute("""SELECT (SELECT sum(price) FROM raw.order_items),
                          (SELECT sum(freight_value) FROM raw.order_items),
                          (SELECT sum(payment_value) FROM raw.order_payments)""")
    if cur.fetchone() != (totals["item_value"], totals["freight_value"], totals["payment_value"]):
        raise ValueError("Monetary totals did not reconcile")
    if snapshot == AUDITED_ID and totals != AUDITED_TOTALS:
        raise ValueError(f"Snapshot differs from audited totals: {totals}")
    cur.execute("SELECT issue, count(*) FROM analytics.event_quarantine GROUP BY issue ORDER BY issue")
    return dict(snapshot_id=snapshot, reused=reused, sources=counts,
                reconciliation=totals, quarantined=dict(cur.fetchall()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    local_data = HERE.parent / "data" / "raw"
    default_data = local_data if local_data.is_dir() else Path.home() / "Downloads/archive-3"
    parser.add_argument("--data-dir", type=Path, default=default_data,
                        help="Olist CSV directory (defaults to data/raw when available)")
    args = parser.parse_args()
    root = HERE.parent
    export = root / "data" / "delay_training.csv"
    export.parent.mkdir(exist_ok=True)

    with closing(psycopg2.connect(host=str(root / ".postgres"), dbname="olist_delay")) as conn:
        with conn, conn.cursor() as cur:
            report = load(cur, args.data_dir.expanduser())
            cur.execute((HERE / "004_delay.sql").read_text())
            cur.execute((HERE / "005_simulation.sql").read_text())
            cur.execute((HERE / "006_shipping_features.sql").read_text())
            cur.execute((HERE / "007_weekly_planning.sql").read_text())
            cur.execute((HERE / "008_planning_replay.sql").read_text())
            cur.execute((HERE / "009_customer_service.sql").read_text())
            cur.execute((HERE / "010_planning_board.sql").read_text())
            cur.execute((HERE / "011_workspace_access.sql").read_text())
            cur.execute((HERE / "012_case_activity.sql").read_text())
            cur.execute("SELECT count(*), sum(is_late) FROM m1.delay_training")
            report["training_rows"], report["training_late"] = cur.fetchone()
            # Publish a complete CSV, even if another process is reading the previous export.
            with NamedTemporaryFile(dir=export.parent, delete=False) as tmp:
                pending = Path(tmp.name)
                try:
                    cur.copy_expert("COPY (SELECT * FROM m1.delay_training ORDER BY purchased_at, order_id) "
                                    "TO STDOUT WITH CSV HEADER", tmp)
                except BaseException:
                    pending.unlink(missing_ok=True)
                    raise
        pending.replace(export)
    print(json.dumps(report, indent=2, default=str))
    print(f"Training CSV: {export}")


if __name__ == "__main__":
    main()
