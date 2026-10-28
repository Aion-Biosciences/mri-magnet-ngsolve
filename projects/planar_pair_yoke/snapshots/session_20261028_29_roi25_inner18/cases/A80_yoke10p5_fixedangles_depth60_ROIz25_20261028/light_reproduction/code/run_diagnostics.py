from pathlib import Path
import sys,os,json,subprocess,datetime,concurrent.futures
R=Path(__file__).resolve().parents[1];mode=sys.argv[1];P=R.parent
specs=([('yoke13',P/'A80_yoke13_3Dopt_ROIz25_depth60_80_20261028/depth60/final_checks','p4'),('yoke12',P/'A80_yoke12_fixedangles_depth60_ROIz25_20261028','p4')] if mode=='baseline' else [('yoke10p5_coarse',R,'coarse_p4'),('yoke10p5_fine',R,'p4')])
def job(s):
 label,source,tag=s
 assert json.loads((source/f'runs/{tag}/result.json').read_text())['complete']
 with (R/f'logs/diagnostic_{label}.log').open('x') as f:
  p=subprocess.run([sys.executable,'-u','-B',str(R/'code/diagnose_yoke.py'),'--source',str(source),'--tag',tag,'--label',label],cwd=R,stdout=f,stderr=subprocess.STDOUT,timeout=600)
 assert p.returncode==0,label
 return {'label':label,'source':str(source),'tag':tag,'complete':True}
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(job,specs))
(R/f'results/diagnostics_{mode}.json').write_text(json.dumps({'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'complete':True,'results':results},indent=2));print(json.dumps(results))
