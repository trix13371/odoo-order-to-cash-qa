"""Concurrent HTTP starts compete for one unique product; SQL is the oracle."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
from threading import Barrier
from time import perf_counter_ns

import pytest

from qa.client import Client
from qa.workflow import Case


class OverReservation(AssertionError):
    """Only this confirmed violation is the known product limitation, not setup failures."""


def competing_cases(api, config):
    first = Case.create(api, config)
    second_order = api.create("sale.order", {"partner_id": config["partner_id"],
        "client_order_ref": f"QA-COMPETE-{first.order}", "order_line": [(0, 0, {
            "product_id": first.product, "product_uom_qty": 5,
            "price_unit": 1000, "tax_ids": [(5, 0, 0)]})]})
    second_line = api.read("sale.order", second_order, ["order_line"])["order_line"][0]
    return [first, Case(api, config, first.product, second_order, second_line)]


@pytest.mark.integration
def test_sequential_competing_orders_reserve_only_available_stock(api, config, db):
    first, second = competing_cases(api, config)
    first.confirm()
    second.confirm()
    assert first.stock(db) == (8, 8)
    first.ship(5)
    assert first.stock(db) == (3, 3)
    api.call("sale.order", "action_cancel", ids=[second.order])
    assert first.stock(db) == (3, 0)
    assert first.line_values()["qty_delivered"] == 5
    assert second.line_values()["qty_delivered"] == 0


@pytest.mark.integration
@pytest.mark.xfail(strict=True, raises=OverReservation,
                   reason="Known Odoo lab limitation: concurrent over-reservation; GitHub issue #2. Not passed.")
def test_simultaneous_orders_do_not_overreserve_the_last_stock(api, config, db):
    cases = competing_cases(api, config)
    first = cases[0]
    barrier = Barrier(2, timeout=10)

    def confirm(order):
        client = Client(config["keys"]["operator"])
        try:
            barrier.wait()
            started = perf_counter_ns()
            response = client.send("sale.order", "action_confirm", ids=[order])
            finished = perf_counter_ns()
            assert response.status_code == 200, "Concurrent confirmation failed; response values withheld"
            return {"order": order, "start_ns": started, "finish_ns": finished, "status": response.status_code}
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = list(pool.map(confirm, [case.order for case in cases]))
    overlap_ms = (min(r["finish_ns"] for r in requests) - max(r["start_ns"] for r in requests)) / 1e6
    assert overlap_ms > 0, "HTTP intervals did not overlap; this run cannot prove concurrent starts"
    for case in cases:
        values = case.order_values()
        assert values["state"] == "sale" and len(values["picking_ids"]) == 1
        case.picking = values["picking_ids"][0]
    stock = first.stock(db)
    rows = db.execute("""SELECT sm.picking_id,SUM(sml.quantity) AS reserved
        FROM stock_move_line sml JOIN stock_move sm ON sm.id=sml.move_id
        WHERE sm.picking_id IN (%s,%s) AND sm.state NOT IN ('done','cancel')
        GROUP BY sm.picking_id ORDER BY sm.picking_id""", tuple(c.picking for c in cases)).fetchall()
    output = Path(__file__).resolve().parents[1] / "reports/concurrent-reservations.json"
    output.parent.mkdir(exist_ok=True)
    evidence = {"captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "kind": "simultaneous JSON-2 requests plus independent read-only SQL",
        "product_id": first.product, "order_ids": [case.order for case in cases],
        "demand_each": 5, "initial_stock": 8, "http_intervals_overlap_ms": round(overlap_ms, 3),
        "on_hand": float(stock[0]), "total_reserved": float(stock[1]),
        "reserved_by_picking": [{"picking": row["picking_id"], "reserved": float(row["reserved"])} for row in rows],
        "expected_max_reserved": 8, "database_lock_interleaving_forced": False,
        "issue": "https://github.com/trix13371/odoo-order-to-cash-qa/issues/2",
        "result": "failed_over_reservation" if stock[1] > stock[0] else "invariant_satisfied"}
    output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    if stock[1] > stock[0]:
        raise OverReservation(f"Expected reserved<=on_hand, observed {stock[1]} reserved / {stock[0]} on hand")
    assert stock == (8, 8)
    assert sorted(row["reserved"] for row in rows) == [3, 5]
    winner_picking = next(row["picking_id"] for row in rows if row["reserved"] == 5)
    winner = next(case for case in cases if case.picking == winner_picking)
    other = next(case for case in cases if case is not winner)
    winner.ship(5)
    assert first.stock(db) == (3, 3)
    api.call("sale.order", "action_cancel", ids=[other.order])
    assert first.stock(db) == (3, 0)
    assert winner.line_values()["qty_delivered"] == 5
    assert other.line_values()["qty_delivered"] == 0
    assert other.order_values()["state"] == "cancel"
