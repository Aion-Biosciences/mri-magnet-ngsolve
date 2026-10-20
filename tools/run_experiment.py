"""Run a prepared repository experiment; smoke is the default, full is explicit."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, json, os, re, subprocess, sys, time

ROOT = Path(__file__).resolve().parents[1]
TESTS = ["test_d50_h18.py", "test_t8_parameterization.py", "test_material_law.py",
         "test_radial_regularization.py", "test_optimization_stop.py"]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--phase", choices=["smoke", "full"], default="smoke")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", args.name):
        raise ValueError("Invalid run name")
    dest = ROOT / "models/axisymmetric/runs" / args.name
    if not (dest / "repository_run.json").is_file():
        raise ValueError("Prepare the run with create_experiment.py first")
    env = dict(os.environ)
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               NUMEXPR_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1", MPLBACKEND="Agg")
    flags = subprocess.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 0
    test_args = ["-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS,
                 "--junitxml=verification/tests.xml"]
    sequence = [("unit_tests", test_args)]
    if args.phase == "full":
        if (dest / "study/stage1").exists():
            raise FileExistsError("Optimization already started; preserve it and diagnose before resuming")
        sequence = [("preflight", ["preflight_d50_h18.py"]), *sequence,
                    ("optimization", ["resource_driver.py"]),
                    ("validation", ["validate_d50_h18.py"]),
                    ("material_tolerance", ["supplement_d50_tolerance.py"]),
                    ("final_checks", ["finalize_d50_h18.py"]),
                    ("report", ["report_d50_h18.py"])]
    started = time.perf_counter()
    record = {"phase": args.phase, "utc": datetime.now(timezone.utc).isoformat(),
              "python": sys.executable, "steps": [], "full_numeric_reproduction": False}
    try:
        for label, argv in sequence:
            t = time.perf_counter()
            log = dest / "logs" / ("repository_" + label + ".log")
            print("RUN", label, flush=True)
            with log.open("w", encoding="utf-8") as f:
                proc = subprocess.run([sys.executable, "-B", *argv], cwd=dest, env=env,
                                      creationflags=flags, stdout=f, stderr=subprocess.STDOUT)
            record["steps"].append({"step": label, "wall_s": time.perf_counter()-t,
                                    "returncode": proc.returncode, "log": str(log.relative_to(dest))})
            if proc.returncode:
                raise RuntimeError("Failed step; see " + str(log))
        record["success"] = True
        record["full_numeric_reproduction"] = args.phase == "full"
        if args.phase == "full":
            record["remaining_delivery"] = "Inspect actual image pixels before any Library save. No automatic upload."
    finally:
        record["wall_s"] = time.perf_counter()-started
        (dest / "verification" / ("repository_" + args.phase + ".json")).write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))

if __name__ == "__main__":
    main()
