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


def check_marketplace():
    run_id = api("/runs", "POST", {"seller_id": None}, expected=201)["run_id"]
    path = "/runs/" + run_id
    try:
        api(path + "/advance", "POST", {"until": "2018-06-08"})
        url = path + "/shipping/workspace?scope=assigned"
        queue = api(url)
        assert queue["seller_id"] is None and queue["filter_seller_id"] is None
        with engine.connect() as conn:
            n, missing = conn.execute(text("""
                SELECT count(*) FILTER (WHERE f.seller_count>0), count(*) FILTER (WHERE f.seller_count=0)
                FROM replay.predictions p JOIN m1.shipping_checkout f USING(order_id)
                WHERE p.run_id=:run
            """), {"run":run_id}).one()
            order, sellers = conn.execute(text("""
                SELECT p.order_id, array_agg(DISTINCT i.seller_id ORDER BY i.seller_id)
                FROM replay.predictions p JOIN raw.order_items i USING(order_id)
                LEFT JOIN analytics.delivery_outcomes d ON d.order_id=p.order_id
                    AND d.order_delivered_customer_date>=p.purchased_at AND d.order_delivered_customer_date<:clock
                WHERE p.run_id=:run AND d.order_id IS NULL GROUP BY p.order_id
                HAVING count(DISTINCT i.seller_id)>1 ORDER BY p.order_id LIMIT 1
            """), {"run":run_id, "clock":queue["clock"]}).one()
        assert sum(queue["counts"].values()) == n and missing > 0
        assert sum(api(path+"/shipping/workspace")["counts"].values()) == n + missing
        assert api(url+"&offset=1&limit=1")["orders"] == queue["orders"][1:2]
        for seller in sellers:
            filtered = api(url+"&limit=100&seller_id="+seller)
            assert filtered["filter_seller_id"] == seller and filtered["clock"] == queue["clock"]
            assert all(seller in item["seller_ids"] for item in filtered["orders"])
            match, = [item for item in filtered["orders"] if item["order_id"]==order]
            assert match["seller_ids"] == sellers
        case = {"status":"acknowledged", "note":"One shipment follow-up across sellers."}
        api(path+"/cases/shipping/"+order, "PUT", case)
        for seller_filter in ["", *["&seller_id="+sid for sid in sellers]]:
            following, = api(url+"&tab=following"+seller_filter)["orders"]
            assert following["order_id"]==order and following["note"]==case["note"]
        assert api(url)["counts"]["new"] == queue["counts"]["new"]-1
        api(url+"&seller_id=unknown", expected=404)
        print("Verified pooled seller orders, optional filters, pagination and shared case actions.")
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM replay.runs WHERE run_id=:id"), {"id":run_id})


if __name__ == "__main__":
    check()
    check_marketplace()
