"""Reconcile the historical dashboard and capacity policies with the audited Olist week."""
from decimal import Decimal

from check_replay import api


def check():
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
