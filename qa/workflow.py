"""Public JSON-2 business actions on uniquely named synthetic orders."""
from dataclasses import dataclass
from uuid import uuid4


@dataclass
class Case:
    api: object
    config: dict
    product: int
    order: int
    line: int
    picking: int | None = None

    @classmethod
    def create(cls, api, config, policy="delivery"):
        marker = uuid4().hex[:12]
        product = api.create("product.product", {
            "name": f"QA-{marker}", "type": "consu", "is_storable": True,
            "invoice_policy": policy, "list_price": 1000, "taxes_id": [(5, 0, 0)],
            "property_account_income_id": config["income_account_id"],
        })
        quant = api.create("stock.quant", {"product_id": product,
            "location_id": config["stock_location_id"], "inventory_quantity": 8})
        api.call("stock.quant", "action_apply_inventory", ids=[quant])
        order = api.create("sale.order", {"partner_id": config["partner_id"],
            "client_order_ref": f"QA-{marker}", "order_line": [(0, 0, {
                "product_id": product, "product_uom_qty": 5,
                "price_unit": 1000, "tax_ids": [(5, 0, 0)],
            })]})
        line = api.read("sale.order", order, ["order_line"])["order_line"][0]
        return cls(api, config, product, order, line)

    def order_values(self):
        return self.api.read("sale.order", self.order, ["state", "picking_ids", "invoice_ids", "name"])

    def line_values(self):
        return self.api.read("sale.order.line", self.line, ["product_uom_qty", "qty_delivered", "qty_invoiced"])

    def stock(self, db):
        row = db.execute("""SELECT COALESCE(SUM(quantity),0) AS on_hand,
            COALESCE(SUM(reserved_quantity),0) AS reserved FROM stock_quant
            WHERE product_id=%s AND location_id=%s""",
            (self.product, self.config["stock_location_id"])).fetchone()
        return row["on_hand"], row["reserved"]

    def confirm(self):
        self.api.call("sale.order", "action_confirm", ids=[self.order])
        self.picking = self.order_values()["picking_ids"][0]

    def ship(self, quantity):
        moves = self.api.read("stock.picking", self.picking, ["move_ids"])["move_ids"]
        self.api.call("stock.move", "write", ids=moves, vals={"quantity": quantity, "picked": True})
        # Skip only the interactive backorder prompt; normal sanity checks and stock actions run.
        return self.api.call("stock.picking", "button_validate", ids=[self.picking],
                             context={"skip_backorder": True})

    def cancel_backorder(self):
        records = self.api.search("stock.picking", [["backorder_id", "=", self.picking]], ["state"])
        assert len(records) == 1, "Expected one backorder for this single-line case"
        self.api.call("stock.picking", "action_cancel", ids=[records[0]["id"]])
        return records[0]["id"]

    def invoice_response(self):
        wizard = self.api.create("sale.advance.payment.inv", {
            "advance_payment_method": "delivered", "sale_order_ids": [(6, 0, [self.order])]})
        return self.api.send("sale.advance.payment.inv", "create_invoices", ids=[wizard])

    def invoice(self):
        response = self.invoice_response()
        assert response.status_code == 200, "Invoice creation failed"
        invoice = self.order_values()["invoice_ids"][0]
        self.api.call("account.move", "action_post", ids=[invoice])
        return invoice

    def return_goods(self, quantity):
        wizard = self.api.create("stock.return.picking", {"picking_id": self.picking})
        lines = self.api.read("stock.return.picking", wizard, ["product_return_moves"])["product_return_moves"]
        assert len(lines) == 1
        self.api.call("stock.return.picking.line", "write", ids=lines, vals={"quantity": quantity})
        action = self.api.call("stock.return.picking", "action_create_returns", ids=[wizard])
        picking = action["res_id"]
        moves = self.api.read("stock.picking", picking, ["move_ids"])["move_ids"]
        self.api.call("stock.move", "write", ids=moves, vals={"quantity": quantity, "picked": True})
        self.api.call("stock.picking", "button_validate", ids=[picking], context={"skip_backorder": True})
        return picking

    def credit(self, invoice, quantity):
        wizard = self.api.create("account.move.reversal", {
            "move_ids": [(6, 0, [invoice])], "journal_id": self.config["journal_id"],
            "company_id": self.config["company_id"], "reason": "QA partial return"})
        self.api.call("account.move.reversal", "reverse_moves", ids=[wizard])
        credit = self.api.read("account.move.reversal", wizard, ["new_move_ids"])["new_move_ids"][0]
        lines = self.api.read("account.move", credit, ["invoice_line_ids"])["invoice_line_ids"]
        assert len(lines) == 1
        self.api.call("account.move.line", "write", ids=lines, vals={"quantity": quantity})
        self.api.call("account.move", "action_post", ids=[credit])
        return credit
