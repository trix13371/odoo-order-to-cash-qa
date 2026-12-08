"""Publish reduced action/screenshot traces; raw auth, DOM, network and source stay local."""
import argparse
import json
from pathlib import Path
import shutil
import zipfile


def export_trace(source, target):
    # Allowlist event fields: no request bodies, cookies, input values, results or DOM.
    fields = {
        "context-options": {"type", "version", "origin", "browserName", "playwrightVersion",
                            "platform", "wallTime", "monotonicTime", "sdkLanguage", "title", "testIdAttributeName"},
        "before": {"type", "callId", "parentId", "pageId", "startTime", "class", "method", "apiName"},
        "after": {"type", "callId", "endTime"},
        "screencast-frame": {"type", "pageId", "sha1", "file", "width", "height", "timestamp", "frameSwapWallTime"},
    }
    with zipfile.ZipFile(source) as raw, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as public:
        images = set()
        for name in raw.namelist():
            if not name.endswith(".trace"):
                continue
            events = []
            for line in raw.read(name).splitlines():
                event = json.loads(line)
                kind = event.get("type")
                if kind not in fields:
                    continue
                clean = {k: v for k, v in event.items() if k in fields[kind]}
                if kind == "context-options":
                    clean["options"] = {"viewport": event.get("options", {}).get("viewport")}
                if kind == "before":
                    clean["params"] = {k: v for k, v in event.get("params", {}).items()
                                       if k in {"selector", "timeout", "state", "button"}}
                if kind == "after" and event.get("error"):
                    clean["error"] = {"name": "Error", "message": "Action/assertion failed; see the test report."}
                if kind == "screencast-frame":
                    image = event.get("file", event.get("sha1"))
                    if not isinstance(image, str):
                        raise ValueError("Unsupported screencast frame: expected file or sha1")
                    images.add(image)
                events.append(json.dumps(clean))
            public.writestr(name, "\n".join(events) + "\n")
        public.writestr("trace.network", b"")
        for name in images:
            if name in raw.namelist() and name.endswith((".jpeg", ".png")):
                public.writestr(name, raw.read(name))


def export_folder(source, target):
    target.mkdir(parents=True, exist_ok=True)
    files = []
    if source.exists():
        for path in source.rglob("*"):
            if not path.is_file() or path.name != "trace.zip" and path.suffix != ".png":
                continue
            destination = target / path.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if path.name == "trace.zip":
                export_trace(path, destination)
            else:
                shutil.copyfile(path, destination)
            files.append(str(destination.relative_to(target)).replace("\\", "/"))
    (target / "manifest.json").write_text(json.dumps({
        "kind": "reduced action/screenshot diagnostics", "network_dom_sources_exported": False,
        "files": files}, indent=2) + "\n", encoding="utf-8")
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    files = export_folder(args.source, args.output_dir)
    print(f"Exported {len(files)} reduced trace/screenshot files; raw diagnostics remain local.")
