from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import text

from .access import scope

START = datetime(2018, 6, 1)
LAST_PURCHASE = datetime(2018, 8, 27)
END = datetime(2018, 10, 30)


def check_snapshot(conn, model):
    conn.execute(text("SELECT pg_advisory_xact_lock_shared(hashtextextended('olist_sql_loader', 0))"))
    snapshot = conn.scalar(text("SELECT snapshot_id FROM olist_meta.current_snapshot"))
    if snapshot != model["snapshot"]:
        raise HTTPException(409, "Restore the dataset snapshot used to train this model.")


def get_run(conn, run_id, lock=False):
    access = scope.get()
    query = """SELECT clock, model, seller_id, planning_model, cx_version, department, shared
               FROM replay.runs WHERE run_id=:id AND workspace_id=:ws
               AND (CAST(:dept AS text) IS NULL OR department=:dept)"""
    row = conn.execute(text(query + (" FOR UPDATE" if lock else "")), {"id":run_id,"ws":access.workspace_id,"dept":access.department}).mappings().first()
    if row is None:
        raise HTTPException(404, "Run not found.")
    check_snapshot(conn, row["model"])
    return row
