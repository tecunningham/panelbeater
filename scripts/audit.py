#!/usr/bin/env python3
"""Two-stage async audit CLI for panelbeater datasets.

Stage 1 (Archive integrity & optional online check):
  - Offline: verifies every file in datasets/<id>/sources/ matches its SHA-256 & byte size in sources.json.
  - Online (--online): also fetches each original URL in sources.json and compares live SHA-256 vs local archive
    (reports MATCH, DRIFT, or UNAVAILABLE without overwriting local copies).

Stage 2 (Downstream pipeline verification):
  - Executes every datasets/<id>/build.py --out-dir <tmp> offline and asserts byte-for-byte identity
    with every committed CSV in datasets/<id>/.
  - Runs scripts/validate.py --check.

Usage:
    python3 scripts/audit.py                  # offline audit (zero network)
    python3 scripts/audit.py --online         # offline + live upstream URL comparison
    python3 scripts/audit.py --dataset capability-indices
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASETS_DIR = ROOT / "datasets"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_online_url(url: str, expected_sha256: str, timeout: int = 15) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "panelbeater-audit/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            body = resp.read()
            live_sha = sha256_bytes(body)
            state = "MATCH" if live_sha == expected_sha256 else "DRIFT"
            return {
                "status": state,
                "http_status": status,
                "live_bytes": len(body),
                "live_sha256": live_sha,
            }
    except urllib.error.HTTPError as exc:
        return {"status": "UNAVAILABLE", "http_status": exc.code, "error": str(exc)}
    except Exception as exc:
        return {"status": "UNAVAILABLE", "http_status": None, "error": str(exc)}


def audit_dataset(ds_dir: Path, online: bool = False) -> dict:
    ds_id = ds_dir.name
    report: dict = {
        "id": ds_id,
        "archive_ok": True,
        "pipeline_ok": True,
        "errors": [],
        "sources": [],
        "outputs": [],
    }

    meta_path = ds_dir / "meta.json"
    if not meta_path.is_file():
        report["archive_ok"] = False
        report["pipeline_ok"] = False
        report["errors"].append("Missing meta.json")
        return report
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    # Stage 1: Verify archived local originals against sources/sources.json
    sources_manifest = ds_dir / "sources/sources.json"
    if not sources_manifest.is_file():
        report["archive_ok"] = False
        report["errors"].append("Missing sources/sources.json")
    else:
        sdata = json.loads(sources_manifest.read_text(encoding="utf-8"))
        for src in sdata.get("sources", []):
            fname = src["filename"]
            fpath = ds_dir / "sources" / fname
            entry = {"filename": fname, "url": src["url"], "local_ok": True}
            if not fpath.is_file():
                entry["local_ok"] = False
                report["archive_ok"] = False
                report["errors"].append(f"Archived source missing: sources/{fname}")
            else:
                actual_sha = sha256_file(fpath)
                actual_bytes = fpath.stat().st_size
                if actual_sha != src.get("sha256") or actual_bytes != src.get("bytes"):
                    entry["local_ok"] = False
                    report["archive_ok"] = False
                    report["errors"].append(
                        f"Checksum mismatch for sources/{fname}: expected {src.get('sha256')[:12]} ({src.get('bytes')}B), "
                        f"got {actual_sha[:12]} ({actual_bytes}B)"
                    )
                if online and src.get("url"):
                    entry["online"] = check_online_url(src["url"], actual_sha)
            report["sources"].append(entry)

    # Stage 2: Run offline build.py into temp dir and verify exact byte-for-byte output match
    build_script = ds_dir / "build.py"
    if not build_script.is_file():
        report["pipeline_ok"] = False
        report["errors"].append("Missing build.py")
    else:
        with tempfile.TemporaryDirectory(prefix=f"pb-audit-{ds_id}-") as tmp:
            tmp_path = Path(tmp)
            proc = subprocess.run(
                [sys.executable, str(build_script), "--out-dir", str(tmp_path)],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                report["pipeline_ok"] = False
                report["errors"].append(f"build.py exited {proc.returncode}: {proc.stderr.strip() or proc.stdout.strip()}")
            else:
                for fobj in meta.get("files", []):
                    rel = fobj["path"]
                    committed = ds_dir / rel
                    rebuilt = tmp_path / rel
                    if not rebuilt.is_file():
                        report["pipeline_ok"] = False
                        report["errors"].append(f"build.py did not produce declared output '{rel}'")
                        report["outputs"].append({"path": rel, "match": False})
                    elif not committed.is_file():
                        report["pipeline_ok"] = False
                        report["errors"].append(f"Committed output '{rel}' missing")
                        report["outputs"].append({"path": rel, "match": False})
                    else:
                        c_sha = sha256_file(committed)
                        r_sha = sha256_file(rebuilt)
                        matched = c_sha == r_sha
                        if not matched:
                            report["pipeline_ok"] = False
                            report["errors"].append(
                                f"Output drift in '{rel}': committed {c_sha[:12]} != rebuilt {r_sha[:12]}"
                            )
                        report["outputs"].append({"path": rel, "match": matched, "sha256": c_sha})

    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit panelbeater datasets (archive hashes + deterministic offline rebuild).")
    ap.add_argument("--online", action="store_true", help="Also fetch live upstream URLs and check for drift.")
    ap.add_argument("--dataset", help="Audit only a single dataset ID.")
    ap.add_argument("--json", dest="json_out", type=Path, help="Optional path to write full JSON audit report.")
    args = ap.parse_args()

    if args.dataset:
        ds_dirs = [DATASETS_DIR / args.dataset]
        if not ds_dirs[0].is_dir():
            print(f"ERROR: dataset '{args.dataset}' not found", file=sys.stderr)
            return 1
    else:
        ds_dirs = sorted(p for p in DATASETS_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))

    # The rebuild needs a few third-party packages (see requirements.txt). Stop early with a
    # clear message instead of reporting a missing package as data drift.
    import importlib.util

    missing = [pkg for mod, pkg in (("pymupdf", "pymupdf"), ("PIL", "pillow"), ("numpy", "numpy"), ("xlrd", "xlrd"), ("openpyxl", "openpyxl"), ("pdfplumber", "pdfplumber"), ("yaml", "pyyaml")) if importlib.util.find_spec(mod) is None]
    if missing:
        print(
            f"ERROR: missing Python packages needed by build scripts: {', '.join(missing)}.\n"
            "       Install them with: pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 2

    # Run fast schema/manifest check first
    val = subprocess.run([sys.executable, str(ROOT / "scripts/validate.py"), "--check"], capture_output=True, text=True)
    validate_ok = val.returncode == 0

    results = [audit_dataset(d, online=args.online) for d in ds_dirs]
    any_fail = (not validate_ok) or any((not r["archive_ok"]) or (not r["pipeline_ok"]) for r in results)

    mode = "ONLINE + OFFLINE" if args.online else "OFFLINE"
    print(f"panelbeater audit ({mode}) — {len(results)} datasets")
    print(f"  validate.py --check: {'PASS' if validate_ok else 'FAIL'}")
    if not validate_ok:
        print(f"    {val.stderr.strip() or val.stdout.strip()}")

    for r in results:
        a_tag = "PASS" if r["archive_ok"] else "FAIL"
        p_tag = "PASS" if r["pipeline_ok"] else "FAIL"
        print(f"  [{r['id']}] archive={a_tag} ({len(r['sources'])} sources) | rebuild={p_tag} ({len(r['outputs'])} outputs)")
        for s in r["sources"]:
            if "online" in s:
                on = s["online"]
                print(f"      online {s['filename']}: {on['status']} (HTTP {on.get('http_status')})")
        for e in r["errors"]:
            print(f"      ERROR: {e}")

    if args.json_out:
        payload = {
            "audited_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mode": mode,
            "validate_ok": validate_ok,
            "datasets": results,
        }
        args.json_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    return 1 if any_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
