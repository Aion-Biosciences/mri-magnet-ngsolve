"""Read-only archive verification and small numerical contracts. No FE solves."""
from pathlib import Path
import argparse,ast,hashlib,json,re,zipfile,collections,sys,types
TAG='session_20261026_27'
PATTERNS=[('private_key',rb'-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----'),('github_token',rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b'),('aws_access_key',rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),('credential_url',rb'https?://[^\s/@:]+:[^\s/@]+@'),('signed_url',rb'(?:[?&](?:X-Amz-Signature|X-Goog-Signature|access_token|sig)=)[A-Za-z0-9%/+_-]{12,}'),('secret_assignment',rb'(?i)(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\s*[=:]\s*[\"\x27][A-Za-z0-9_+/=-]{20,}[\"\x27]')]
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()
def pure_tests(root):
 import numpy as np
 snap=root/'projects/planar_pair_yoke/snapshots'/TAG
 checks=[]
 for name,cz in [('z60_inner32_affine_mean40',60),('z50_inner32_right_mean40',50),('z50_inner32_left_mean40',50)]:
  p=snap/name/'code/affine_objective.py';ns={};exec(compile(p.read_text(encoding='utf-8'),str(p),'exec'),ns)
  fun=ns['value_and_derivative'];rng=np.random.default_rng(2601032)
  xy=rng.uniform([-5,cz-1],[5,cz+1],(500,2));w=rng.uniform(.1,1,500);w/=w.sum();B=rng.normal(0,.001,(500,2))+[.04,.01];d=rng.normal(0,.003,(500,2))
  for lam in [0.,.1,1.]:
   kw=dict(coordinates_mm=xy,center_mm=[0,cz],slope_weight=lam);j,m,dj=fun(B,w,d,**kw);h=1e-4;jp,mp=fun(B+h*d,w,**kw);jm,mm=fun(B-h*d,w,**kw)
   rel=abs((jp-jm)/(2*h)-dj)/max(abs(dj),1e-20)
   dm=float(np.sum(w*np.sum(B*d,axis=1)/np.linalg.norm(B,axis=1)));me=abs((mp['mean_B_T']-mm['mean_B_T'])/(2*h)-dm)
   assert rel<1e-7 and me<1e-11 and abs(m['projection_variance_identity_error_T2'])<1e-18
   if lam==1:assert abs(j-m['relative_variance'])<1e-15
   checks.append({'case':name,'lambda':lam,'objective_directional_FD_relative_error':rel,'mean_directional_FD_error_T':me})
  b=.06+xy[:,0]*.001*.2+(xy[:,1]-cz)*.001*(-.3)
  j,m=fun(np.column_stack((b,np.zeros_like(b))),w,coordinates_mm=xy,center_mm=[0,cz],slope_weight=.1)
  assert m['residual_RMS_ppm']<1e-8 and np.allclose([m['gx_T_per_m'],m['gz_T_per_m']],[.2,-.3],atol=1e-12)
  j,m=fun(np.tile([.04,.03],(500,1)),w,coordinates_mm=xy,center_mm=[0,cz],slope_weight=.1);assert j<1e-29
  try:fun(np.zeros_like(B),w,coordinates_mm=xy,center_mm=[0,cz],slope_weight=.1)
  except FloatingPointError:pass
  else:raise AssertionError('zero mean accepted')
 gate=snap/'z60_inner40_outer10_mean40/code/roundoff_gate.py';ns={};exec(compile(gate.read_text(encoding='utf-8'),str(gate),'exec'),ns)
 good=dict(before_relative_residual=2.33e-14,corrected_relative_residual=2.33e-14,recomputed_relative_residuals=[2.33e-14,2.331e-14],correction_relative=1e-14,ROI_vector_change_relative=1e-14,CV_change_ppm=1e-8,objective_change_relative=1e-13)
 assert ns['accepted'](good)
 for key,val in [('corrected_relative_residual',6e-14),('CV_change_ppm',1e-3),('correction_relative',float('nan')),('recomputed_relative_residuals',[2.33e-14]),('ROI_vector_change_relative',1e-9)]:
  bad={**good,key:val};assert not ns['accepted'](bad),key
 return {'directional_checks':checks,'affine_exact_slope':True,'lambda1_old_variance_identity':True,'constant_and_zero_field_contracts':True,'roundoff_gate_accept_and_5_reject_cases':True}
def main():
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);a.add_argument('--originals',action='store_true');args=a.parse_args();root=args.root.resolve();cat=root/'catalog'/TAG
 manifest=json.loads((cat/'payload_files.json').read_text(encoding='utf-8'));copied=json.loads((cat/'copied_files.json').read_text(encoding='utf-8'))
 stats=collections.Counter();findings=[]
 for item in manifest:
  p=root/item['path'];assert p.is_file(),p;assert p.stat().st_size==item['bytes'];assert sha(p)==item['sha256'],p
  assert item['bytes']<=2*1024*1024,p
  suffix=p.suffix.lower();data=p.read_bytes()
  if suffix=='.py':ast.parse(data.decode('utf-8-sig'),filename=str(p));stats['python_AST']+=1
  if suffix=='.json':json.loads(data.decode('utf-8-sig'));stats['JSON']+=1
  if suffix=='.jsonl':
   for line in data.decode('utf-8-sig').splitlines():
    if line.strip():json.loads(line)
   stats['JSONL']+=1
  if suffix=='.svg':
   import xml.etree.ElementTree as ET
   ET.fromstring(data);stats['SVG']+=1
  if suffix=='.png':
   from PIL import Image
   with Image.open(p) as im:im.verify()
   stats['PNG']+=1
  if suffix=='.pdf':
   from pypdf import PdfReader
   reader=PdfReader(p);assert not reader.is_encrypted and len(reader.pages)>0;data='\n'.join(page.extract_text() or '' for page in reader.pages).encode('utf-8');stats['PDF']+=1
  if suffix!='.png':
   for name,pattern in PATTERNS:
    if re.search(pattern,data,re.I):findings.append({'path':item['path'],'pattern':name})
 for item in copied:assert sha(root/item['path'])==item['sha256']
 assert not findings,findings
 original_count=0
 if args.originals:
  roots={'task2':Path.home()/'Documents/Codex/2026-10-26/task-2','task3':Path.home()/'Documents/Codex/2026-10-20/task-3'}
  archive_cache={}
  for line in (cat/'source_inventory.jsonl').read_text(encoding='utf-8').splitlines():
   item=json.loads(line)
   if not item.get('sha256'):continue
   source=item['source_path']
   if '!/' in source:
    arc,member=source.split('!/',1);p=roots[item['source_root']]/arc
    if p not in archive_cache:archive_cache[p]=zipfile.ZipFile(p)
    actual=hashlib.sha256(archive_cache[p].read(member)).hexdigest()
   else:actual=sha(roots[item['source_root']]/source)
   assert actual==item['sha256'],source;original_count+=1
  for z in archive_cache.values():z.close()
 result={'passed':True,'payload_files_verified':len(manifest),'copied_sources_verified':len(copied),'source_inventory_hashes_rechecked':original_count,'bytes':sum(x['bytes'] for x in manifest),'format_checks':dict(stats),'secret_pattern_findings':findings,'numerical_contract_tests':pure_tests(root),'no_FE_solve':True}
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
