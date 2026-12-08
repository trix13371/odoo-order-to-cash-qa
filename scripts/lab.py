"""Manage only this repository's local Docker Compose lab."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def compose(*args, **kwargs):
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, **kwargs)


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
    elif action == "up":
        compose("up", "-d")
    elif action == "stop":
        compose("stop")
    else:
        raise SystemExit("Use init, seed, up or stop")
