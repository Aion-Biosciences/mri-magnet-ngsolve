"""Build only this run's assembly bridge against the installed NGSolve wheel."""
import hashlib,json,subprocess,sysconfig
from pathlib import Path
import ngsolve
root=Path(__file__).resolve().parent
site=Path(ngsolve.__file__).resolve().parent.parent
inc=site/'include/netgen';libs=site/'netgen_mesher.libs'
cmd=['g++','-std=c++20','-O3','-shared','-fPIC','-march=core-avx2','-fabi-version=17',
     '-DMAX_SYS_DIM=3','-DUSE_TIMEOFDAY','-DLAPACK','-DHAVE_NETGEN_SOURCES','-DNG_PYTHON','-DNETGEN_PYTHON',
     '-DPARALLEL','-DNG_MPI_WRAPPER','-DPYBIND11_SIMPLE_GIL_MANAGEMENT','-DHAVE_DLFCN_H','-DHAVE_CXA_DEMANGLE','-DTCL','-DUSE_UMFPACK','-DNGS_PYTHON','-D_GLIBCXX_USE_CXX11_ABI=1','-pthread',
     '-I'+str(inc),'-I'+str(inc/'include'),'-I'+sysconfig.get_paths()['include'],str(root/'gpu_assembly_ext.cpp'),
     '-L'+str(libs),'-Wl,-rpath,'+str(libs),'-lngcomp','-lngfem','-lngla','-lngbla','-lngstd','-lngcore',
     '-o',str(root/'gpu_assembly_ext.so')]
p=subprocess.run(cmd,capture_output=True,text=True)
(root/'gpu_assembly_build.log').write_text(p.stdout+p.stderr)
print(p.stdout+p.stderr)
p.check_returncode()
(root/'gpu_assembly_build.json').write_text(json.dumps({'command':cmd,'source_sha256':hashlib.sha256((root/'gpu_assembly_ext.cpp').read_bytes()).hexdigest(),'library_sha256':hashlib.sha256((root/'gpu_assembly_ext.so').read_bytes()).hexdigest()},indent=2)+'\n')
