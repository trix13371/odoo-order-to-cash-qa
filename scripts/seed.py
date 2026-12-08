"""Run inside `odoo shell`; only prepare the dedicated synthetic QA database."""
import json
from datetime import datetime, timedelta
from pathlib import Path

assert env.cr.dbname == "odoo_qa"
company = env.company
company.write({"name": "QA Wholesale Lab", "country_id": env.ref("base.us").id,
               "currency_id": env.ref("base.USD").id})
admin = env.ref("base.user_admin")
admin.write({"login": "admin", "password": "Local_qa_admin_123!"})


def ensure(model, domain, values):
    record = env[model].search(domain, limit=1)
    return record or env[model].create(values)


accounts = {}
for key, code, name, kind in (
    ("income", "QA4000", "QA Product Revenue", "income"),
    ("receivable", "QA1100", "QA Trade Receivable", "asset_receivable"),
    ("payable", "QA2100", "QA Trade Payable", "liability_payable"),
):
    accounts[key] = ensure("account.account", [("code", "=", code)], {
        "code": code, "name": name, "account_type": kind,
        "company_ids": [(6, 0, [company.id])], "reconcile": key != "income",
    })
journal = ensure("account.journal", [("code", "=", "QAS")], {
    "name": "QA Customer Invoices", "code": "QAS", "type": "sale",
    "company_id": company.id, "default_account_id": accounts["income"].id,
})
partner = ensure("res.partner", [("name", "=", "QA Synthetic Customer")], {
    "name": "QA Synthetic Customer", "customer_rank": 1,
    "country_id": env.ref("base.us").id,
})
partner.write({"property_account_receivable_id": accounts["receivable"].id,
               "property_account_payable_id": accounts["payable"].id})

roles = {
    "operator": ["sales_team.group_sale_manager", "stock.group_stock_manager", "account.group_account_manager", "product.group_product_manager"],
    "sales": ["sales_team.group_sale_salesman"],
    "warehouse": ["stock.group_stock_user"],
    "accountant": ["account.group_account_invoice"],
}
keys = {}
user_ids = {}
for name, groups in roles.items():
    login = f"qa_{name}"
    user = ensure("res.users", [("login", "=", login)], {
        "name": f"QA {name.title()}", "login": login,
        "password": "Local_qa_user_123!", "company_id": company.id,
        "company_ids": [(6, 0, [company.id])],
        "group_ids": [(6, 0, [env.ref("base.group_user").id] + [env.ref(g).id for g in groups])],
    })
    user.write({"group_ids": [(6, 0, [env.ref("base.group_user").id] + [env.ref(g).id for g in groups])]})
    user_ids[name] = user.id
    env["res.users.apikeys"].sudo().search([
        ("user_id", "=", user.id), ("name", "=", "QA local lab")]).unlink()
    keys[name] = env["res.users.apikeys"].with_user(user)._generate(
        "rpc", "QA local lab", datetime.now() + timedelta(days=1))

# This role has no write grants. The SQL test client also opens read-only transactions.
env.cr.execute("SELECT 1 FROM pg_roles WHERE rolname = 'qa_reader'")
if not env.cr.fetchone():
    env.cr.execute("CREATE ROLE qa_reader LOGIN PASSWORD 'local_qa_readonly_only'")
env.cr.execute("GRANT CONNECT ON DATABASE odoo_qa TO qa_reader")
env.cr.execute("GRANT USAGE ON SCHEMA public TO qa_reader")
env.cr.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO qa_reader")
env.cr.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO qa_reader")
env.cr.commit()
config = {"keys": keys, "user_ids": user_ids, "partner_id": partner.id, "journal_id": journal.id,
          "income_account_id": accounts["income"].id, "company_id": company.id,
          "stock_location_id": env.ref("stock.stock_location_stock").id}
Path("/mnt/qa-private/keys.json").write_text(json.dumps(config), encoding="utf-8")
print("Prepared QA company, accounting, four synthetic users and read-only SQL role. Keys saved privately.")
