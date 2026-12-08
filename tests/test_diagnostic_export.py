import json
import zipfile
import pytest

from scripts.export_browser_diagnostics import export_trace


@pytest.mark.parametrize("image_field", ["file", "sha1"])
def test_public_trace_excludes_auth_network_dom_sources_and_input_values(tmp_path, image_field):
    source, target = tmp_path / "raw.zip", tmp_path / "public.zip"
    secret = "PRIVATE_SYNTHETIC_MARKER"
    events = [
        {"type": "context-options", "version": 10, "browserName": "chromium",
         "options": {"viewport": {"width": 800, "height": 600}, "storageState": secret}},
        {"type": "before", "callId": "call@1", "class": "Frame", "method": "fill",
         "params": {"selector": "#password", "value": secret}},
        {"type": "after", "callId": "call@1", "result": secret,
         "error": {"message": secret, "name": "Error"}},
        {"type": "frame-snapshot", "snapshot": secret},
        {"type": "log", "message": secret},
        {"type": "screencast-frame", image_field: "screencast/frame.jpeg", "pageId": "page@1"},
    ]
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("trace.trace", "\n".join(json.dumps(e) for e in events))
        archive.writestr("trace.network", secret)
        archive.writestr("src/source.py", secret)
        archive.writestr("resources/private-response", secret)
        archive.writestr("screencast/frame.jpeg", b"public screenshot")
    export_trace(source, target)
    with zipfile.ZipFile(target) as archive:
        assert all(secret.encode() not in archive.read(n) for n in archive.namelist())
        assert "src/source.py" not in archive.namelist()
        assert "resources/private-response" not in archive.namelist()
        assert archive.read("trace.network") == b""
        exported = [json.loads(line) for line in archive.read("trace.trace").splitlines()]
        assert [e["type"] for e in exported] == ["context-options", "before", "after", "screencast-frame"]
        assert exported[1]["params"] == {"selector": "#password"}
        assert archive.read("screencast/frame.jpeg") == b"public screenshot"
