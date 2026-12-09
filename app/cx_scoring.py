"""Pin the CX release on first use and record one delivery-time score per order."""
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import text

from .model_client import cx_release_info, cx_risk
from .state import LAST_PURCHASE, START


def score_deliveries(conn, run_id, company, version, since, until):
    # A first visit reconstructs the history and outstanding pre-launch backlog.
    window = "" if since is None else "AND delivered_at >= :since"
    rows = pd.read_sql_query(text(f"""
        SELECT order_id, delivered_at, delay_days, delivery_days, item_count, seller_count,
               item_value, freight, handoff_days, product_count
        FROM m2.deliveries
        WHERE purchased_at < :stop AND delivered_at < :until {window}
          AND (delivered_at >= :launch OR answered_at IS NULL OR answered_at > :launch)
          AND replay.in_company(order_id,:company)
        ORDER BY delivered_at, order_id
    """), conn, params={"since": since, "until": until, "launch": START, "stop": LAST_PURCHASE, "company": company})
    if rows.empty:
        return
    probabilities = cx_risk(rows.drop(columns="delivered_at"), version)
    records = rows[["order_id"]].assign(run=run_id, scored_at=rows.delivered_at.clip(lower=START),
                                        probability=probabilities)
    conn.execute(text("""
        INSERT INTO replay.cx_predictions (run_id,order_id,scored_at,probability)
        VALUES (:run,:order_id,:scored_at,:probability)
        ON CONFLICT (run_id,order_id) DO NOTHING
    """), records.to_dict("records"))


def enable_cx(conn, run_id, run):
    if run["cx_version"]:
        return run["cx_version"]
    release = cx_release_info()
    required = {"olist_orders_dataset.csv", "olist_order_items_dataset.csv", "olist_order_reviews_dataset.csv"}
    hashes = dict(conn.execute(text("""
        SELECT filename, sha256 FROM olist_meta.sources JOIN olist_meta.current_snapshot USING(snapshot_id)
        WHERE filename = ANY(:files)
    """), {"files": sorted(required)}).all())
    if not isinstance(release, dict) or not isinstance(release.get("model_version"), str):
        raise HTTPException(502, "Invalid CX release metadata.")
    if set(hashes) != required or release.get("source_sha256") != hashes:
        raise HTTPException(409, "CX model and replay use different source files.")
    version = release["model_version"]
    score_deliveries(conn, run_id, run["seller_id"], version, None, run["clock"])
    conn.execute(text("UPDATE replay.runs SET cx_version=:version WHERE run_id=:id"), {"version": version, "id": run_id})
    return version
