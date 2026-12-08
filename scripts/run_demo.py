"""Reproduce the whole business case and export allowlisted API/SQL evidence."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qa.client import Client, lab_config
from qa.database import connect
from qa.workflow import Case


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=root / "evidence")
    output = parser.parse_args().output_dir
    config = lab_config()
    api = Client(config["keys"]["operator"])
    try:
        case = Case.create(api, config)
        snapshots = []
        with connect() as db:
            def capture(stage):
                stock = case.stock(db)
                line = case.line_values()
                snapshots.append({"stage": stage, "on_hand": float(stock[0]),
                    "reserved": float(stock[1]), "ordered": line["product_uom_qty"],
                    "delivered_net": line["qty_delivered"], "invoiced_net": line["qty_invoiced"]})

            capture("draft")
            case.confirm()
            capture("confirmed")
            case.ship(3)
            capture("partially_shipped")
            backorder = case.cancel_backorder()
            capture("remainder_cancelled")
            invoice = case.invoice()
            capture("invoiced")
            return_picking = case.return_goods(1)
            capture("goods_returned_no_credit_yet")
            credit = case.credit(invoice, 1)
            capture("credit_posted")
            documents = db.execute("""SELECT id,move_type,state,amount_total,amount_residual,
                reversed_entry_id FROM account_move WHERE id IN (%s,%s) ORDER BY id""",
                (invoice, credit)).fetchall()
            rows = db.execute("""SELECT sm.id,sm.state,sm.product_uom_qty,sm.quantity,
                src.usage AS source_usage,dst.usage AS destination_usage,
                sm.origin_returned_move_id FROM stock_move sm
                JOIN stock_location src ON src.id=sm.location_id
                JOIN stock_location dst ON dst.id=sm.location_dest_id
                WHERE sm.product_id=%s ORDER BY sm.id""", (case.product,)).fetchall()
            assert case.stock(db) == (6, 0)
            assert case.line_values()["qty_delivered"] == case.line_values()["qty_invoiced"] == 2
            assert sum(r["amount_residual"] for r in documents) == 2000

        def money_rows(records):
            return [{k: float(v) if k in ("amount_total", "amount_residual", "product_uom_qty", "quantity") else v
                     for k, v in record.items()} for record in records]

        result = {"captured_at_utc": datetime.now(timezone.utc).isoformat(),
            "product": "Odoo Community 19.0-20261203", "method": "automated JSON-2 + read-only PostgreSQL",
            "currency": "USD", "taxes": "none in this synthetic case",
            "ids": {"product": case.product, "order": case.order, "line": case.line,
                "delivery": case.picking, "cancelled_backorder": backorder,
                "return": return_picking, "invoice": invoice, "credit": credit},
            "stages": snapshots, "documents": money_rows(documents), "stock_moves": money_rows(rows),
            "result": "passed", "real_payment_performed": False}
        target = output / "business-run.json"
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Business case passed: stock 6, reservation 0, net delivered/invoiced 2, residual 2000 USD.")
    finally:
        api.close()


if __name__ == "__main__":
    main()
