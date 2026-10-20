"""Prepare an isolated D50/H18 run using only this repository's frozen inputs."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, re, shutil, time

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models/axisymmetric"
TEMPLATE = "ngsolve_h18_roi50_flat_start_variance30"
CASE = "D100_H18_T8_ROI50_flat"

def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def write(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def create(name):
    start = time.perf_counter()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", name):
        raise ValueError("Use a simple lowercase run name")
    if name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *("COM"+str(i) for i in range(1,10)), *("LPT"+str(i) for i in range(1,10))}:
        raise ValueError("Reserved Windows name")
    source = MODEL / "experiments" / TEMPLATE
    dest = MODEL / "runs" / name
    if dest.exists():
        raise FileExistsError("Choose a new run name; existing runs are never overwritten")
    assert dest.resolve().parent == (MODEL / "runs").resolve()
    original_protected = json.loads((source / "verification/protected_sources_before.json").read_text())
    # Build the current preservation inventory from verified repository copies,
    # without reading the old C:\dev project locations.
    protected = []
    for old in original_protected:
        project = Path(old["source"]).name
        copied = MODEL / "experiments" / project
        manifest = ROOT / "catalog/source_manifests" / (project + ".jsonl")
        rows = [json.loads(line) for line in manifest.read_text().splitlines()]
        files = {}
        for row in rows:
            if row["copied"]:
                path = copied / row["path"]
                actual = sha(path)
                if actual != row["sha256"]:
                    raise RuntimeError("Frozen input changed: " + str(path))
                files[str(Path(row["path"]))] = actual
        actual_files = {str(p.relative_to(copied)) for p in copied.rglob("*") if p.is_file()}
        if actual_files != set(files):
            raise RuntimeError("Frozen input file set changed: " + str(copied))
        protected.append({"source": str(copied), "files": files})
    dest.mkdir(parents=True)
    omitted = {"prepare_d50_h18_project.py", "pipeline_d50_h18.py", "reproduce_d50_h18.py"}
    copied_code = {}
    for p in source.glob("*.py"):
        if p.name not in omitted:
            shutil.copy2(p, dest / p.name)
            copied_code[p.name] = sha(p)
    for n in [
        "requirements-lock.txt", "README_D50_ja.txt",
        "deliverables/SHAPE_GRADIENT_NEXT_STAGE.json",
        "deliverables/NEXT_STAGE_GRADIENT_PLAN.json",
        "deliverables/00_d50_h18_conditions.png",
        "study/conditions.json", "study/numerical_settings.json",
        "verification/conditions_visual_qa.json",
    ]:
        target = dest / n
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / n, target)
    for n in ["inputs/" + CASE, "calibration", "baseline", "sources", "adjoint"]:
        shutil.copytree(source / n, dest / n)
    for n in ("results", "logs"):
        (dest / n).mkdir()
    for ref in (source / "results").glob("common_precision_reference_L*"):
        shutil.copytree(ref, dest / "results" / ref.name)
    baseline_path = dest / "baseline/previous_D45.json"
    baseline = json.loads(baseline_path.read_text())
    historical_source = baseline["source_project"]
    baseline["source_project"] = str(MODEL / "experiments" / Path(historical_source).name)
    baseline["historical_source_project"] = historical_source
    write(baseline_path, baseline)
    write(dest / "verification/protected_sources_before.json", protected)
    write(dest / "verification/preparation.json", {
        "wall_s": time.perf_counter()-start, "source": str(source), "new_directory": str(dest),
        "measured_scope": "Preparation, hashes and copies only; no solver execution.",
        "protected_source_counts": [len(p["files"]) for p in protected],
    })
    write(dest / "repository_run.json", {
        "created_utc": datetime.now(timezone.utc).isoformat(), "name": name,
        "model": "axisymmetric", "template": TEMPLATE, "physics_changed": False, "copied_code_sha256": copied_code,
        "rebound_paths": ["baseline/previous_D45.json:source_project", "verification/protected_sources_before.json"],
        "omitted_historical_orchestrators": sorted(omitted),
        "executed": False,
        "note": "All physical conditions, sampling, B-H, kernels and validation gates are unchanged. Edit conditions only in a separately reviewed new study.",
    })
    return dest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    print(create(args.name))

if __name__ == "__main__":
    main()
