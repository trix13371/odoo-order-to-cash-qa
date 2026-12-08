"""JSON-2 client restricted to the disposable localhost QA lab."""
import json
from pathlib import Path
from urllib.parse import urlsplit

import requests

ROOT = Path(__file__).resolve().parents[1]


def lab_config():
    return json.loads((ROOT / ".auth/keys.json").read_text(encoding="utf-8"))


class RpcError(RuntimeError):
    def __init__(self, status, error):
        self.status = status
        self.kind = error.get("name", "Unknown API error")
        self.message = error.get("message", "")
        super().__init__(f"HTTP {status}: {self.kind}: {self.message}")


class Client:
    def __init__(self, key, base_url="http://127.0.0.1:8097"):
        parsed = urlsplit(base_url)
        if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost")
                or parsed.port != 8097 or parsed.path or parsed.query or parsed.fragment
                or parsed.username or parsed.password):
            raise ValueError("Only the dedicated localhost:8097 QA lab is allowed")
        self.url = base_url
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update({"Authorization": f"bearer {key}",
                                     "X-Odoo-Database": "odoo_qa", "User-Agent": "order-to-cash-qa"})

    def send(self, model, method, **params):
        if any(part in value for value in (model, method) for part in ("/", ":", "..")):
            raise ValueError("Expected model and method names")
        return self.session.post(f"{self.url}/json/2/{model}/{method}", json=params,
                                 timeout=45, allow_redirects=False)

    def call(self, model, method, **params):
        response = self.send(model, method, **params)
        if response.status_code != 200:
            raise RpcError(response.status_code, response.json())
        return response.json()

    def create(self, model, values, **params):
        return self.call(model, "create", vals_list=[values], **params)[0]

    def read(self, model, record_id, fields):
        return self.call(model, "read", ids=[record_id], fields=fields)[0]

    def search(self, model, domain, fields, **params):
        return self.call(model, "search_read", domain=domain, fields=fields, **params)

    def close(self):
        self.session.close()
