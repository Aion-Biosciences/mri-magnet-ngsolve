"""Check the copied data against the preserved manifest without modifying experiments."""
from pathlib import Path
import argparse, hashlib, json, time

ROOT = Path(__file__).resolve().parents[1]

def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", action="store_true", help="Also read/hash all original files, including excluded caches/venv")
    args = parser.parse_args()
    t = time.perf_counter()
    projects = json.loads((ROOT / "catalog/experiments.json").read_text())
    failures, checked = [], 0
    for project in projects:
        rows = [json.loads(line) for line in (ROOT / "catalog/source_manifests" / (project["id"] + ".jsonl")).read_text().splitlines()]
        cases = [(ROOT / project["path"], [r for r in rows if r["copied"]])]
        if args.originals:
            cases.append((Path(project["source"]), rows))
        for folder, expected in cases:
            actual = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()}
            keys = {r["path"] for r in expected}
            for key in sorted(set(actual) ^ keys):
                failures.append({"folder": str(folder), "path": key, "error": "file set mismatch"})
            for row in expected:
                p = actual.get(row["path"])
                if p is None:
                    continue
                if p.stat().st_size != row["bytes"] or sha(p) != row["sha256"]:
                    failures.append({"folder": str(folder), "path": row["path"], "error": "content mismatch"})
                checked += 1
    result = {"passed": not failures, "files_checked": checked,
              "also_originals": args.originals, "wall_s": time.perf_counter()-t, "failures": failures}
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if not failures else 1)

if __name__ == "__main__":
    main()
