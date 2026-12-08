import psycopg
import pytest

from qa.client import Client
from qa.workflow import Case

pytestmark = pytest.mark.integration


def test_salesperson_confirms_assigned_order(api, config, db):
    case = Case.create(api, config)
    api.call("sale.order", "write", ids=[case.order], vals={"user_id": config["user_ids"]["sales"]})
    user = Client(config["keys"]["sales"])
    try:
        user.call("sale.order", "action_confirm", ids=[case.order])
    finally:
        user.close()
    assert case.order_values()["state"] == "sale"
    assert case.stock(db) == (8, 5)


def test_warehouse_user_completes_delivery(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    moves = api.read("stock.picking", case.picking, ["move_ids"])["move_ids"]
    user = Client(config["keys"]["warehouse"])
    try:
        user.call("stock.move", "write", ids=moves, vals={"quantity": 5, "picked": True})
        user.call("stock.picking", "button_validate", ids=[case.picking])
    finally:
        user.close()
    assert case.stock(db) == (3, 0)
    assert case.line_values()["qty_delivered"] == 5


def test_accountant_posts_invoice(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    case.ship(3)
    assert case.invoice_response().status_code == 200
    invoice = case.order_values()["invoice_ids"][0]
    user = Client(config["keys"]["accountant"])
    try:
        user.call("account.move", "action_post", ids=[invoice])
    finally:
        user.close()
    row = db.execute("SELECT state,amount_total FROM account_move WHERE id=%s", (invoice,)).fetchone()
    assert row == {"state": "posted", "amount_total": 3000}


def test_warehouse_user_cannot_post_invoice(api, config, db):
    case = Case.create(api, config)
    case.confirm()
    case.ship(3)
    assert case.invoice_response().status_code == 200
    invoice = case.order_values()["invoice_ids"][0]
    user = Client(config["keys"]["warehouse"])
    try:
        response = user.send("account.move", "action_post", ids=[invoice])
    finally:
        user.close()
    assert response.status_code == 403
    assert response.json()["name"] == "odoo.exceptions.AccessError"
    assert db.execute("SELECT state FROM account_move WHERE id=%s", (invoice,)).fetchone()["state"] == "draft"


def test_salesperson_cannot_change_inventory(api, config, db):
    case = Case.create(api, config)
    quant = api.search("stock.quant", [["product_id", "=", case.product],
                                      ["location_id", "=", config["stock_location_id"]]], ["quantity"])[0]
    user = Client(config["keys"]["sales"])
    try:
        response = user.send("stock.quant", "write", ids=[quant["id"]], vals={"quantity": 999})
    finally:
        user.close()
    assert response.status_code == 403
    assert case.stock(db) == (8, 0)


def test_invalid_api_key_is_rejected():
    client = Client("invalid-local-test-key")
    try:
        response = client.send("sale.order", "search_read", domain=[], fields=["name"])
    finally:
        client.close()
    assert response.status_code == 401


def test_sql_reader_has_no_update_grant_even_in_read_write_transaction(db):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db.transaction():
            db.execute("SET TRANSACTION READ WRITE")
            db.execute("UPDATE res_company SET name=name WHERE id=1")
