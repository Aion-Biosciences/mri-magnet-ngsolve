"""Build a separate LD_PRELOAD interposer; no existing artifact is modified."""
from pathlib import Path
import hashlib, json, subprocess

p=Path(__file__).resolve().parent
cmd=['g++','-std=c++17','-O2','-shared','-fPIC',str(p/'profile_cholesky.cpp'),'-ldl','-o',str(p/'libprofile_cholesky.so')]
r=subprocess.run(cmd,capture_output=True,text=True)
(p/'profile_cholesky_build.log').write_text(r.stdout+r.stderr)
if r.returncode:
    print(r.stdout+r.stderr)
    raise SystemExit(r.returncode)
(p/'profile_cholesky_build.json').write_text(json.dumps({
    'command':cmd,'compiler':subprocess.check_output(['g++','--version'],text=True),
    'source_sha256':hashlib.sha256((p/'profile_cholesky.cpp').read_bytes()).hexdigest(),
    'library_sha256':hashlib.sha256((p/'libprofile_cholesky.so').read_bytes()).hexdigest(),
    'abi':'ELF x86_64 GNU C++ ABI, NGSolve 6.2.2608 scalar-double symbols; pointer arguments forwarded without dereferencing',
},indent=2))
print('Built separate libprofile_cholesky.so')
