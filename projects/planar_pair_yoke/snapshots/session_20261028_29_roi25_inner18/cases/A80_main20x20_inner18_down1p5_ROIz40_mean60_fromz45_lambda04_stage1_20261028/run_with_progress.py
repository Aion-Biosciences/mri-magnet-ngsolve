"""Drop-in phase launcher for a fresh instrumented case; no numerical policy changes."""
from pathlib import Path
import argparse,json,subprocess,sys
R=Path(__file__).resolve().parent
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['mesh','baseline','optimize','restore','validate']);p.add_argument('--label',default='base');p.add_argument('--threads',type=int,default=8);p.add_argument('--timeout',type=float,default=1800);a=p.parse_args()
 o=json.loads((R/'config/optimization.json').read_text());floor=o.get('mean_field_lower_bound_T')
 command=[sys.executable,'-B',str(R/'monitor.py'),'run','--case',str(R),'--phase',a.phase,'--timeout',str(a.timeout)]
 if floor is not None:command+=['--mean-floor-mT',str(floor*1000)]
 command+=['--',sys.executable,'-B',str(R/'runner.py'),a.phase,'--label',a.label,'--threads',str(a.threads)]
 return subprocess.call(command,cwd=R)
if __name__=='__main__':sys.exit(main())
