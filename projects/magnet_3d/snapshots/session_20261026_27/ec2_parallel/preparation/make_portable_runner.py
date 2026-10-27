"""Produce an auditable Linux/Windows instrumentation draft from the frozen original.

Physics, quadrature, geometry and Newton/CG decisions remain unchanged.
The result is NOT certified on EC2 until environment/storage blockers are resolved.
"""
import ast, difflib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
src=ROOT/'case/code/forward3d.py';dst=ROOT/'case/code/forward3d_portable.py'
if dst.exists():raise FileExistsError(dst)
original=src.read_text(encoding='utf8');text=original

def replace(a,b):
    global text
    if a not in text:raise ValueError('Original text not found: '+a[:100])
    text=text.replace(a,b)

replace('import argparse,json,sys,traceback,threading,contextlib,collections,datetime',
        'import argparse,json,sys,traceback,threading,contextlib,collections,datetime,shutil')
replace("self.proc=psutil.Process();self.proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)",
        "self.proc=psutil.Process();self.proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else 10)\n        self.peak_rss=0;self.peak_private=0;self.monitor_error=None\n        if shutil.disk_usage(self.out).free<args.min_free_disk_gib*2**30:raise RuntimeError('Insufficient persistent output space')")
replace("dump(ROOT/'status.json',{'run':self.args.tag,**row});",'')
start=text.index('    def monitor(self):');end=text.index('    def run(self):',start)
text=text[:start]+'''    def memory_snapshot(self):
        m=self.proc.memory_info()
        self.peak_rss=max(self.peak_rss,m.rss,getattr(m,'peak_wset',0))
        self.peak_private=max(self.peak_private,getattr(m,'peak_pagefile',0))
        return m
    def monitor(self):
        while not self.stop.wait(.5):
            try:
                m=self.memory_snapshot();av=psutil.virtual_memory().available
                elapsed=time.perf_counter()-ENTRY
                dump(self.out/'live.json',{'utc':utc(),'pid':self.proc.pid,'stage':self.stage,
                    'RSS_bytes':m.rss,'peak_RSS_bytes':self.peak_rss,'available_bytes':av,'elapsed_s':elapsed})
                reason=None
                if elapsed>self.args.timeout_s:reason='walltime limit'
                elif max(self.peak_rss,self.peak_private)>self.args.max_memory_gib*2**30:reason='per-task memory limit'
                elif av<self.args.reserve_memory_gib*2**30:reason='host available memory reserve'
                elif shutil.disk_usage(self.out).free<self.args.min_free_disk_gib*2**30:reason='disk reserve'
                if reason:
                    dump(self.out/'guard_failure.json',{'utc':utc(),'reason':reason,'elapsed_s':elapsed,'memory':m._asdict(),'available_bytes':av})
                    os._exit(3)
            except Exception as e:
                self.monitor_error=repr(e)
                try:dump(self.out/'guard_failure.json',{'utc':utc(),'reason':'monitor failure','error':repr(e)})
                finally:os._exit(4)
''' +text[end:]
replace("cfg=json.loads((ROOT/'config/case3d.json').read_text(encoding='utf-8-sig'));args=self.args",
        "args=self.args;config_path=Path(args.config) if args.config else ROOT/'config/case3d.json'\n        cfg=json.loads(config_path.read_text(encoding='utf-8-sig'))")
replace("(ROOT/'config/case3d.json').read_bytes()","config_path.read_bytes()")
replace("'threads':1","'threads':args.threads")
replace("'priority':'BELOW_NORMAL'","'priority':'BELOW_NORMAL' if os.name=='nt' else 'nice+10'")
replace("if source<=0:raise RuntimeError('Missing magnetic source')",
        "if source<=0:raise RuntimeError('Missing magnetic source')\n        if args.warm_from:\n            with self.timed('warm_state_load'):phi.Load(args.warm_from)\n        # Source normalization is measured at zero even for a warm initial state.")
replace("'cold_initial_state':'all scalar potential coefficients exactly zero'",
        "'initial_state':args.warm_from or 'all scalar potential coefficients exactly zero'")
replace("'cold_initial_state':'all scalar potential coefficients zero; no saved 2D state loaded'",
        "'initial_state':args.warm_from or 'all scalar potential coefficients zero; no saved 2D state loaded'")
replace('mem=self.proc.memory_info();elapsed=', 'mem=self.memory_snapshot();elapsed=')
replace("'peak_RSS_bytes':mem.peak_wset,'peak_private_bytes':mem.peak_pagefile",
        "'peak_RSS_bytes':self.peak_rss,'peak_private_bytes':self.peak_private if os.name=='nt' else None,'measurement':'Windows OS high-water marks; Linux 0.5 second RSS sampling'")
replace("p.add_argument('--mesh-from');", "p.add_argument('--mesh-from',default='reference_mesh');")
replace('args=p.parse_args();ng.SetNumThreads(1);run=Runner(args)',
'''p.add_argument('--threads',type=int,default=1);p.add_argument('--config');p.add_argument('--warm-from')
    p.add_argument('--timeout-s',type=float,default=7200);p.add_argument('--max-memory-gib',type=float,default=24)
    p.add_argument('--reserve-memory-gib',type=float,default=64);p.add_argument('--min-free-disk-gib',type=float,default=2)
    args=p.parse_args()
    if args.threads<1 or args.threads>8:p.error('Initial sweep supports 1..8 threads only')
    if args.order!=4:p.error('This comparison draft is locked to p4; pass --order 4')
    ng.SetNumThreads(args.threads);run=Runner(args)''')
replace("p.add_argument('--order',type=int,default=2)","p.add_argument('--order',type=int,default=4)")
environment_source=(ROOT/'runner_environment_fragment.txt').read_text(encoding='utf8')
replace("        cfg=json.loads(config_path.read_text(encoding='utf-8-sig'))\n", "        cfg=json.loads(config_path.read_text(encoding='utf-8-sig'))\n"+environment_source)
ast.parse(text)
before={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(original).body if isinstance(n,ast.FunctionDef)}
after={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)}
for name in ['field','form','rings','evaluate','metrics']:assert before[name]==after[name]
dst.write_text(text,encoding='utf8')
(ROOT/'portable_runner.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile='original/forward3d.py',tofile='draft/forward3d_portable.py')),encoding='utf8')
(ROOT/'portable_runner_validation.json').write_text(json.dumps({'syntax_passed':True,'physics_functions_AST_identical':['field','form','rings','evaluate','metrics'],
    'solver_equivalence_not_run':True,'Linux_runtime_tested':False,'stage_timing_limitation':'Tangent assembly and automatic BDDC refresh remain a combined block; do not report separate BDDC or assembly totals from it.'},indent=2)+'\n',encoding='utf8')
print(json.dumps({'draft':str(dst),'syntax_passed':True,'physics_AST_identical':True,'EC2_runtime_tested':False}))
