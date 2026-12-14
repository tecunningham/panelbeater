#!/usr/bin/env python3
"""Validate /datasets/<id>/ metadata & CSVs and generate datasets/manifest.json.

Stdlib-only; runs in <1s.
Usage:
    python3 scripts/validate.py           # validate and write datasets/manifest.json
    python3 scripts/validate.py --check   # validate only (exits non-zero on error or stale manifest)
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASETS_DIR = ROOT / "datasets"
MANIFEST_PATH = DATASETS_DIR / "manifest.json"

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

REQUIRED_STR_FIELDS = (
    "id",
    "title",
    "short_title",
    "metric",
    "unit",
    "cadence",
    "coverage",
    "as_of",
    "source_name",
    "source_url",
    "citation",
    "license",
    "method",
)

KNOWN_DASHBOARDS = {
    "benchmarks",
    "curve-bending",
    "labs",
    "financials",
    "econ-forecasts",
    "persuasion",
    "r-and-d",
    "scratch",
}


def validate_dataset(ds_dir: Path) -> tuple[dict | None, list[str]]:
    errors: list[str] = []
    ds_id = ds_dir.name
    if not ID_RE.match(ds_id):
        errors.append(f"{ds_id}: directory name must match ^[a-z0-9][a-z0-9-]*$")

    meta_path = ds_dir / "meta.json"
    if not meta_path.is_file():
        errors.append(f"{ds_id}: missing meta.json")
        return None, errors

    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"{ds_id}: invalid JSON in meta.json ({exc})")
        return None, errors

    if not isinstance(meta, dict):
        errors.append(f"{ds_id}: meta.json must be a JSON object")
        return None, errors

    for field in REQUIRED_STR_FIELDS:
        val = meta.get(field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"{ds_id}: missing or empty string field '{field}'")

    if meta.get("id") != ds_id:
        errors.append(f"{ds_id}: meta.json id '{meta.get('id')}' does not match directory name")

    as_of = meta.get("as_of", "")
    if isinstance(as_of, str) and as_of and not DATE_RE.match(as_of):
        errors.append(f"{ds_id}: as_of '{as_of}' must be YYYY-MM-DD")

    if not isinstance(meta.get("limitations"), list):
        errors.append(f"{ds_id}: 'limitations' must be a list of strings")

    desc = meta.get("description")
    if not isinstance(desc, list) or len(desc) < 2 or not all(isinstance(p, str) and p.strip() for p in desc):
        errors.append(f"{ds_id}: 'description' must be a list of at least 2 non-empty paragraphs")

    quotes = meta.get("source_quotes")
    if not isinstance(quotes, list) or not quotes:
        errors.append(f"{ds_id}: 'source_quotes' must be a non-empty list of verbatim quote objects")
    else:
        for idx, q in enumerate(quotes):
            if not isinstance(q, dict):
                errors.append(f"{ds_id}: source_quotes[{idx}] must be an object")
                continue
            for qfield in ("quote", "source", "location", "url"):
                if not isinstance(q.get(qfield), str) or not q[qfield].strip():
                    errors.append(f"{ds_id}: source_quotes[{idx}] missing or empty '{qfield}'")
            arch = q.get("archived_file")
            if arch:
                if not (ds_dir / arch).is_file():
                    errors.append(f"{ds_id}: source_quotes[{idx}] archived_file '{arch}' does not exist")

    dashboards = meta.get("dashboards")
    if not isinstance(dashboards, list) or not dashboards:
        errors.append(f"{ds_id}: 'dashboards' must be a non-empty list")
    else:
        for d in dashboards:
            if d not in KNOWN_DASHBOARDS:
                errors.append(f"{ds_id}: unknown dashboard '{d}' (known: {sorted(KNOWN_DASHBOARDS)})")

    files = meta.get("files")
    file_summaries = []
    if not isinstance(files, list) or not files:
        errors.append(f"{ds_id}: 'files' must be a non-empty list")
    else:
        for fobj in files:
            rel_path = fobj.get("path") if isinstance(fobj, dict) else None
            if not isinstance(rel_path, str) or not rel_path:
                errors.append(f"{ds_id}: file entry missing 'path'")
                continue
            fpath = ds_dir / rel_path
            if not fpath.is_file():
                errors.append(f"{ds_id}: referenced file '{rel_path}' does not exist")
                continue
            size_bytes = fpath.stat().st_size
            if size_bytes == 0:
                errors.append(f"{ds_id}: referenced file '{rel_path}' is empty")
                continue

            row_count = None
            actual_cols = None
            if fpath.suffix.lower() == ".csv":
                try:
                    with fpath.open("r", encoding="utf-8", newline="") as fh:
                        reader = csv.reader(fh)
                        header = next(reader, None)
                        if not header:
                            errors.append(f"{ds_id}/{rel_path}: missing CSV header")
                        else:
                            actual_cols = header
                            declared_cols = fobj.get("columns")
                            if isinstance(declared_cols, list) and declared_cols != header:
                                errors.append(
                                    f"{ds_id}/{rel_path}: columns {header} != declared {declared_cols}"
                                )
                            row_count = sum(1 for row in reader if any(cell.strip() for cell in row))
                except Exception as exc:
                    errors.append(f"{ds_id}/{rel_path}: CSV parse error ({exc})")

            file_summaries.append(
                {
                    "path": rel_path,
                    "role": fobj.get("role", "primary"),
                    "description": fobj.get("description", ""),
                    "columns": actual_cols or fobj.get("columns", []),
                    "rows": row_count,
                    "bytes": size_bytes,
                }
            )

    # Optional auditable pipeline & archived sources verification (fast: no SHA hashing here; audit.py checks hashes)
    pipeline = meta.get("pipeline")
    pipeline_summary = None
    if pipeline is not None:
        if not isinstance(pipeline, dict):
            errors.append(f"{ds_id}: 'pipeline' must be an object")
        else:
            bscript = pipeline.get("build_script")
            if bscript and not (ds_dir / bscript).is_file():
                errors.append(f"{ds_id}: declared build_script '{bscript}' does not exist")
            smanifest = pipeline.get("sources_manifest")
            archived_sources = []
            if smanifest:
                sm_path = ds_dir / smanifest
                if not sm_path.is_file():
                    errors.append(f"{ds_id}: declared sources_manifest '{smanifest}' does not exist")
                else:
                    try:
                        sm_obj = json.loads(sm_path.read_text(encoding="utf-8"))
                        for src in sm_obj.get("sources", []):
                            sf = ds_dir / "sources" / src["filename"]
                            if not sf.is_file():
                                errors.append(f"{ds_id}: archived source 'sources/{src['filename']}' missing")
                            elif sf.stat().st_size != src.get("bytes"):
                                errors.append(f"{ds_id}: archived source 'sources/{src['filename']}' size mismatch")
                            archived_sources.append(
                                {
                                    "filename": src["filename"],
                                    "url": src.get("url", ""),
                                    "retrieved_at": src.get("retrieved_at", ""),
                                    "bytes": src.get("bytes", 0),
                                    "sha256_short": str(src.get("sha256", ""))[:12],
                                    "content_type": src.get("content_type", ""),
                                }
                            )
                    except Exception as exc:
                        errors.append(f"{ds_id}: invalid sources_manifest ({exc})")
            audit_artifacts = pipeline.get("audit_artifacts") or []
            for art in audit_artifacts:
                if not (ds_dir / art).is_file():
                    errors.append(f"{ds_id}: declared audit artifact '{art}' does not exist")
            pipeline_summary = {
                "build_script": bscript or "",
                "sources_manifest": smanifest or "",
                "archived_sources": archived_sources,
                "audit_artifacts": audit_artifacts,
            }

    if errors:
        return None, errors

    entry = dict(meta)
    entry["files"] = file_summaries
    if pipeline_summary is not None:
        entry["pipeline"] = pipeline_summary
    return entry, []


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate panelbeater datasets and build manifest.")
    parser.add_argument("--check", action="store_true", help="Fail if manifest.json would change.")
    args = parser.parse_args()

    if not DATASETS_DIR.is_dir():
        print("ERROR: datasets/ directory not found", file=sys.stderr)
        return 1

    ds_dirs = sorted(p for p in DATASETS_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))
    all_errors: list[str] = []
    entries: list[dict] = []

    for ds_dir in ds_dirs:
        entry, errs = validate_dataset(ds_dir)
        if errs:
            all_errors.extend(errs)
        elif entry is not None:
            entries.append(entry)

    if all_errors:
        print(f"Dataset validation FAILED ({len(all_errors)} errors):", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    by_dashboard: dict[str, list[str]] = {}
    for entry in entries:
        for dash in entry["dashboards"]:
            by_dashboard.setdefault(dash, []).append(entry["id"])

    manifest = {
        "schema_version": 1,
        "dataset_count": len(entries),
        "by_dashboard": {k: sorted(v) for k, v in sorted(by_dashboard.items())},
        "datasets": entries,
    }
    rendered = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        if not MANIFEST_PATH.is_file() or MANIFEST_PATH.read_text(encoding="utf-8") != rendered:
            print("ERROR: datasets/manifest.json is out of date. Run: python3 scripts/validate.py", file=sys.stderr)
            return 1
        print(f"OK: {len(entries)} datasets valid; manifest.json up to date.")
        return 0

    MANIFEST_PATH.write_text(rendered, encoding="utf-8")
    print(f"OK: validated {len(entries)} datasets and wrote {MANIFEST_PATH.relative_to(ROOT)}")
    for e in entries:
        rows = ", ".join(f"{f['path']} ({f['rows']} rows)" for f in e["files"])
        print(f"  - {e['id']} [{', '.join(e['dashboards'])}]: {rows}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
