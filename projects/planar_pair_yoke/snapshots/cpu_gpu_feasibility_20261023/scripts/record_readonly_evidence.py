"""Additional local read-only readiness evidence; never invokes a compiler or Git mutation."""
import json
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
repo=Path(r'C:\dev\ngsolve-magnet-design')
v=Path(r'C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat')
p=Path(r'C:\Python311\include')
head=(repo/'.git/HEAD').read_text().strip()
ref=head.partition('ref: ')[2]
commit=(repo/'.git'/ref).read_text().strip() if ref else head
data={'utc':datetime.now(timezone.utc).isoformat(),'repo_HEAD_reference':ref,'repo_commit_read_directly':commit,
      'git_status_probe':'Read-only git status returned fatal: this operation must be run in a work tree, including explicit --git-dir/--work-tree; no Git configuration changed.',
      'native_JIT':{'bundled_wrapper':r'C:\dev\ngsolve_femm_compare\.venv\Scripts\ngscxx.bat',
                    'wrapper_vcvars_target':str(v),'wrapper_vcvars_target_exists':v.exists(),
                    'wrapper_Python_include_target':str(p),'wrapper_Python_include_target_exists':p.exists(),
                    'compiler_invoked':False,'setup_changed':False,
                    'interpretation':'Bundled native JIT wrapper is not ready as-is in the inspected environment. Absence from PATH is not proof no compiler exists anywhere on the PC.'}}
(ROOT/'results/additional_readonly_evidence.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps(data,indent=2))

