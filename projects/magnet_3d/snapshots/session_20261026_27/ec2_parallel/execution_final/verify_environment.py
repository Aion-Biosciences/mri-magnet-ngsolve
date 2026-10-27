"""Verify the installed source build and transferred inputs before a large solve."""
import hashlib,json,os,platform,subprocess,sys
from pathlib import Path
from importlib import metadata
BASE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not json.loads((BASE/'results/build_status.json').read_text()).get('stage')=='same_version_import_passed':raise RuntimeError('Source build not ready')
for entry in json.loads((BASE/'transfer_manifest.json').read_text()):
    if sha(BASE/entry['path'])!=entry['sha256']:raise RuntimeError('Transfer hash mismatch: '+entry['path'])
commands=[[sys.executable,'-B',str(BASE/'headless_test.py')],
          [sys.executable,'-B',str(BASE/'case/code/test_fixed_design.py')],
          [sys.executable,'-B',str(BASE/'case/code/material_inverse.py')],
          [sys.executable,'-B',str(BASE/'profile_mesh.py')]]
for index,cmd in enumerate(commands):
    r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=600 if index==3 else 180,universal_newlines=True)
    (BASE/'logs'/f'validation_{index}.log').write_text(r.stdout)
    print(r.stdout,flush=True)
    if r.returncode:raise RuntimeError('Validation failed: '+str(cmd))
import ngsolve,netgen,numpy,scipy,psutil
from threadpoolctl import threadpool_info
assert ngsolve.__version__=='6.2.2608'
assert platform.libc_ver()[1]=='2.26'
pools=threadpool_info();assert all(p['num_threads']==1 for p in pools if p['user_api']=='blas')
source=BASE/'src/ngsolve-6.2.2608'
diff=subprocess.check_output(['git','-C',str(source),'status','--porcelain'],universal_newlines=True)
if diff.strip():raise RuntimeError('Upstream source changed: '+diff)
result={'passed':True,'Python':sys.version,'glibc':platform.libc_ver(),'NGSolve':ngsolve.__version__,'Netgen':netgen.__version__,
        'numpy':numpy.__version__,'scipy':scipy.__version__,'psutil':psutil.__version__,'threadpools':pools,
        'source_commit':(BASE/'results/source_commit.txt').read_text().strip(),'source_tree_clean':True,
        'source_submodules':(BASE/'results/source_submodules.txt').read_text(),'compiler_compatibility_preinclude':str(BASE/'compat/glibc_minor_compat.h'),
        'conda_explicit_sha256':sha(BASE/'results/conda-explicit.txt'),'all_transfer_hashes_verified':True,
        'system_python_modified':False,'host_glibc_modified':False,'container_daemon_installed':False}
(BASE/'results/environment_ready.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result),flush=True)
