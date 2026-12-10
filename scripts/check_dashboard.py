"""Reconcile the historical dashboard and capacity policies with the audited Olist week."""
from decimal import Decimal

from check_replay import api


def check():
    market = api("/analytics/market-explorer")
    furniture = market["furniture_decor"]
    assert market["all"]["orders"] == 43428
    assert (furniture["orders"], furniture["interstate"]) == (3111, 1968)
    assert (furniture["buyers"]["SP"], furniture["sellers"]["SP"]) == (1340, 2321)
    assert furniture["routes"][0] == {"seller": "SP", "buyer": "RJ", "orders": 314}
    for category in market.values():
        assert sum(category["buyers"].values()) == category["orders"] <= sum(category["sellers"].values())
        assert 0 <= category["interstate"] <= category["orders"]
        assert all(route["buyer"] != route["seller"] and route["orders"] <= category["interstate"]
                   for route in category["routes"])

    freight = api("/analytics/market-explorer?view=freight")
    assert freight.keys() == market.keys()
    for category, rows in freight.items():
        assert sum(r["orders"] for r in rows) == market[category]["orders"]
        assert sum(r["orders"] for r in rows if r["interstate"]) == market[category]["interstate"]
    for interstate, expected in [(False, (1143, 2085536, 10734950)), (True, (1968, 5796323, 21723810))]:
        rows = [r for r in freight["furniture_decor"] if r["interstate"] == interstate]
        assert tuple(sum(r[field] for r in rows) for field in ("orders", "freight_cents", "product_cents")) == expected

    sellers = api("/analytics/seller-scorecards")["sellers"]
    assert len(sellers) == 1690
    example = next(s for s in sellers if s["id"] == "218d46b86c1881d022bce9c68a7d4b15")
    assert (example["sales"], example["orders"], example["dated"], example["on_time"], example["rated"]) == (2861602, 188, 188, 179, 187)
    assert (example["category"], example["peer_orders"], example["peer_dated"], example["peer_rated"]) == ("sports_leisure", 4075, 4074, 4052)
    assert sum(s["category"] == example["category"] for s in sellers) == 176
    for seller in sellers:
        assert len(seller["monthly"]) == 12 and sum(seller["monthly"]) == seller["sales"]
        assert sum(seller["stars"]) == seller["rated"] <= seller["orders"]
        assert seller["on_time"] <= seller["dated"] <= seller["orders"]

    payments = api("/analytics/payments-installments")
    assert (payments["orders"], payments["paid"], payments["mixed"]) == (43428, 692290024, 1127)
    assert sum(method["cents"] for method in payments["methods"]) == payments["paid"]
    assert payments["combos"] == [{"types":["credit_card", "voucher"], "orders":1127}]
    assert next(t for t in payments["tiers"] if t["plan"] == 10) == {
        "plan":10, "orders":2843, "cents":108442254,
    }
    retention = api("/analytics/customer-retention")
    overall = retention["all"]
    months = retention["months"]
    assert [month["month"] for month in months] == list(range(1, 13))
    assert sum(month["n"] for month in months) == overall["n"] == 42131
    assert overall["curve"][180] == 1302 and round(overall["median"], 1) == 15.8
    assert overall["bins"] == [561, 190, 156, 117, 278]
    for cohort in [overall, *months]:
        assert len(cohort["curve"]) == 181 and cohort["curve"] == sorted(cohort["curve"])
        assert sum(cohort["bins"]) == cohort["curve"][-1] <= cohort["n"]
    assert [sum(day) for day in zip(*(m["curve"] for m in months))] == overall["curve"]

    product = api("/analytics/product-intelligence")
    assert (product["orders"], product["reviews"], product["sales"]) == (43428, 43100, 5962902.01)
    assert len(product["top"]) == 8
    leader = product["top"][0]
    assert (leader["category"], leader["orders"], leader["sales"]) == ("bed_bath_table", 4423, 490596.92)
    for category in product["top"]:
        assert len(category["monthly"]) == 12
        assert sum(Decimal(str(v)) for v in category["monthly"]) == Decimal(str(category["sales"]))
    executive = api("/analytics/executive?start=2018-06-04")
    days = [r for r in executive["daily_states"] if r["day"] >= executive["start"]]
    assert sum(r["orders"] for r in days) == 1438
    assert sum(Decimal(str(r["sales"])) for r in days) == Decimal("204184.02")
    assert sum(r["delivered"] - r["late"] for r in days) == 1403
    assert sum(r["priced"] for r in days) == 1435
    shipping = api("/analytics/shipping-performance?start=2018-06-04")
    week = [r for r in shipping if r["day"] >= "2018-06-04"]
    assert sum(r["delivered"] for r in week) == 1772
    assert sum(r["delivered"] - r["late"] for r in week) == 1556
    for strategy, hits, known, before in [("risk", 142, 1683, 130), ("fifo", 272, 1501, 197)]:
        data = api(f"/analytics/review-capacity?budget=20&strategy={strategy}")
        sample = data["shortlist"]["orders"]
        assert len({row["order_id"] for row in sample}) == 20
        assert all("late" not in row and "arrival" not in row for row in sample)
        result = data["test"][strategy]
        assert (result["reviewed"], result["days"], result["late"], result["known"],
                result["before_promise"]) == (1740, 87, hits, known, before)
    print("Verified purchase and delivery cohorts, BRL totals, and both daily review policies.")


if __name__ == "__main__":
    check()
