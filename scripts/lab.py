"""Manage only this repository's local Docker Compose lab."""
from pathlib import Path
from http.client import RemoteDisconnected
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def compose(*args, **kwargs):
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, **kwargs)


def wait_for_app():
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8097/web/login?db=odoo_qa", timeout=3) as response:
                if response.status == 200:
                    print("Odoo QA login is ready on localhost:8097")
                    return
        except (urllib.error.URLError, TimeoutError, RemoteDisconnected):
            pass
        time.sleep(1)
    raise RuntimeError("The local Odoo QA service did not become ready in 90 seconds")


if __name__ == "__main__":
    action = sys.argv[1]
    (ROOT / ".auth").mkdir(exist_ok=True)
    if action == "init":
        compose("up", "-d", "--wait", "db")
        compose("run", "--rm", "-T", "odoo", "odoo", "-d", "odoo_qa", "-i", "sale_stock,account",
                "--without-demo=all", "--stop-after-init")
    elif action == "seed":
        compose("run", "--rm", "-T", "odoo", "odoo", "shell", "-d", "odoo_qa", "--no-http",
                input=(ROOT / "scripts/seed.py").read_bytes())
        # A separate shell process changes groups; recreate web workers to clear ACL caches.
        compose("up", "-d", "--force-recreate", "odoo")
        wait_for_app()
    elif action == "up":
        compose("up", "-d")
        wait_for_app()
    elif action == "stop":
        compose("stop")
    else:
        raise SystemExit("Use init, seed, up or stop")
