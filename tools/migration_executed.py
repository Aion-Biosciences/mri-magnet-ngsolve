"""Copy an explicit inventoried set without altering originals; initialize no Git here."""
from pathlib import Path
from datetime import datetime, timezone
import os, json, hashlib, shutil, time, re, subprocess

HERE = Path(__file__).resolve().parent
TARGET = Path(r"C:\dev\ngsolve-magnet-design")
INVENTORY = json.loads((HERE / "ngsolve_repository_inventory.json").read_text())
EXCLUDED = {".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
TEXT_EXT = {".py", ".ps1", ".md", ".txt", ".json", ".jsonl", ".toml", ".yaml", ".yml",
            ".ini", ".cfg", ".csv", ".log", ".xml", ".fem", ".lua", ".cpp"}
LIMIT = 2 * 1024 * 1024
PATTERNS = {
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "github_token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"),
    "openai_token": re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{30,}"),
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "literal_bearer": re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~-]{24,}"),
    "signed_url": re.compile(r"(?i)[?&](?:X-Amz-Signature|X-Goog-Signature|sig)=[A-Za-z0-9%+/]{20,}"),
}

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def listing(root):
    return sorted(p for p in root.rglob("*") if p.is_file())

def main():
    started = time.perf_counter()
    if TARGET.exists():
        raise FileExistsError("Destination must be absent; inspect before any retry")
    assert TARGET.parent == Path(r"C:\dev")
    for item in INVENTORY:
        source = Path(item["source"])
        assert source.parent == TARGET.parent and source.name.startswith("ngsolve_")
        assert not item["git_root"] and not item["instructions_or_git"]
    TARGET.mkdir()
    for n in ("experiments", "runs", "tools", "docs", "catalog/source_manifests", "environment"):
        (TARGET / n).mkdir(parents=True)
    all_records = []
    projects = []
    alerts = []
    source_hashes = {}
    for item in INVENTORY:
        source = Path(item["source"])
        dest = TARGET / "experiments" / source.name
        dest.mkdir()
        rows = []
        for p in listing(source):
            rel = p.relative_to(source)
            if p.is_symlink():
                raise RuntimeError("Symlink requires explicit handling: " + str(p))
            stat = p.stat()
            digest = sha(p)
            excluded = any(v in EXCLUDED for v in rel.parts)
            row = {"path": rel.as_posix(), "bytes": stat.st_size, "sha256": digest,
                   "copied": not excluded, "git_track": False}
            if excluded:
                row["reason"] = "Environment/cache retained only in original; never relocated"
            else:
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, target)
                if sha(target) != digest or p.stat().st_mtime_ns != stat.st_mtime_ns or p.stat().st_size != stat.st_size:
                    raise RuntimeError("Copy/source changed: " + str(p))
                text_candidate = (p.suffix.lower() in TEXT_EXT or p.name == ".gitignore") and stat.st_size <= LIMIT
                if text_candidate:
                    text = p.read_text(encoding="utf-8", errors="replace")
                    found = [key for key, pattern in PATTERNS.items() if pattern.search(text)]
                    if found:
                        alerts.append({"path": str(target.relative_to(TARGET)).replace("\\", "/"), "categories": found})
                    row["git_track"] = not found
                row["reason"] = "Source/conditions/small evidence" if row["git_track"] else "Local large/binary payload; tracked by hash manifest"
                all_records.append({"experiment": source.name, **row})
            rows.append(row)
        source_hashes[source.name] = {r["path"]: r["sha256"] for r in rows}
        manifest = TARGET / "catalog/source_manifests" / (source.name + ".jsonl")
        manifest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        copied = [r for r in rows if r["copied"]]
        tracked = [r for r in copied if r["git_track"]]
        record = {
            "id": source.name, "source": str(source), "path": "experiments/" + source.name,
            "source_files": len(rows), "copied_files": len(copied), "copied_bytes": sum(r["bytes"] for r in copied),
            "excluded_files": len(rows) - len(copied), "git_tracked_files": len(tracked),
            "git_tracked_bytes": sum(r["bytes"] for r in tracked), "preexisting_git_history": False,
            "readmes": [p.name for p in dest.glob("README*")],
            "reproduction_entrypoints": [p.name for p in dest.glob("reproduce*")],
            "condition_files": [p.relative_to(dest).as_posix() for p in dest.rglob("*condition*.json")],
            "reports": [p.relative_to(dest).as_posix() for p in dest.rglob("*.html")],
        }
        projects.append(record)
        print("COPIED", source.name, len(copied), record["copied_bytes"], flush=True)
    copy_elapsed = time.perf_counter() - started
    # Re-hash every original, including excluded environment/cache, after all copies.
    verified = []
    for item in INVENTORY:
        source = Path(item["source"])
        now = {p.relative_to(source).as_posix(): sha(p) for p in listing(source)}
        assert now == source_hashes[source.name], "Original content/file set changed: " + source.name
        dest = TARGET / "experiments" / source.name
        expected = {r["path"]: r["sha256"] for r in all_records if r["experiment"] == source.name}
        actual = {p.relative_to(dest).as_posix(): sha(p) for p in listing(dest)}
        assert expected == actual, "Destination differs: " + source.name
        verified.append({"project": source.name, "source_file_count": len(now), "copied_file_count": len(actual),
                         "source_all_hashes_unchanged": True, "destination_all_hashes_equal": True})
    write(TARGET / "catalog/experiments.json", projects)
    (TARGET / "catalog/files.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in all_records), encoding="utf-8")
    write(TARGET / "catalog/tracking_policy.json", {
        "max_tracked_file_bytes": LIMIT, "text_extensions": sorted(TEXT_EXT),
        "excluded_from_copy": sorted(EXCLUDED), "binary_and_large_data": "Stored locally in experiments, excluded from Git by exact path; hashes in catalog/files.jsonl",
        "old_folders_deleted": False, "history_found": False,
    })
    write(TARGET / "catalog/secret_scan.json", {"method": list(PATTERNS), "scope": "All candidate small text files prior to staging",
        "findings": alerts, "note": "Pattern scan, not proof of absence; matched files are excluded from tracking."})
    ignore = [
        "# Local environments, caches and disposable runtime artifacts",
        ".venv/", "__pycache__/", ".pytest_cache/", "*.py[cod]", ".env", ".env.*", "*.key", "*.pem",
        "/runtime/", "/runs/**/results/", "/runs/**/logs/", "/runs/**/deliverables/*.png",
        "/runs/**/deliverables/*.html", "/runs/**/study/stage*/", "/runs/**/study/optimization/",
        "# Historical payloads remain local and are indexed by catalog/files.jsonl",
    ]
    for row in all_records:
        if not row["git_track"]:
            ignore.append("/experiments/" + row["experiment"] + "/" + row["path"])
    (TARGET / ".gitignore").write_text("\n".join(ignore) + "\n", encoding="utf-8")
    (TARGET / ".gitattributes").write_text("* -text\n", encoding="utf-8")
    # Preserve exact bytes instead of Git autocrlf conversions.
    core_names = ["axisym.py", "shape_adjoint.py", "shape_safety.py", "material_law.py",
                  "optimization_run.py", "optimize_small.py", "radial_regularization.py"]
    groups = {}
    for name in core_names:
        groups[name] = {}
        for row in all_records:
            if row["path"] == name:
                groups[name].setdefault(row["sha256"], []).append(row["experiment"])
    write(TARGET / "catalog/shared_components.json", groups)
    shutil.copy2(HERE / "analyze_d50_timing.py", TARGET / "tools/analyze_d50_timing.py")
    shutil.copy2(Path(__file__), TARGET / "tools/migration_executed.py")
    shutil.copy2(HERE / "ngsolve_repository_inventory.json", TARGET / "catalog/pre_migration_inventory.json")
    shutil.copytree(HERE / "d50_timing_analysis", TARGET / "docs/d50_timing")
    shutil.copy2(TARGET / "experiments/ngsolve_h18_roi50_flat_start_variance30/requirements-lock.txt",
                 TARGET / "environment/requirements-lock.txt")
    write(TARGET / "catalog/migration_verification.json", {
        "utc": datetime.now(timezone.utc).isoformat(), "destination": str(TARGET),
        "projects": verified, "copied_files": len(all_records), "copied_bytes": sum(r["bytes"] for r in all_records),
        "source_files_verified": sum(r["source_file_count"] for r in verified),
        "copy_hash_seconds": copy_elapsed, "total_copy_and_final_hash_seconds": time.perf_counter() - started,
        "all_source_content_and_file_sets_unchanged": True, "all_copied_sha256_equal": True,
        "deletions": 0, "remote_actions": 0, "solvers_started": 0,
    })
    print("VERIFIED", json.dumps({"projects": len(projects), "copied_files": len(all_records),
        "copied_bytes": sum(r["bytes"] for r in all_records), "secret_pattern_findings": len(alerts),
        "elapsed_s": time.perf_counter() - started}), flush=True)

if __name__ == "__main__":
    main()
