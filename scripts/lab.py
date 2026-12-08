"""Manage only this repository's local Docker Compose lab."""
from pathlib import Path
from http.client import RemoteDisconnected
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def compose(*args, **kwargs):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, **kwargs)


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
        try:
            result = compose("run", "--rm", "-T", "odoo", "odoo", "shell", "-d", "odoo_qa", "--no-http",
                             input=(ROOT / "scripts/seed.py").read_bytes(), capture_output=True)
        except subprocess.CalledProcessError as error:
            # Never print stdout: it may contain private configuration. Odoo logs use stderr.
            sys.stderr.write(error.stderr.decode("utf-8", errors="replace"))
            raise SystemExit("Synthetic seed failed; private output withheld") from None
        configs = [line.removeprefix("QA_PRIVATE_CONFIG=") for line in result.stdout.decode("utf-8").splitlines()
                   if line.startswith("QA_PRIVATE_CONFIG=")]
        if len(configs) != 1:
            raise SystemExit("Expected one private configuration from the seed; output withheld")
        config_path = ROOT / ".auth/keys.json"
        config_path.write_text(json.dumps(json.loads(configs[0])), encoding="utf-8")
        config_path.chmod(0o600)
        print("Prepared synthetic roles and accounting; API keys saved privately by the host user.")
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
