"""Verify CX replay boundaries, model parity, actions, pagination and seller scope over HTTP."""
from datetime import timedelta

from sqlalchemy import text

from check_replay import api, engine
from app.inference.customer_service import release
import pandas as pd


def check():
    made = []
    company = api("/companies")[0]["seller_id"]
    with engine.connect() as conn:
        order = conn.execute(text("""
            SELECT d.* FROM m2.deliveries d WHERE replay.in_company(d.order_id,:company)
              AND delivered_at >= '2018-06-01' AND answered_at > delivered_at
              AND answered_at < '2018-08-27' ORDER BY delivered_at, order_id LIMIT 1
        """), {"company": company}).mappings().one()
        outside = conn.scalar(text("""
            SELECT order_id FROM m2.deliveries WHERE NOT replay.in_company(order_id,:company)
            AND delivered_at < :delivery LIMIT 1
        """), {"company": company, "delivery": order["delivered_at"]})
        # Independently rebuild the basket and timestamps for the scored example.
        raw = conn.execute(text("""
            SELECT o.order_delivered_customer_date::date-o.order_estimated_delivery_date::date AS delay_days,
                   extract(epoch FROM o.order_delivered_customer_date-o.order_purchase_timestamp)/86400 AS delivery_days,
                   CASE WHEN o.order_delivered_carrier_date BETWEEN o.order_purchase_timestamp AND o.order_delivered_customer_date
                        THEN extract(epoch FROM o.order_delivered_carrier_date-o.order_purchase_timestamp)/86400 END AS handoff_days,
                   count(i.order_item_id) AS item_count, count(DISTINCT i.seller_id) AS seller_count,
                   count(DISTINCT i.product_id) AS product_count, sum(i.price) AS item_value, sum(i.freight_value) AS freight
            FROM raw.orders o LEFT JOIN raw.order_items i USING(order_id)
            WHERE o.order_id=:id GROUP BY o.order_delivered_customer_date, o.order_estimated_delivery_date,
                   o.order_purchase_timestamp, o.order_delivered_carrier_date
        """), {"id": order["order_id"]}).mappings().one()
    version, bundle = release()
    frame = pd.DataFrame([dict(raw)]).astype(float)
    frame["overdue_days"] = frame.delay_days.clip(lower=0)
    expected = bundle["model"].predict_proba(frame[bundle["features"]])[0, 1]

    def new():
        run = api("/runs", "POST", {"seller_id": company}, expected=201)["run_id"]
        made.append(run)
        return "/runs/" + run

    def advance(run, clock):
        api(run + "/advance", "POST", {"until": clock.isoformat()})

    def queue(run, tab="new"):
        return api(run + "/customer-service/workspace?limit=500&tab=" + tab)

    def find(result):
        return next((o for o in result["orders"] if o["order_id"] == order["order_id"]), None)

    tick = timedelta(microseconds=1)
    try:
        run = new()
        initial = queue(run)
        assert initial["seller_id"] == company and initial["model_version"] == version
        advance(run, order["delivered_at"])
        assert find(queue(run)) is None
        advance(run, order["delivered_at"] + tick)
        opened = queue(run)
        row = find(opened)
        assert row["scored_at"] == row["delivered_at"] and row["answered_at"] is None and row["review_score"] is None
        assert abs(row["probability"] - expected) < 1e-12
        rows = opened["orders"]
        waiting_url = run + "/customer-service/workspace?ranking=waiting"
        waiting = api(waiting_url + "&limit=500")
        assert waiting["ranking_version"].startswith("cx-waiting-v1-")
        ranked = waiting["orders"]
        assert ranked == sorted(ranked, key=lambda r: (-r["priority_probability"], r["delivered_at"], r["order_id"]))
        assert len(ranked) == len(rows) and len(ranked) >= 2
        assert {r["order_id"]: r["probability"] for r in ranked} == {r["order_id"]: r["probability"] for r in rows}
        assert api(waiting_url + "&limit=1&offset=1")["orders"] == ranked[1:2]
        from app.inference.customer_service import waiting_release
        waiting_version, waiting_bundle = waiting_release()
        assert waiting["ranking_version"] == waiting_version
        waiting_raw = frame.assign(waiting_days=0)
        waiting_expected = waiting_bundle["model"].predict_proba(waiting_raw[waiting_bundle["features"]])[0, 1]
        assert abs(find(waiting)["priority_probability"] - waiting_expected) < 1e-12
        assert rows == sorted(rows, key=lambda r: (-r["probability"], r["delivered_at"], r["order_id"]))
        assert api(run + "/customer-service/workspace?limit=1&offset=1")["orders"] == rows[1:2]
        case = {"status": "acknowledged", "note": "تابع تجربة التسليم"}
        api(run + "/cases/cx/" + outside, "PUT", case, expected=404)
        api(run + "/cases/cx/" + row["order_id"], "PUT", case)
        assert find(queue(run)) is None and find(queue(run, "following"))["note"] == case["note"]
        advance(run, order["answered_at"])
        assert find(queue(run, "following"))["review_score"] is None
        advance(run, order["answered_at"] + tick)
        advance(run, order["answered_at"] + tick)
        closed = find(queue(run, "history"))
        saved_history = find(api(waiting_url + "&tab=history&limit=500"))
        assert saved_history["priority_probability"] is None and saved_history["probability"] == row["probability"]
        assert closed["review_score"] == order["review_score"] and closed["note"] == case["note"]
        assert closed["probability"] == row["probability"] and find(queue(run, "following")) is None
        assert find(api(run + "/customer-service/awaiting-review?limit=500")) is None
        api(run + "/cases/cx/" + row["order_id"], "PUT", case, expected=404)
        existing = new()
        advance(existing, order["answered_at"] + tick)
        restored = find(queue(existing, "history"))
        assert restored["probability"] == row["probability"] and restored["note"] is None
        assert queue(existing)["total_scored"] == queue(run)["total_scored"]
        shared = api("/runs", "POST", {"seller_id": None}, expected=201)["run_id"]
        made.append(shared)
        pool_run = "/runs/" + shared
        api(pool_run + "/advance", "POST", {"until": "2018-06-08T00:00:00"})
        url = pool_run + "/customer-service/workspace?ranking=waiting"
        whole = api(url + "&limit=10")
        assert sum(whole["waiting_buckets"]) == whole["counts"]["new"] + whole["counts"]["following"]
        assert sum(whole["first_reviews"]) == whole["answered"]
        assert whole["filter_seller_id"] is None and whole["seller_id"] is None
        with engine.connect() as conn:
            mixed = conn.execute(text("""
                SELECT p.order_id, array_agg(DISTINCT i.seller_id ORDER BY i.seller_id) AS sellers
                FROM replay.cx_predictions p JOIN m2.deliveries d USING(order_id) JOIN raw.order_items i USING(order_id)
                WHERE p.run_id=:id AND (d.answered_at IS NULL OR d.answered_at >= :clock)
                GROUP BY p.order_id HAVING count(DISTINCT i.seller_id)>1 ORDER BY p.order_id LIMIT 1
            """), {"id": shared, "clock": whole["clock"]}).mappings().one()
        sellers = mixed["sellers"]
        for sid in sellers:
            filtered = api(url + "&limit=500&seller_id=" + sid)
            assert filtered["filter_seller_id"] == sid and filtered["clock"] == whole["clock"]
            assert filtered["counts"]["new"] < whole["counts"]["new"]
            assert all(sid in item["seller_ids"] for item in filtered["orders"])
            match, = [item for item in filtered["orders"] if item["order_id"] == mixed["order_id"]]
            assert match["seller_ids"] == sellers
        api(pool_run + "/cases/cx/" + mixed["order_id"], "PUT", case)
        for scope in ["", *["&seller_id=" + sid for sid in sellers]]:
            items = api(url + "&tab=following" + scope)["orders"]
            assert len(items) == 1 and items[0]["order_id"] == mixed["order_id"] and items[0]["note"] == case["note"]
        assert api(url)["counts"]["new"] == whole["counts"]["new"] - 1
        api(url + "&seller_id=unknown", expected=404)
        print("Verified pooled queue, optional seller filters and shared multi-seller follow-up.")
        print("Verified delivery-time model parity, ranking and pagination, clock boundaries, seller scope, "
              "case notes, retries and first use on an existing run.")
    finally:
        with engine.begin() as conn:
            for run_id in made:
                conn.execute(text("DELETE FROM replay.runs WHERE run_id=:id"), {"id": run_id})


if __name__ == "__main__":
    check()
