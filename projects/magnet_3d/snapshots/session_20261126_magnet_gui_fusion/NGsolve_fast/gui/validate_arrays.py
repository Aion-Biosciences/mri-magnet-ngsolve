"""Read-only migration audit. Geometry operations only; no mesh or FEM jobs."""
import hashlib
import json
import math
from pathlib import Path
import time

from magnet_gui.array_migration import initialize_recipe
from magnet_gui.schema import validate_project
from magnet_gui.server import App


def maximum_difference(before, after):
    """Compare represented shapes and magnetic vectors, independent of vertex order."""
    old = {b["id"]: b for b in before["bodies"]}
    new = {b["id"]: b for b in after["bodies"]}
    if old.keys() != new.keys():
        raise ValueError("Migration changed body IDs")
    shape_delta = vector_delta = 0.0
    for key, a in old.items():
        b = new[key]
        ga, gb = a["geometry"], b["geometry"]
        if ga == gb:
            pass
        elif ga["kind"] == gb["kind"] == "prism":
            av, bv = ga["vertices_mm"], gb["vertices_mm"]
            shape_delta = max(shape_delta, *(min(math.dist(p, q) for q in bv) for p in av),
                              *(min(math.dist(q, p) for p in av) for q in bv),
                              *(abs(x-y) for x, y in zip(ga["y_interval_mm"], gb["y_interval_mm"])))
        elif ga["kind"] == gb["kind"] == "cylinder":
            shape_delta = max(shape_delta, abs(ga["radius_mm"]-gb["radius_mm"]),
                              math.dist(ga["center_xz_mm"], gb["center_xz_mm"]),
                              *(abs(x-y) for x, y in zip(ga["y_interval_mm"], gb["y_interval_mm"])))
        else:
            raise ValueError("Migration changed unsupported geometry: " + key)
        if a["role"] == "magnet":
            vector_delta = max(vector_delta, math.dist(a["magnetization"]["Br_T"], b["magnetization"]["Br_T"]))
    return dict(max_shape_difference_mm=shape_delta, max_Br_difference_T=vector_delta)


def main():
    root = Path(__file__).resolve().parent.parent
    app = App(root)
    rows = []
    for case in app.repository.list_cases():
        project = app.repository.load_case(case["id"])
        path = root / project["source"]["case_path"]
        before = (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        started = time.monotonic()
        row = dict(id=case["id"])
        try:
            initialized = initialize_recipe(project)
            result = app.array_candidate(project, initialized["recipe"])
            candidate = result["project"]
            row.update(status="passed" if result["applicable"] else "not_applicable",
                       schema_errors=validate_project(candidate), summary=result["summary"],
                       geometry_status=result["validation"]["status"],
                       issues=result["validation"]["issues"], warnings=result["validation"]["warnings"],
                       envelope_status=(result.get("envelope") or {}).get("status"),
                       **maximum_difference(project, candidate))
            row["physics_preserved"] = all(project.get(k) == candidate.get(k)
                for k in ("roi", "objective", "materials", "numerics", "contacts", "constraints"))
        except (ValueError, KeyError, TypeError) as exc:
            row.update(status="unsupported", reason=str(exc))
        after = (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        row.update(source_unchanged=before == after, elapsed_s=time.monotonic()-started)
        rows.append(row)
        print(f"{case['id']}: {row['status']}", flush=True)
    result = dict(scope="inner-array recipe migration and CAD only", new_FEM_solves=0, new_meshes=0,
                  all_sources_unchanged=all(r["source_unchanged"] for r in rows), cases=rows)
    destination = root / "gui/validation/array_migration_audit.json"
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(str(destination))
    return 0 if all(r["status"] == "passed" and not r["schema_errors"] and r["physics_preserved"]
                    and r["max_shape_difference_mm"] < 1e-8 and r["max_Br_difference_T"] < 1e-10
                    for r in rows) and result["all_sources_unchanged"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
