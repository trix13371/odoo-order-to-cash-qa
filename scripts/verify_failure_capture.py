"""Verify one expected offline failure really produces fresh browser diagnostics."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import xml.etree.ElementTree as ET
import zipfile

from export_browser_diagnostics import export_folder

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports/failure-probe")
    output = parser.parse_args().output_dir.resolve()
    run = output / ("run-" + uuid4().hex[:12])
    run.mkdir(parents=True)
    result = subprocess.run([
        sys.executable, "-m", "pytest", "-q", "diagnostics/probe_case.py", "--browser", "chromium",
        "--tracing", "retain-on-failure", "--screenshot", "only-on-failure",
        "--output", str(run / "browser"), "--junitxml", str(run / "junit.xml"),
        "--html", str(run / "report.html"), "--self-contained-html",
    ], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    (run / "pytest-output.txt").write_text(result.stdout + result.stderr, encoding="utf-8")
    assert result.returncode == 1, "Expected exactly pytest TESTS_FAILED, not startup/collection failure"
    junit = ET.parse(run / "junit.xml")
    assert len(junit.findall(".//testcase")) == len(junit.findall(".//failure")) == 1
    assert not junit.findall(".//error") and not junit.findall(".//skipped")
    assert "DIAGNOSTIC_EXPECTED_FAILURE" in junit.find(".//failure").text
    traces, screenshots = list(run.rglob("trace.zip")), list(run.rglob("*.png"))
    assert traces and screenshots, "The failed assertion must leave a trace AND screenshot"
    for path in traces:
        with zipfile.ZipFile(path) as trace:
            assert trace.testzip() is None
            assert any(name.endswith(".trace") for name in trace.namelist())
    assert all(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n") for p in screenshots)
    published = export_folder(run / "browser", run / "publishable")
    assert any(p.endswith("trace.zip") for p in published) and any(p.endswith(".png") for p in published)
    proof = {"kind": "offline expected-failure capture probe", "product_regression": False,
             "pytest_exit_code": result.returncode, "expected_failures": 1,
             "traces": [str((run / "publishable" / p).relative_to(output)).replace("\\", "/") for p in published if p.endswith("trace.zip")],
             "screenshots": [str((run / "publishable" / p).relative_to(output)).replace("\\", "/") for p in published if p.endswith(".png")],
             "raw_trace_published": False,
             "result": "capture_verified"}
    (output / "capture-proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print("Expected offline failure verified: fresh JUnit, HTML, valid trace ZIP and PNG captured.")


if __name__ == "__main__":
    main()
