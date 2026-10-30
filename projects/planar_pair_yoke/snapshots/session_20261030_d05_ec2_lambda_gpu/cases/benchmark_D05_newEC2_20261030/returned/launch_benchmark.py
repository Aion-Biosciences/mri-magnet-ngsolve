from pathlib import Path
import os,sys,subprocess
r=Path(__file__).resolve().parent
env=dict(os.environ,LD_LIBRARY_PATH=str(r/'native_deps/usr/lib64'),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
assert sys.argv[1] in ['baseline','optimize','status']
raise SystemExit(subprocess.run([str(r/'.venv/bin/python'),str(r/'run/benchmark.py'),sys.argv[1]],cwd=r,env=env).returncode)
