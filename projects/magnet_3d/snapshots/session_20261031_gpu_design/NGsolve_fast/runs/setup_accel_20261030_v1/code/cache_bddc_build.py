"""Build the cache plugin without changing the installed NGSolve library."""
from pathlib import Path
import sysconfig,subprocess,json,hashlib,runpy
import ngsolve.config as cfg
import netgen.config as ngcfg

p=Path(__file__).resolve().parent
runpy.run_path(str(p/'cache_bddc_generate.py'))
flags=ngcfg.ngcore_compile_options.split(';')
flags+=['-D'+d for d in (ngcfg.ngcore_compile_definitions+';'+cfg.NGSOLVE_COMPILE_DEFINITIONS).split(';') if d]
flags+=['-std=c++20','-fcx-limited-range','-DMAX_SYS_DIM=3','-shared','-fPIC','-O3','-pthread']
inc=Path(cfg.get_include_dir());lib=Path(cfg.get_library_dir())
cmd=['g++',*flags,'-I'+str(inc),'-I'+str(inc/'include'),'-I'+sysconfig.get_path('include'),str(p/'cache_bddc.cpp'),
     '-L'+str(lib),'-Wl,-rpath,'+str(lib),'-lngcomp','-lngfem','-lngla','-lngbla','-lngstd','-lngcore',
     '-o',str(p/'libcache_bddc.so')]
r=subprocess.run(cmd,capture_output=True,text=True)
(p/'cache_bddc_build.log').write_text(r.stdout+r.stderr)
if r.returncode:print(r.stdout+r.stderr);raise SystemExit(r.returncode)
(p/'cache_bddc_build.json').write_text(json.dumps(dict(command=cmd,ngsolve_version=cfg.version,
    library_sha256=hashlib.sha256((p/'libcache_bddc.so').read_bytes()).hexdigest()),indent=2))
print('Built libcache_bddc.so')
