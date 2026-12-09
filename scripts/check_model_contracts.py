"""Exercise the independent HTTP model contracts on their default local ports."""
import json
from math import isclose
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def post(port, path, body, expected=200):
    request = Request(f"http://127.0.0.1:{port}/v1/{path}", data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    try:
        response = urlopen(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        payload = json.load(response)
        assert response.status == expected, (response.status, payload)
        return payload


def check():
    checkout = dict(order_id="demo-1", promised_days=12, customer_state="SP", item_count=2, seller_count=1,
                    interstate=1, log_distance=5.5, log_freight=3.1, network_late_rate=0.06, lane_late_rate=None,
                    first_seller_late_rate=None, lane_slack_days=None, seller_slack_days=None, state_missed_14d=0.08)
    delivery = dict(order_id="demo-1", delay_days=3, delivery_days=15.0, handoff_days=2.0,
                    item_count=2, seller_count=1, product_count=2, item_value=120.0, freight=22.0)
    for port, order in [(8001, checkout), (8002, delivery)]:
        result = post(port, "predict", {"orders": [order]})
        assert len(result["predictions"]) == 1 and result["predictions"][0]["order_id"] == "demo-1"
        assert 0 <= result["predictions"][0]["probability"] <= 1
        repeated = post(port, "predict", {"expected_version": result["model_version"],
                                          "orders": [order, dict(order, order_id="demo-2")]})
        assert [row["order_id"] for row in repeated["predictions"]] == ["demo-1", "demo-2"]
        assert all(isclose(row["probability"], result["predictions"][0]["probability"], abs_tol=1e-12, rel_tol=0)
                   for row in repeated["predictions"])
        post(port, "predict", {"orders": []}, 422)
        post(port, "predict", {"orders": [order, order]}, 422)
        post(port, "predict", {"orders": [dict(order, review_score=1)]}, 422)
        post(port, "predict", {"expected_version": "unavailable", "orders": [order]}, 409)
        print(port, result)
    waiting = dict(delivery, waiting_days=7)
    priority = post(8002, "prioritize", {"orders": [waiting]})
    assert priority["model_version"].startswith("cx-waiting-v1-")
    assert priority["predictions"][0]["order_id"] == waiting["order_id"]
    post(8002, "prioritize", {"orders": [dict(waiting, waiting_days=-1)]}, 422)
    post(8002, "prioritize", {"orders": [delivery]}, 422)
    post(8002, "prioritize", {"orders": [waiting], "expected_version": "missing"}, 409)
    print("Waiting", priority)
    week = dict(week_start="2018-06-04", completed_weeks=[2, 4, 3, 5, 4, 2, 6, 5])
    ridge = post(8003, "forecast", week)
    assert ridge["method"] == "shared_ridge" and ridge["week_start"] == week["week_start"]
    assert post(8003, "forecast", dict(week, method="previous_complete_week"))["forecast_orders"] == 5
    post(8003, "forecast", dict(week, expected_version="unavailable"), 409)
    post(8003, "forecast", dict(week, week_start="2018-06-05"), 422)
    post(8003, "forecast", dict(week, completed_weeks=[1, 2]), 422)
    print(8003, ridge)


if __name__ == "__main__":
    check()
