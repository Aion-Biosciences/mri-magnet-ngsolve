"""Finish only this task's local repository documentation and selected Git content."""
from pathlib import Path
from datetime import datetime, timezone
import ast, hashlib, json, shutil, subprocess, sys

ROOT = Path(r"C:\dev\ngsolve-magnet-design")
HERE = Path(__file__).resolve().parent
RESERVED = "projects/planar_pair_yoke"

def load(p):
    return json.loads(p.read_text(encoding="utf-8"))

def write(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def git(*args):
    p = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[:1500])
    return p.stdout

for source, target in [("NGSOLVE_REPO_README.md", "README.md"), ("NGSOLVE_AGENTS.md", "AGENTS.md")]:
    shutil.copy2(HERE / source, ROOT / target)
models = load(ROOT / "catalog/models.json")
entry = next(m for m in models if m["id"] == "planar2d")
entry.update(status="separate_task_authorized", working_path=RESERVED,
             ownership="Separate task owns this path; organization task does not create/edit/stage its contents")
write(ROOT / "catalog/models.json", models)
(ROOT / "models/planar2d/README.md").write_text(
    "# 平面2Dモデルの案内\n\n"
    "新しい平面2Dモデルの単発解析は別タスクに承認されています。作業場所は "
    "`C:\\dev\\ngsolve-magnet-design\\projects\\planar_pair_yoke` です。\n\n"
    "この案内は整理タスクが管理し、その作業場所の内部には書き込みません。"
    "既存の軸対称モデルとは別の定式化として扱います。\n", encoding="utf-8")
(ROOT / "models/axisymmetric/README.md").write_text(
    (ROOT / "models/axisymmetric/README.md").read_text(encoding="utf-8").replace(
        "新しい平面2Dモデルと3Dモデルは、それぞれ `../planar2d/`、`../3d/` に分離します。",
        "新しい平面2Dモデルの案内は `../planar2d/`、別タスクの実作業場所は `../../projects/planar_pair_yoke/` です。3Dの将来用案内は `../3d/` に分離しています。"
    ), encoding="utf-8")
# Correct the relative inline path above: from models/axisymmetric -> repo requires ../.. .
# It is prose/code, not a dereferenced write target.
write(ROOT / "catalog/git_setup_attempts.json", {
    "attempts": [
        {"action": "git add explicit allowlist", "status": "failed", "index_created": False,
         "error": "Permission denied writing .git/objects/f2/3d8b0a6a52d77f5b98aceaec7262b4b9dc6b99"},
        {"action": "read-only ACL/index inspection", "status": "completed",
         "evidence": "ACL allowed Modify; target object and index were absent; no ACL changes"},
        {"action": "direct git add same explicit allowlist, one retry", "status": "completed", "exit_code": 0}
    ], "resolved": True, "cause_not_determined": True, "policy_denial_reported": False,
    "reserved_other_task_path": RESERVED, "reserved_path_modified": False,
})
shutil.copy2(Path(__file__), ROOT / "tools/finish_git_setup_executed.py")

paths_file = ROOT / "runtime/staging_paths.txt"
selected = set(filter(None, paths_file.read_bytes().decode().split("\0")))
selected |= {"catalog/git_setup_attempts.json", "tools/finish_git_setup_executed.py"}
assert not any(p.startswith(RESERVED + "/") for p in selected)
scope = {"__name__": "scanner", "__file__": str(HERE / "migrate_ngsolve_repository.py")}
exec(compile((HERE / "migrate_ngsolve_repository.py").read_text(encoding="utf-8"), "scanner", "exec"), scope)
findings = []
for rel in sorted(selected):
    p = ROOT / rel
    text = p.read_text(encoding="utf-8", errors="replace")
    for key, pattern in scope["PATTERNS"].items():
        if pattern.search(text):
            findings.append({"path": rel, "category": key})
assert not findings, findings
checks = load(ROOT / "catalog/repository_checks.json")
checks.update(
    staged_candidate_secret_scan={"files": len(selected), "findings": []},
    candidate_bytes=sum((ROOT / p).stat().st_size for p in selected),
    full_optimization_or_validation_reexecuted=False,
    reserved_other_task_path=RESERVED, reserved_other_task_path_modified=False,
    git_setup_initial_error_resolved=True,
)
checks["python_syntax_tools"] = []
for p in (ROOT / "tools").glob("*.py"):
    ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
    checks["python_syntax_tools"].append(p.name)
write(ROOT / "catalog/repository_checks.json", checks)
paths_file.write_bytes(b"\0".join(p.encode("utf-8") for p in sorted(selected)) + b"\0")
git("add", "--force", "--pathspec-from-file=" + str(paths_file), "--pathspec-file-nul")
staged = git("ls-files", "--stage", "-z").decode().split("\0")
oids = {line.split("\t", 1)[1]: line.split()[1] for line in staged if line}
fmt = git("rev-parse", "--show-object-format").decode().strip()
rows = [json.loads(line) for line in (ROOT / "catalog/files.jsonl").read_text().splitlines()]
historical_checked = 0
for row in rows:
    if row["git_track"]:
        rel = "models/axisymmetric/experiments/" + row["experiment"] + "/" + row["path"]
        data = (ROOT / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        assert oids[rel] == hashlib.new(fmt, b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        historical_checked += 1
assert git("remote", "-v") == b""
checks.update(staged_historical_blobs_match_original_bytes=True,
              staged_historical_blob_count=historical_checked, remote_configured=False,
              final_repository_check_utc=datetime.now(timezone.utc).isoformat())
write(ROOT / "catalog/repository_checks.json", checks)
git("add", "catalog/repository_checks.json")
before = set(filter(None, git("diff", "--cached", "--name-only", "-z").decode().split("\0")))
assert selected <= before
foreign = sorted(before - selected)
# Only commit the selected paths, even if another task independently stages its files.
message = git("commit", "--only", "--pathspec-from-file=" + str(paths_file), "--pathspec-file-nul",
              "-m", "Organize axisymmetric NGSolve studies and preserve timing evidence")
commit = git("rev-parse", "HEAD").decode().strip()
committed = set(filter(None, git("diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", "HEAD").decode().split("\0")))
assert committed == selected
assert not any(p.startswith(RESERVED + "/") for p in committed)
summary = {
    "utc": datetime.now(timezone.utc).isoformat(), "repository": str(ROOT), "commit": commit,
    "committed_files": len(committed), "historical_blobs_verified": historical_checked,
    "other_task_staged_paths_not_committed": foreign, "remote": None,
    "reserved_path_untouched": RESERVED,
    "tracked_diff_empty": git("diff", "--name-only") == b"",
}
write(ROOT / "runtime/completion.json", summary)
print(json.dumps(summary, ensure_ascii=False, indent=2))
print(message.decode("utf-8", errors="replace").splitlines()[0])
