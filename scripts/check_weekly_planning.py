"""Check weekly forecasts against PostgreSQL across company and replay-clock boundaries."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
from math import isclose

from sqlalchemy import text
from check_replay import api, engine
from app.planning_model import MODEL_PATH, forecast_orders


def check():
    made = []
    companies = api("/planning/companies")
    regular = next(c["seller_id"] for c in companies if c["regular"])
    other = next(c["seller_id"] for c in companies if not c["regular"])
    model = json.loads(MODEL_PATH.read_text())

    def new(company):
        run = api("/runs", "POST", {"seller_id": company}, expected=201)["run_id"]
        made.append(run)
        return "/runs/" + run

    def step(path, when):
        return api(path + "/advance", "POST", {"until": when})

    def weeks(path):
        return api(path + "/planning/weekly")["weeks"]

    def counts(company):
        with engine.connect() as conn:
            return dict(conn.execute(text("""
                SELECT date_trunc('week',o.order_purchase_timestamp)::date, count(DISTINCT o.order_id)
                FROM raw.orders o JOIN raw.order_items i USING (order_id)
                WHERE i.seller_id=:seller GROUP BY 1
            """), {"seller": company}).all())

    try:
        run = new(regular)
        raw = counts(regular)
        assert not weeks(run)
        step(run, "2018-06-03T23:59:59.999999")
        assert not weeks(run)
        step(run, "2018-06-04")
        first = weeks(run)[0]
        assert first["method"] == "shared_ridge" and first["model_version"] == model["version"]
        assert first["actual"] is None and first["difference"] is None
        step(run, "2018-06-10T23:59:59.999999")
        assert weeks(run) == [first]
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: step(run, "2018-06-11"), range(2)))
        current, closed = weeks(run)
        assert current["actual"] is None and current["difference"] is None
        assert closed["forecast"] == first["forecast"] and closed["actual"] is not None
        step(run, "2018-10-30")
        finished = weeks(run)
        assert len(finished) == 12
        for row in finished:
            monday = datetime.fromisoformat(row["origin"]).date()
            history = [raw.get(monday-timedelta(weeks=n), 0) for n in range(8, 0, -1)]
            assert isclose(row["forecast"], forecast_orders(model, history), abs_tol=1e-10)
            assert row["actual"] == raw.get(monday, 0)
            assert isclose(row["difference"], row["actual"] - row["forecast"], abs_tol=1e-10)
        jump = new(regular)
        step(jump, "2018-08-27")
        assert weeks(jump) == finished

        fallback = new(other)
        step(fallback, "2018-06-11")
        new_week, old_week = weeks(fallback)
        other_raw = counts(other)
        assert old_week["method"] == "previous_complete_week"
        assert old_week["actual"] == other_raw.get(datetime(2018, 6, 4).date(), 0)
        assert new_week["forecast"] == old_week["actual"] and new_week["actual"] is None

        legacy = new(regular)
        with engine.begin() as conn:
            conn.execute(text("UPDATE replay.runs SET planning_model=NULL, clock='2018-06-08' WHERE run_id=:id"),
                         {"id": made[-1]})
        before = weeks(legacy)[0]
        assert before["method"] == "previous_complete_week"
        step(legacy, "2018-06-11")
        following, previous = weeks(legacy)
        assert following["method"] == "shared_ridge" and previous["forecast"] == before["forecast"]
        print("Verified issuance, close-time actuals and signed differences, all 12 forecasts, concurrent retries, company fallback and legacy runs.")
    finally:
        with engine.begin() as conn:
            for run_id in made:
                conn.execute(text("DELETE FROM replay.runs WHERE run_id=:id"), {"id": run_id})


if __name__ == "__main__":
    check()
