"""Finalize model namespaces within the new repository only."""
from pathlib import Path
from datetime import datetime, timezone
import json, shutil

ROOT = Path(r"C:\dev\ngsolve-magnet-design").resolve()
MODEL = ROOT / "models/axisymmetric"
assert ROOT == Path(r"C:\dev\ngsolve-magnet-design")
assert (ROOT / "catalog/migration_verification.json").is_file()
MODEL.mkdir(parents=True, exist_ok=True)
for name in ("experiments", "runs"):
    source = (ROOT / name).resolve()
    dest = (MODEL / name).resolve()
    # Both resolved paths must be inside the explicitly authorized new repository.
    assert source.is_relative_to(ROOT) and dest.is_relative_to(ROOT)
    if not source.is_dir() or dest.exists():
        raise RuntimeError("Inspect layout before retry: " + name)
    shutil.move(str(source), str(dest))

records = []
for manifest in sorted((ROOT / "catalog/source_manifests").glob("*.jsonl")):
    rows = [json.loads(line) for line in manifest.read_text().splitlines()]
    for row in rows:
        if row["copied"]:
            suffix = Path(row["path"]).suffix.lower()
            if row["git_track"] and suffix in {".csv", ".txt"} and row["bytes"] > 65536:
                row["git_track"] = False
                row["reason"] = "Dense numerical text over 64 KiB; local payload with hash manifest"
            records.append({"experiment": manifest.stem, **row})
    manifest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
(ROOT / "catalog/files.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
projects = json.loads((ROOT / "catalog/experiments.json").read_text())
for project in projects:
    project["model"] = "axisymmetric"
    project["path"] = "models/axisymmetric/experiments/" + project["id"]
    selected = [r for r in records if r["experiment"] == project["id"] and r["git_track"]]
    project["git_tracked_files"] = len(selected)
    project["git_tracked_bytes"] = sum(r["bytes"] for r in selected)
(ROOT / "catalog/experiments.json").write_text(json.dumps(projects, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
policy_path = ROOT / "catalog/tracking_policy.json"
policy = json.loads(policy_path.read_text())
policy.update(dense_csv_txt_threshold_bytes=65536, model="axisymmetric",
              binary_and_large_data="Stored under models/axisymmetric/experiments; excluded by exact path; hashes in catalog/files.jsonl")
policy_path.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
ignore = [
    ".venv/", "__pycache__/", ".pytest_cache/", "*.py[cod]", ".env", ".env.*", "*.key", "*.pem", "/runtime/",
    "/models/*/runs/**/results/", "/models/*/runs/**/logs/", "/models/*/runs/**/deliverables/*.png",
    "/models/*/runs/**/deliverables/*.html", "/models/*/runs/**/study/stage*/", "/models/*/runs/**/study/optimization/",
    "/models/axisymmetric/runs/migration_smoke/",
    "# Frozen historical binary/large/dense payloads: tracked by catalog/files.jsonl",
]
ignore += ["/models/axisymmetric/experiments/" + r["experiment"] + "/" + r["path"] for r in records if not r["git_track"]]
(ROOT / ".gitignore").write_text("\n".join(ignore) + "\n", encoding="utf-8")
display = "NGsolve軸対象磁極最適化プロジェクト"
(MODEL / "README.md").write_text(f"""# {display}

ユーザー指定の表示名です。物理的には軸対称（r-z）の永久磁石・磁極モデルです。

`experiments/` に既存14実験のコード、条件、材料、結果、図をそのまま保管し、`runs/` に今後の実験を作成します。磁石径・ROI・H・正則化などの条件違いはこのプロジェクト内で扱います。

- [実験索引](../../docs/EXPERIMENTS.md)
- [D50/H18の時間内訳](../../docs/D50_TIMING.md)
- [新規実験と再現](../../docs/REPRODUCTION.md)

新しい平面2Dモデルと3Dモデルは、それぞれ `../planar2d/`、`../3d/` に分離します。今回、それらの実装・計算は行っていません。形状の次元・対称性・境界条件・自由度が変わるため、単なる軸対称モデルの入力条件変更として混在させません。
""", encoding="utf-8")
models = [
    {"id": "axisymmetric", "display_name": display, "status": "existing", "path": "models/axisymmetric", "experiments": 14},
    {"id": "planar2d", "display_name": "平面2D磁極モデル（将来）", "status": "reserved_unimplemented", "path": "models/planar2d"},
    {"id": "3d", "display_name": "3D磁極モデル（将来）", "status": "reserved_unimplemented", "path": "models/3d"},
]
for entry in models[1:]:
    folder = ROOT / entry["path"]
    folder.mkdir()
    (folder / "README.md").write_text(
        f"# {entry['display_name']}\n\n将来追加する別の定式化のための場所です。現時点では未実装・未計算です。\n\n"
        "軸対称プロジェクトの条件違いとして混在させず、今後の要求が確定した際に固有のコード・条件・検証を用意します。\n",
        encoding="utf-8")
(ROOT / "catalog/models.json").write_text(json.dumps(models, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(ROOT / "catalog/layout_finalization.json").write_text(json.dumps({
    "utc": datetime.now(timezone.utc).isoformat(), "display_name": display,
    "old_copy_location": "experiments/", "final_copy_location": "models/axisymmetric/experiments/",
    "scope": "Moved only within the newly created repository; no original project moved or deleted",
    "model_implementation_added": False, "reserved": ["planar2d", "3d"],
    "git_tracked_historical_files": sum(p["git_tracked_files"] for p in projects),
    "git_tracked_historical_bytes": sum(p["git_tracked_bytes"] for p in projects),
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
shutil.copy2(Path(__file__), ROOT / "tools/layout_finalization_executed.py")
print(json.dumps({"projects": len(projects), "tracked_files": sum(p["git_tracked_files"] for p in projects),
                  "tracked_bytes": sum(p["git_tracked_bytes"] for p in projects)}))
