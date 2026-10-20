"""Read saved timing only. Never import or run a solver."""
import json, csv, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPO / "models/axisymmetric/experiments/ngsolve_h18_roi50_flat_start_variance30"
if not DEFAULT_SOURCE.is_dir():
    DEFAULT_SOURCE = Path(r"C:\dev\ngsolve_h18_roi50_flat_start_variance30")
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
DEFAULT_OUT = REPO / "runtime/timing_recheck" if (REPO / "catalog").is_dir() else Path(__file__).parent / "d50_timing_analysis"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
OUT.mkdir(parents=True, exist_ok=True)
load = lambda p: json.loads(p.read_text(encoding="utf-8-sig"))
s = load(ROOT / "study/final_summary.json")
optimization = load(ROOT / "study/optimization/result.json")
jobs = []
for j in s["independent_jobs"]:
    r = j["result"]
    reused = bool(j.get("reused_previous_study") or r.get("reused_field_solution"))
    row = {k: j[k] for k in ("case", "material", "name", "tag")}
    row.update(reused=reused, current_wall_s=r["current_reuse_wall_s"] if reused else r["times_s"]["wall"],
               historical_wall_s=r["times_s"]["wall"] if reused else None,
               ne=r["ne"], ndof=r["ndof"], order=r["order"], h=r["h_factor"], L_m=r["L_m"],
               tol=r["tol"], nonlinear_iterations=len(r["nonlinear"]),
               source_tag=r.get("source_tag"), source_project=r.get("source_project"))
    for key in ("mesh", "nonlinear", "sampling"):
        row[key + "_s"] = None if reused else r["times_s"][key]
    jobs.append(row)
common = []
for item in s["common_precision"]:
    r = item["result"]
    common.append({
        "case": r["case"], "material": r["material"], "tag": r["tag"],
        "wall_s": r["wall_s"], "seed_s": r["seed_metrics"]["solve_s"],
        "final_s": r["model_metrics"]["solve_s"],
        "setup_s_shared": r["setup_s"], "seed_setup_s_shared": r["seed_setup_s"],
        "ndof": r["ndof"], "ne": r["ne"],
        "seed_residual_evaluations": len(r["seed_metrics"]["iterations"]),
        "final_residual_evaluations": len(r["model_metrics"]["iterations"]),
    })
new = [r for r in jobs if not r["reused"]]
reused = [r for r in jobs if r["reused"]]
supp = [r for r in new if r["name"] == "sensitivity_tight"]
main = [r for r in new if r not in supp]
unique_setup = {}
for row in common:
    unique_setup.setdefault(row["material"], row["setup_s_shared"] + row["seed_setup_s_shared"])
generation = load(ROOT / "results/common_precision_reference_L9p6/generation.json")["wall_s"]
totals = {
    "validation_total_s": s["timing_s"]["validation_current_run"],
    "common_six_wall_s": sum(r["wall_s"] for r in common),
    "common_seed_s": sum(r["seed_s"] for r in common),
    "common_final_s": sum(r["final_s"] for r in common),
    "common_shared_setup_s": sum(unique_setup.values()),
    "reference_mesh_generation_s": generation,
    "independent_main_11_s": sum(r["current_wall_s"] for r in main),
    "independent_supplement_3_s": sum(r["current_wall_s"] for r in supp),
    "independent_new_14_s": sum(r["current_wall_s"] for r in new),
    "independent_new_nonlinear_s": sum(r["nonlinear_s"] for r in new),
    "independent_new_mesh_s": sum(r["mesh_s"] for r in new),
    "independent_new_sampling_s": sum(r["sampling_s"] for r in new),
    "reused_26_current_s": sum(r["current_wall_s"] for r in reused),
    "reused_26_historical_s_NOT_CURRENT": sum(r["historical_wall_s"] for r in reused),
    "final_gradient_s": s["final_gradient_validation"]["wall_s"],
    "supplement_wrapper_s": s["timing_s"]["additional_material_tolerance_validation"],
}
# Inclusive wrappers must never be added a second time.
components = {k: totals[k] for k in (
    "common_six_wall_s", "common_shared_setup_s", "reference_mesh_generation_s",
    "independent_new_14_s", "reused_26_current_s", "final_gradient_s"
)}
totals["other_unallocated_s"] = totals["validation_total_s"] - sum(components.values())
out = {"source": str(ROOT), "source_timing": s["timing_s"], "totals": totals,
       "partition": components | {"other_unallocated_s": totals["other_unallocated_s"]},
       "independent_jobs": jobs, "common_jobs": common,
       "cautions": [
           "Common setup is one final-order and one seed-order model per material, shared across three shapes.",
           "Independent new wall excludes some wrapper work (field NPZ, JSON etc) after axisym.solve returns.",
           "Residual category is arithmetic remainder, not an instrumented I/O timer.",
           "Historical times in reused result files are not current execution time.",
           "Main validation summary timer stops just before final summary/attempt metadata writes.",
       ]}
out["optimization_breakdown"] = {
    "callback_iterations": len(optimization["history"]),
    "forward_evaluations": len(optimization["calls"]),
    "forward_total_s": sum(r["solve_s"] for r in optimization["calls"]),
    "gradient_evaluations": len(optimization["gradient_calls"]),
    "gradient_total_s": sum(r["time_s"] for r in optimization["gradient_calls"]),
    "setup_s": optimization["setup_s"],
    "total_s": optimization["wall_s"],
}
o = out["optimization_breakdown"]
o["other_s"] = o["total_s"] - o["forward_total_s"] - o["gradient_total_s"] - o["setup_s"]
(OUT / "timing_analysis.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
for name, rows in [("independent_jobs", jobs), ("common_jobs", common)]:
    with (OUT / (name + ".csv")).open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
print(json.dumps(totals, indent=2))
print("NEW", [(r["tag"], r["current_wall_s"], r["ndof"]) for r in new])
