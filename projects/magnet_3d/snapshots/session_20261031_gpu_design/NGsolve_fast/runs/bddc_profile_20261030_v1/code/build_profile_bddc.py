"""Build the instrumentation clone against the installed wheel (no solve)."""
from pathlib import Path
import sysconfig,subprocess,json,hashlib
import ngsolve.config as cfg
import netgen.config as ngcfg

p=Path(__file__).resolve().parent
flags=ngcfg.ngcore_compile_options.split(';')
flags+=['-D'+d for d in (ngcfg.ngcore_compile_definitions+';'+cfg.NGSOLVE_COMPILE_DEFINITIONS).split(';') if d]
flags+=['-std=c++20','-fcx-limited-range','-DMAX_SYS_DIM=3','-shared','-fPIC','-O3','-pthread']
inc=Path(cfg.get_include_dir());lib=Path(cfg.get_library_dir())
cmd=['g++',*flags,'-I'+str(inc),'-I'+str(inc/'include'),'-I'+sysconfig.get_path('include'),str(p/'profile_bddc.cpp'),
     '-L'+str(lib),'-Wl,-rpath,'+str(lib),'-lngcomp','-lngfem','-lngla','-lngbla','-lngstd','-lngcore',
     '-o',str(p/'libprofile_bddc.so')]
print(json.dumps(cmd),flush=True)
r=subprocess.run(cmd,capture_output=True,text=True)
(p/'profile_bddc_build.log').write_text(r.stdout+r.stderr)
if r.returncode:print(r.stdout+r.stderr);raise SystemExit(r.returncode)
(p/'profile_bddc_build.json').write_text(json.dumps(dict(command=cmd,compiler=subprocess.check_output(['g++','--version'],text=True),
    ngsolve_version=cfg.version,library_sha256=hashlib.sha256((p/'libprofile_bddc.so').read_bytes()).hexdigest()),indent=2))
print('Built libprofile_bddc.so')
