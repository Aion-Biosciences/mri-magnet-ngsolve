#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
event() { python3 -c 'import json,datetime,sys; print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),stage=sys.argv[1])),flush=True)' "$1" | tee -a setup_events.jsonl; }
trap 'event setup_failed' ERR
event source_verification
echo 'c2b511472005be747df7340adad4a9be7f39314db99a02e538128b83e6b44879  source_bundle.tar.gz' | sha256sum -c -
mkdir project
tar -xzf source_bundle.tar.gz -C project
python3 - <<'PY'
import hashlib,json,pathlib
p=pathlib.Path('project'); m=json.loads((p/'source_manifest.json').read_text())
for r in m['files']: assert hashlib.sha256((p/r['path']).read_bytes()).hexdigest()==r['sha256'],r['path']
print('Verified source files:',len(m['files']),flush=True)
PY
event uv_install
python3 -m pip install --disable-pip-version-check --no-cache-dir --target "$ROOT/bootstrap" --index-url https://pypi.org/simple uv==0.13.6
export PYTHONPATH="$ROOT/bootstrap"
export UV_PYTHON_INSTALL_DIR="$ROOT/python"
export UV_PYTHON_BIN_DIR="$ROOT/python-bin"
export UV_CACHE_DIR="$ROOT/uv_cache"
event python_install
python3 -m uv python install 3.11.15
python3 -m uv venv --python 3.11.15 "$ROOT/env"
event pinned_dependencies_install
python3 -m uv pip sync --python "$ROOT/env/bin/python" --index-url https://pypi.org/simple "$ROOT/project/acceleration/requirements-gpu-linux.txt"
unset PYTHONPATH
event dependencies_installed
"$ROOT/env/bin/python" - <<'PY'
import pathlib,json,datetime,importlib.metadata
p=pathlib.Path('project/acceleration/linux_python.sh')
s=p.read_text(); assert 'CUDA_LIBS="/usr/lib/wsl/lib"' in s
p.write_text(s.replace('CUDA_LIBS="/usr/lib/wsl/lib"','CUDA_LIBS=""').replace('CUDA_LIBS="$CUDA_LIBS:$d"','CUDA_LIBS="${CUDA_LIBS:+$CUDA_LIBS:}$d"').replace('"$CUDA_LIBS:${LD_LIBRARY_PATH:-}"','"${CUDA_LIBS}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"'))
json.dump(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),packages={d.metadata['Name']:d.version for d in importlib.metadata.distributions()},change='Removed WSL-only /usr/lib/wsl/lib; numerical code untouched'),open('setup_complete.json','w'),indent=2)
PY
event setup_complete
