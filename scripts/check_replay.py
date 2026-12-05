"""Exercise the running local API against the audited Olist snapshot."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import engine


def api(path, method="GET", body=None, expected=200):
    data = json.dumps(body).encode() if body is not None else None
    request = Request("http://127.0.0.1:8000" + path, data=data, method=method,
                      headers={"Content-Type": "application/json"})
    try:
        response = urlopen(request, timeout=120)
    except HTTPError as error:
        response = error
    with response:
        payload = response.read().decode()
        assert response.status == expected, (path, response.status, payload)
        return json.loads(payload)


def check():
    made = []
    try:
        for _ in range(2):
            made.append(api("/runs", "POST", expected=201)["run_id"])
        run, other = [f"/runs/{value}" for value in made]
        with engine.connect() as conn:
            example = conn.execute(text("""
                SELECT order_id, order_purchase_timestamp, order_delivered_customer_date
                FROM raw.orders WHERE order_purchase_timestamp >= '2018-06-01'
                    AND order_purchase_timestamp < '2018-06-02'
                    AND order_delivered_customer_date::date > order_estimated_delivery_date::date
                ORDER BY order_purchase_timestamp LIMIT 1
            """)).one()
        order, purchase, delivery = example
        detail = f"{run}/orders/{order}"
        def advance(t):
            return api(run + "/advance", "POST", {"until": t.isoformat()})

        advance(purchase)
        api(detail, expected=404)
        tick = timedelta(microseconds=1)
        assert advance(purchase + tick)["new_predictions"] >= 1
        assert advance(purchase + tick)["new_predictions"] == 0
        at_checkout = api(detail)
        assert 0 <= at_checkout["probability"] <= 1 and at_checkout["is_late"] is None
        assert api(run + "/shipping/queue")["orders"]
        case = {"status": "acknowledged", "note": "Check transport"}
        for _ in range(2):
            api(f"{run}/cases/shipping/{order}", "PUT", case)
        assert len(api(run + "/cases")["cases"]) == 1
        assert api(other + "/orders")["orders"] == [] and not api(other + "/cases")["cases"]
        api(detail.replace(run, other), expected=404)
        advance(datetime(2018, 6, 4))
        first = api(run + "/planning/weekly")["weeks"][0]
        assert first["forecast"] > 0 and first["actual"] is None
        advance(delivery)
        assert api(detail)["is_late"] is None
        advance(delivery + tick)
        delivered = api(detail)
        assert delivered["is_late"] is True and delivered["probability"] == at_checkout["probability"]
        assert "OrderDelivered" in [e["event_type"] for e in delivered["events"]]
        api(run + "/advance", "POST", {"until": purchase.isoformat()}, expected=422)
        advance(datetime(2018, 10, 30))
        health = api(run + "/model-health")
        with engine.connect() as conn:
            arrivals = conn.scalar(text("""SELECT count(*) FROM raw.orders
                WHERE order_purchase_timestamp >= '2018-06-01' AND order_purchase_timestamp < '2018-08-27'"""))
            labeled = conn.scalar(text("SELECT count(*) FROM m1.delay_test"))
        assert health["scored"] == arrivals and health["labeled"] == labeled
        assert 0 <= health["brier"] <= 1
        closing = api(run + "/planning/weekly")["weeks"][-1]
        assert closing["forecast"] == first["forecast"] and closing["actual"] > 0
        assert api(run + "/kpis")["labeled_deliveries"] >= health["labeled"]
        assert api(run + "/customer-service/awaiting-review")["orders"]
        print("Verified both isolated runs, checkout, delivery, repeated advances, cases, weekly forecasts and all test scores.")
        print(health)
    finally:
        with engine.begin() as conn:
            for run_id in made:
                conn.execute(text("DELETE FROM replay.runs WHERE run_id=:id"), {"id": run_id})


if __name__ == "__main__":
    check()
