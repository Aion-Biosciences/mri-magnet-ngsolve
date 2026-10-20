"""Record lightweight checks and prepare a verified, local-only Git index."""
from pathlib import Path
from datetime import datetime, timezone
import ast, hashlib, json, re, shutil, subprocess, sys, time, xml.etree.ElementTree as ET

ROOT = Path(r"C:\dev\ngsolve-magnet-design")
MODEL = ROOT / "models/axisymmetric"
HIST = MODEL / "experiments/ngsolve_h18_roi50_flat_start_variance30"
RUN = MODEL / "runs/migration_smoke"
HERE = Path(__file__).resolve().parent

def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def command(args):
    p = subprocess.run(args, cwd=ROOT, capture_output=True)
    if p.returncode:
        raise RuntimeError(f"Command failed {args[:3]}: {p.stderr.decode(errors='replace')[:1000]}")
    return p.stdout

started = time.perf_counter()
smoke = load(RUN / "verification/repository_smoke.json")
assert smoke["success"] and not smoke["full_numeric_reproduction"]
suites = list(ET.parse(RUN / "verification/tests.xml").getroot().iter("testsuite"))
tests = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
assert tests == {"tests": 82, "failures": 0, "errors": 0, "skipped": 0}
syntax = []
for p in (ROOT / "tools").glob("*.py"):
    ast.parse(p.read_text(encoding="utf-8-sig"), filename=str(p))
    syntax.append(p.name)
for p in RUN.glob("*.py"):
    ast.parse(p.read_text(encoding="utf-8-sig"), filename=str(p))
summary = load(HIST / "study/final_summary.json")
assert summary["validation_passed"] and len(summary["checks"]) == 37 and all(v["passed"] for v in summary["checks"])
row = next(r for r in summary["comparison_same_D50_H18_ROI"] if r["case"] == "optimized" and r["material"] == "sensors2024")
assert abs(row["rms_ppm"] - 106.27618684082475) < 1e-12
meta = load(RUN / "repository_run.json")
assert all(hashlib.sha256((RUN / name).read_bytes()).hexdigest() == digest for name, digest in meta["copied_code_sha256"].items())
baseline = load(RUN / "baseline/previous_D45.json")
assert Path(baseline["source_project"]).is_relative_to(MODEL / "experiments")
protected = load(RUN / "verification/protected_sources_before.json")
assert all(Path(r["source"]).is_relative_to(MODEL / "experiments") for r in protected)
assert not (RUN / "study/stage1").exists()
assert not (RUN / "study/optimization").exists()

# Verify original and copied file contents after the final namespace and smoke test.
raw = command([sys.executable, "-B", str(ROOT / "tools/verify_repository.py"), "--originals"])
verified = json.loads(raw.decode("utf-8"))
assert verified["passed"]
write(ROOT / "catalog/final_content_verification.json", verified)
shutil.copy2(RUN / "verification/tests.xml", ROOT / "catalog/migration_smoke_tests.xml")
shutil.copy2(RUN / "verification/repository_smoke.json", ROOT / "catalog/migration_smoke.json")
shutil.copy2(RUN / "logs/repository_unit_tests.log", ROOT / "catalog/migration_smoke.log")
shutil.copy2(Path(__file__), ROOT / "tools/finalize_repository_executed.py")

checks = {
    "utc": datetime.now(timezone.utc).isoformat(),
    "migration": load(ROOT / "catalog/migration_verification.json"),
    "final_content_verification": verified,
    "new_run_smoke": smoke, "unit_tests": tests,
    "preserved_saved_numeric_checks": {"count": 37, "all_passed": True, "newly_executed": False,
        "optimized_primary_rms_ppm": row["rms_ppm"]},
    "run_code_hashes_match_template": True, "new_run_path_dependencies_inside_repo": True,
    "python_syntax_tools": syntax, "full_optimization_or_validation_reexecuted": False,
    "existing_runtime_modified": False, "new_models_implemented": False,
}
write(ROOT / "catalog/repository_checks.json", checks)

