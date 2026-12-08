"""Read back one interactive UI stage through API/SQL; do not perform business actions."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qa.client import Client, lab_config
from qa.database import connect

EXPECTED = {
    "order_created": (8, 0, 0, 0), "order_confirmed": (8, 5, 0, 0),
    "partial_delivery": (5, 2, 3, 0), "backorder_cancelled": (5, 0, 3, 0),
    "invoice_posted": (5, 0, 3, 3), "goods_returned": (6, 0, 2, 3),
    "credit_posted": (6, 0, 2, 2),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--order", type=int, required=True)
    parser.add_argument("--stage", choices=EXPECTED, required=True)
    parser.add_argument("--actor", choices=["sales", "warehouse", "accountant", "operator"], required=True)
    args = parser.parse_args()
    preparation = json.loads((args.run_dir / "preparation.json").read_text())
    config = lab_config()
    client = Client(config["keys"]["operator"])
    try:
        order = client.read("sale.order", args.order, ["name", "state", "order_line", "picking_ids", "invoice_ids", "user_id"])
        assert len(order["order_line"]) == 1
        line = client.read("sale.order.line", order["order_line"][0],
                           ["product_id", "product_uom_qty", "qty_delivered", "qty_invoiced"])
        assert line["product_id"][0] == preparation["product_id"], "Order must belong to this UI dataset"
        assert line["product_uom_qty"] == 5
        assert order["state"] == ("draft" if args.stage == "order_created" else "sale")
        with connect() as db:
            stock = db.execute("""SELECT COALESCE(SUM(quantity),0) AS on_hand,
                COALESCE(SUM(reserved_quantity),0) AS reserved FROM stock_quant
                WHERE product_id=%s AND location_id=%s""",
                (preparation["product_id"], config["stock_location_id"])).fetchone()
            documents = db.execute("""SELECT id,name,move_type,state,amount_total,amount_residual,
                reversed_entry_id FROM account_move WHERE id=ANY(%s) ORDER BY id""",
                (order["invoice_ids"],)).fetchall()
            moves = db.execute("""SELECT id,picking_id,state,product_uom_qty,quantity,origin_returned_move_id
                FROM stock_move WHERE product_id=%s ORDER BY id""", (preparation["product_id"],)).fetchall()
        actual = (stock["on_hand"], stock["reserved"], line["qty_delivered"], line["qty_invoiced"])
        assert actual == EXPECTED[args.stage], f"{args.stage}: observed {actual}, expected {EXPECTED[args.stage]}"
        if args.stage in {"invoice_posted", "goods_returned", "credit_posted"}:
            assert documents and all(d["state"] == "posted" for d in documents)
            residual = sum(d["amount_residual"] for d in documents)
            assert residual == (2000 if args.stage == "credit_posted" else 3000)
            invoices = [d for d in documents if d["move_type"] == "out_invoice"]
            assert len(invoices) == 1 and invoices[0]["amount_total"] == 3000
            if args.stage == "credit_posted":
                credits = [d for d in documents if d["move_type"] == "out_refund"]
                assert len(credits) == 1 and credits[0]["amount_total"] == 1000
                assert credits[0]["reversed_entry_id"] == invoices[0]["id"]
                assert credits[0]["amount_residual"] == 0
        data = {"captured_at_utc": datetime.now(timezone.utc).isoformat(), "stage": args.stage,
            "business_actions": "interactive browser UI by agent", "actor": f"qa_{args.actor}",
            "read_back": "operator API plus independent read-only SQL", "order": order, "line": line,
            "stock": stock, "documents": documents, "stock_moves": moves, "result": "passed",
            "owner_personal_manual_execution": "Not run"}
        (args.run_dir / f"{args.stage}.json").write_text(json.dumps(data, indent=2, default=str) + "\n", encoding="utf-8")
        print(f"Verified UI checkpoint {args.stage}: stock/reserve/delivered/invoiced={actual}")
    finally:
        client.close()


if __name__ == "__main__":
    main()
