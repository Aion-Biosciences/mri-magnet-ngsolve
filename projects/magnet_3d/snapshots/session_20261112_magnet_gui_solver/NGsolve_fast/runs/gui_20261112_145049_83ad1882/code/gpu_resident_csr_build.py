"""Compile the run-local native SpMV adapter; no package/environment changes."""
from pathlib import Path
import hashlib,json,subprocess,sysconfig
import ngsolve.config as cfg
import netgen.config as ngcfg
p=Path(__file__).resolve().parent
flags=ngcfg.ngcore_compile_options.split(';')
flags+=['-D'+d for d in (ngcfg.ngcore_compile_definitions+';'+cfg.NGSOLVE_COMPILE_DEFINITIONS).split(';') if d]
flags+=['-std=c++20','-fcx-limited-range','-DMAX_SYS_DIM=3','-shared','-fPIC','-O3','-pthread']
inc=Path(cfg.get_include_dir());lib=Path(cfg.get_library_dir())
cmd=['g++',*flags,'-I'+str(inc),'-I'+str(inc/'include'),'-I'+sysconfig.get_path('include'),str(p/'gpu_resident_csr.cpp'),
     '-L'+str(lib),'-Wl,-rpath,'+str(lib),'-lngcomp','-lngfem','-lngla','-lngbla','-lngstd','-lngcore',
     '-o',str(p/'gpu_resident_csr.so')]
r=subprocess.run(cmd,capture_output=True,text=True)
(p/'gpu_resident_csr_build.log').write_text(r.stdout+r.stderr)
if r.returncode:print(r.stdout+r.stderr);raise SystemExit(r.returncode)
(p/'gpu_resident_csr_build.json').write_text(json.dumps(dict(command=cmd,ngsolve=cfg.version,
    source_sha256=hashlib.sha256((p/'gpu_resident_csr.cpp').read_bytes()).hexdigest(),
    library_sha256=hashlib.sha256((p/'gpu_resident_csr.so').read_bytes()).hexdigest()),indent=2)+'\n')
print('Built gpu_resident_csr.so')
