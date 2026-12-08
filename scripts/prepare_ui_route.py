"""Prepare only a synthetic product/stock; the business order is created in the UI."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qa.client import Client, lab_config
from qa.database import connect


def main():
    config = lab_config()
    client = Client(config["keys"]["operator"])
    marker = uuid4().hex[:8]
    name = f"QA-UI-{marker}"
    output = ROOT / "reports/ui-route" / f"run-{marker}"
    output.mkdir(parents=True)
    try:
        product = client.create("product.product", {"name": name, "type": "consu", "is_storable": True,
            "invoice_policy": "delivery", "list_price": 1000, "taxes_id": [(5, 0, 0)],
            "property_account_income_id": config["income_account_id"]})
        quant = client.create("stock.quant", {"product_id": product,
            "location_id": config["stock_location_id"], "inventory_quantity": 8})
        client.call("stock.quant", "action_apply_inventory", ids=[quant])
        with connect() as db:
            row = db.execute("""SELECT SUM(quantity) AS quantity,SUM(reserved_quantity) AS reserved
                FROM stock_quant WHERE product_id=%s AND location_id=%s""",
                (product, config["stock_location_id"])).fetchone()
            assert row["quantity"] == 8 and row["reserved"] == 0
        data = {"prepared_at_utc": datetime.now(timezone.utc).isoformat(), "product_id": product,
            "product_name": name, "partner_name": "QA Synthetic Customer", "initial_stock": 8,
            "price": 1000, "currency": "USD", "invoice_policy": "delivery", "taxes": "none",
            "preparation_method": "API inventory adjustment and independent SQL; no order created",
            "owner_personal_manual_execution": "Not run"}
        (output / "preparation.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"Product: {name}, id={product}, stock=8, reserve=0. Create an order for 5 through the UI.")
        print(f"UI_ROUTE_DIR={output}")
    finally:
        client.close()


if __name__ == "__main__":
    main()
