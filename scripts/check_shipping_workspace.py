"""Check seller boundaries, ranking, follow-up and delivery-time visibility via HTTP."""
from datetime import datetime, timedelta
from sqlalchemy import text
from check_replay import api, engine


def check():
    company = api("/shipping/companies")[0]["seller_id"]
    run = api("/runs", "POST", {"seller_id": company}, expected=201)
    path = "/runs/" + run["run_id"]
    try:
        assert run["model_version"].startswith("shipping-v2-")
        assert not api(path + "/shipping/workspace")["orders"]
        api(path + "/advance", "POST", {"until": "2018-06-08"})
        queue = api(path + "/shipping/workspace")
        rows = queue["orders"]
        assert rows and len(rows) <= 10 and all(r["is_late"] is None for r in rows)
        assert rows == sorted(rows, key=lambda r: (-r["probability"], r["order_id"]))
        with engine.connect() as conn:
            all_scoped = conn.scalar(text("""
                SELECT bool_and(replay.in_company(order_id,:company))
                FROM replay.predictions WHERE run_id=:id
            """), {"id":run["run_id"], "company":company})
            assert all_scoped
            outside = conn.scalar(text("""
                SELECT order_id FROM raw.orders WHERE order_purchase_timestamp < '2018-06-08'
                AND NOT replay.in_company(order_id,:company) LIMIT 1
            """), {"company": company})
            delivery = conn.scalar(text("""
                SELECT order_delivered_customer_date FROM raw.orders WHERE order_id=:id
            """), {"id":rows[0]["order_id"]})
        assert api(path + "/kpis")["purchases"] > 0
        assert api(path + "/planning/weekly")["weeks"]
        api(path + "/orders/" + outside, expected=404)
        case = {"status":"acknowledged", "note":"Confirm handoff with carrier."}
        api(path + "/cases/shipping/" + outside, "PUT", case, expected=404)
        api(path + "/cases/cx/" + outside, "PUT", case, expected=404)
        order = rows[0]["order_id"]
        api(path + "/cases/shipping/" + order, "PUT", case)
        following = api(path + "/shipping/workspace?tab=following")["orders"][0]
        assert following["order_id"] == order and following["note"] == case["note"]
        assert all(r["order_id"] != order for r in api(path + "/shipping/workspace")["orders"])
        api(path + "/cases/shipping/" + order, "PUT", {**case,"status":"closed"})
        assert api(path + "/shipping/workspace?tab=history")["orders"]
        assert api(path + "/orders/" + order)["is_late"] is None
        if delivery and delivery < datetime(2018,10,30):
            api(path + "/advance", "POST", {"until":(delivery+timedelta(seconds=1)).isoformat()})
            actual = api(path + "/orders/" + order)
            assert actual["is_late"] is not None and actual["probability"] == rows[0]["probability"]
        print("Verified company scope, V2 queue order, notes, case transitions and delivery visibility.")
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM replay.runs WHERE run_id=:id"), {"id":run["run_id"]})


if __name__ == "__main__":
    check()
