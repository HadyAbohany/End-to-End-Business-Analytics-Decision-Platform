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
        market = new(None)
        board = market + "/planning/sellers"
        assert api(board)["available_weeks"] == []
        api(run + "/planning/sellers", expected=422)
        step(market, "2018-06-04")
        with ThreadPoolExecutor(max_workers=2) as pool:
            first_page, retry = pool.map(lambda _: api(board), range(2))
        assert first_page == retry and first_page["total"] == len(companies)
        assert first_page["week_start"] == "2018-06-04" and not first_page["closed"]
        for order in ["increase", "decrease"]:
            page = api(board + "?sort=" + order)
            following = api(board + "?sort=" + order + "&offset=25")
            rows = page["rows"] + following["rows"]
            changes = [row["expected_change"] for row in rows]
            assert changes == sorted(changes, reverse=order == "increase")
            assert len({row["seller_id"] for row in rows}) == 50
            assert all(row["actual"] is None for row in rows)
            assert changes[0] > 0 if order == "increase" else changes[0] < 0
            leader = rows[0]
            assert api(board + "?seller_id=" + leader["seller_id"])["rows"] == [leader]
        for seller, source, expected in [(regular, raw, first), (other, other_raw, old_week)]:
            filtered = api(board + "?seller_id=" + seller)
            row, = filtered["rows"]
            assert filtered["total"] == 1 and row["method"] == expected["method"]
            assert row["previous_orders"] == source.get(datetime(2018, 5, 28).date(), 0)
            assert row["forecast"] == expected["forecast"]
            assert row["expected_change"] == row["forecast"] - row["previous_orders"]
        history_path = board + "/" + regular + "/history?week_start="
        series = api(history_path + "2018-06-04")
        assert len(series) == 8 and series[-1]["actual"] is None
        assert series[-1]["forecast"] == first["forecast"]
        for point in series[:-1]:
            assert point["forecast"] is None
            assert point["actual"] == raw.get(datetime.fromisoformat(point["monday"]).date(), 0)
        api(history_path + "2018-06-11", expected=422)
        api(board + "?week_start=2018-06-11", expected=422)
        api(board + "?week_start=2018-06-05", expected=422)
        step(market, "2018-06-10")
        assert api(board)["rows"] == first_page["rows"]
        step(market, "2018-06-11")
        assert api(board)["available_weeks"] == ["2018-06-04", "2018-06-11"]
        closed_board = api(board + "?week_start=2018-06-04&seller_id=" + regular)
        row, = closed_board["rows"]
        assert api(history_path + "2018-06-04")[-1]["actual"] == row["actual"]
        assert closed_board["closed"] and row["actual"] == raw.get(datetime(2018, 6, 4).date(), 0)
        assert row["forecast"] == first["forecast"]
        assert api(board + "?seller_id=" + regular)["rows"][0]["previous_orders"] == row["actual"]
        print(f"Verified {len(companies)} sellers, both sort orders, pagination, optional filter and historical forecasts.")
        print("Verified issuance, close-time actuals and signed differences, all 12 forecasts, concurrent retries, company fallback and legacy runs.")
    finally:
        with engine.begin() as conn:
            for run_id in made:
                conn.execute(text("DELETE FROM replay.runs WHERE run_id=:id"), {"id": run_id})


if __name__ == "__main__":
    check()