if (ROOT / ".git").exists():
    raise FileExistsError("Git already exists; inspect status before rerun")
command(["git", "init", "--initial-branch=main", str(ROOT)])
command(["git", "config", "--local", "core.autocrlf", "false"])
rows = [json.loads(line) for line in (ROOT / "catalog/files.jsonl").read_text().splitlines()]
selected = {ROOT / "models/axisymmetric/experiments" / r["experiment"] / r["path"] for r in rows if r["git_track"]}
for folder in ("tools", "docs", "catalog", "environment"):
    selected.update(p for p in (ROOT / folder).rglob("*") if p.is_file())
selected.update(ROOT / n for n in ("README.md", "AGENTS.md", ".gitignore", ".gitattributes"))
selected.update(ROOT / "models" / m / "README.md" for m in ("axisymmetric", "planar2d", "3d"))
# Reuse the migration scanner's definitions, without invoking its main function.
scope = {"__name__": "scanner", "__file__": str(HERE / "migrate_ngsolve_repository.py")}
exec(compile((HERE / "migrate_ngsolve_repository.py").read_text(encoding="utf-8"), "scanner", "exec"), scope)
alerts = []
for p in sorted(selected):
    text = p.read_text(encoding="utf-8", errors="replace")
    found = [key for key, pattern in scope["PATTERNS"].items() if pattern.search(text)]
    if found:
        alerts.append({"path": p.relative_to(ROOT).as_posix(), "categories": found})
if alerts:
    write(ROOT / "runtime/staging_scan_findings.json", alerts)
    raise RuntimeError("Potential secret in stage candidates; inspect filenames, never print values")
checks["staged_candidate_secret_scan"] = {"files": len(selected), "findings": []}
checks["candidate_bytes"] = sum(p.stat().st_size for p in selected)
checks["finalize_checks_wall_s"] = time.perf_counter()-started
write(ROOT / "catalog/repository_checks.json", checks)
paths = ROOT / "runtime/staging_paths.txt"
paths.parent.mkdir(exist_ok=True)
paths.write_bytes(b"\0".join(p.relative_to(ROOT).as_posix().encode() for p in sorted(selected)) + b"\0")
command(["git", "add", "--force", "--pathspec-from-file=" + str(paths), "--pathspec-file-nul"])
tracked = command(["git", "ls-files", "-z"]).decode("utf-8").split("\0")
assert set(filter(None, tracked)) == {p.relative_to(ROOT).as_posix() for p in selected}
# Check staged bytes against the original hashes (no CRLF conversions).
stage = command(["git", "ls-files", "--stage", "-z"]).decode("utf-8").split("\0")
oids = {entry.split("\t", 1)[1]: entry.split()[1] for entry in stage if entry}
object_format = command(["git", "rev-parse", "--show-object-format"]).decode().strip()
for r in rows:
    if not r["git_track"]:
        continue
    relative = "models/axisymmetric/experiments/" + r["experiment"] + "/" + r["path"]
    b = (ROOT / relative).read_bytes()
    git_hash = hashlib.new(object_format, b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()
    assert oids[relative] == git_hash
    assert hashlib.sha256(b).hexdigest() == r["sha256"]
assert command(["git", "remote", "-v"]) == b""
checks["staged_historical_blobs_match_original_bytes"] = True
checks["remote_configured"] = False
write(ROOT / "catalog/repository_checks.json", checks)
command(["git", "add", "catalog/repository_checks.json"])
print(json.dumps({"candidate_files": len(selected), "candidate_bytes": checks["candidate_bytes"],
    "tests": tests, "final_verification": verified,
    "git_staged_original_bytes_match": True, "remote": None}, indent=2))
print(command(["git", "diff", "--cached", "--shortstat"]).decode("utf-8"))
