import pytest

from qa.workflow import Case

pytestmark = pytest.mark.integration


def test_partial_delivery_cancel_and_return_reconcile_stock_and_money(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    assert case.stock(db) == (8, 5)
    case.ship(3)
    assert case.line_values()["qty_delivered"] == 3
    assert case.stock(db) == (5, 2)
    case.cancel_backorder()
    assert case.stock(db) == (5, 0)
    invoice = case.invoice()
    assert api.read("account.move", invoice, ["amount_total", "state"]) == {
        "id": invoice, "amount_total": 3000, "state": "posted"}
    case.return_goods(1)
    assert case.stock(db) == (6, 0)
    credit = case.credit(invoice, 1)
    assert case.line_values()["qty_delivered"] == 2
    assert case.line_values()["qty_invoiced"] == 2
    documents = db.execute("SELECT move_type, amount_total, amount_residual, state FROM account_move WHERE id IN (%s,%s) ORDER BY id", (invoice, credit)).fetchall()
    assert [(r["move_type"], r["amount_total"], r["state"]) for r in documents] == [
        ("out_invoice", 3000, "posted"), ("out_refund", 1000, "posted")]
    assert sum(r["amount_residual"] for r in documents) == 2000


def test_delivered_policy_rejects_invoice_before_delivery(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    before = case.stock(db)
    response = case.invoice_response()
    assert response.status_code == 422
    assert response.json()["name"] == "odoo.exceptions.UserError"
    assert case.order_values()["invoice_ids"] == []
    assert case.stock(db) == before == (8, 5)


def test_ordered_policy_allows_invoice_before_delivery(api, config, db):
    case = Case.create(api, config, policy="order")
    case.confirm()
    invoice = case.invoice()
    assert api.read("account.move", invoice, ["amount_total"])["amount_total"] == 5000
    assert case.line_values()["qty_delivered"] == 0
    assert case.stock(db) == (8, 5)


def test_cancel_before_shipping_releases_reservation(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    api.call("sale.order", "action_cancel", ids=[case.order])
    assert case.order_values()["state"] == "cancel"
    assert case.stock(db) == (8, 0)
    assert case.order_values()["invoice_ids"] == []


def test_repeated_confirmation_is_rejected_without_new_reservations(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    pickings = case.order_values()["picking_ids"]
    response = api.send("sale.order", "action_confirm", ids=[case.order])
    assert response.status_code == 422
    assert response.json()["name"] == "odoo.exceptions.UserError"
    assert case.order_values()["picking_ids"] == pickings
    assert case.stock(db) == (8, 5)


def test_repeated_delivery_validation_does_not_double_ship(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    case.ship(3)
    before = case.stock(db)
    api.call("stock.picking", "button_validate", ids=[case.picking])
    assert case.stock(db) == before == (5, 2)
    assert case.line_values()["qty_delivered"] == 3


def test_goods_return_does_not_automatically_create_credit_note(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    case.ship(3)
    case.cancel_backorder()
    invoice = case.invoice()
    case.return_goods(1)
    assert case.stock(db) == (6, 0)
    assert case.line_values()["qty_delivered"] == 2
    assert case.order_values()["invoice_ids"] == [invoice]
    assert api.read("account.move", invoice, ["amount_residual"])["amount_residual"] == 3000
