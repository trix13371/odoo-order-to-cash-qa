import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from qa.workflow import Case

pytestmark = pytest.mark.ui
IMAGES = Path(__file__).resolve().parents[1] / "reports/ui"


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1440, "height": 1000}, "locale": "en-US"}


def open_order_ui(page, route):
    page.set_default_timeout(30000)
    page.goto("http://127.0.0.1:8097/web/login?db=odoo_qa")
    page.locator("#login").fill("qa_operator")
    page.locator("#password").fill("Local_qa_user_123!")
    page.get_by_role("button", name="Log in", exact=True).click()
    page.locator(".o_main_navbar").wait_for(timeout=45000)
    page.goto(f"http://127.0.0.1:8097/odoo/{route}")
    page.locator(".o_form_view").wait_for(timeout=45000)


def test_ui_confirmation_reserves_stock(page, api, config, db, browser_name):
    case = Case.create(api, config)
    open_order_ui(page, f"sales/{case.order}")
    page.get_by_role("button", name="Confirm", exact=True).click()
    expect(page.get_by_role("button", name="Create Invoice", exact=True)).to_be_visible(timeout=30000)
    assert case.order_values()["state"] == "sale"
    assert case.stock(db) == (8, 5)
    images = IMAGES / browser_name
    images.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(images / "order-confirmed.png"), full_page=True, animations="disabled")


def test_ui_invoice_shows_balance_after_partial_credit(page, api, config, db, browser_name):
    case = Case.create(api, config)
    case.confirm()
    case.ship(3)
    case.cancel_backorder()
    invoice = case.invoice()
    case.return_goods(1)
    case.credit(invoice, 1)
    open_order_ui(page, f"invoicing/{invoice}")
    expect(page.locator('.o_field_widget[name="amount_residual"]')).to_contain_text(re.compile(r"2,000\.00"))
    assert db.execute("SELECT amount_residual FROM account_move WHERE id=%s", (invoice,)).fetchone()["amount_residual"] == 2000
    assert case.stock(db) == (6, 0)
    images = IMAGES / browser_name
    images.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(images / "invoice-after-credit.png"), full_page=True, animations="disabled")
