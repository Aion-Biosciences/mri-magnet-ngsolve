"""Read-only geometry/import audit of registered cases. Never runs a FEM solve."""
import hashlib
import json
from pathlib import Path
import time

from magnet_gui.repository import Repository
from magnet_gui.geometry import check_geometry
from magnet_gui.schema import validate_project


def main():
    root = Path(__file__).resolve().parent.parent
    repo = Repository(root)
    rows = []
    for case in repo.list_cases():
        project = repo.load_case(case["id"])
        path = root / project["source"]["case_path"]
        before = (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        start = time.monotonic()
        check = check_geometry(project, trusted_source=project)
        result = repo.results(case["id"])
        after = (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        row = dict(id=case["id"], schema_errors=validate_project(project), geometry_status=check["status"],
                   issues=check["issues"], warnings=check["warnings"], minimum_gap_mm=check["minimum_gap_mm"],
                   body_count=len(project["bodies"]), magnet_count=case["magnet_count"],
                   maps=len(result["maps"]), axis_samples=(result.get("axis") or {}).get("count", 0),
                   result_status=result["status"], source_unchanged=before == after,
                   elapsed_s=time.monotonic()-start)
        rows.append(row)
        print(case["id"], check["status"], flush=True)
    report = dict(scope="GUI stage 1-2 import and CAD only", new_FEM_solves=0, new_meshes=0,
                  all_source_files_unchanged=all(r["source_unchanged"] for r in rows),
                  all_schemas_valid=all(not r["schema_errors"] for r in rows), cases=rows)
    destination = root / "gui/validation/catalog_audit.json"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({"cases": len(rows), "geometry_passed": sum(r["geometry_status"] == "passed" for r in rows),
                      "sources_unchanged": report["all_source_files_unchanged"]}))


if __name__ == "__main__":
    main()
