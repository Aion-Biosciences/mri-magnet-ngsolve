"""Bounded artifact/source checks; no numerical jobs or changes to original runs."""
from pathlib import Path
import json,csv,hashlib,re
from datetime import datetime,timezone
from pypdf import PdfReader
from reportlab.pdfbase.ttfonts import TTFont
C=Path(__file__).resolve().parent;P=C.parents[1]
read=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
data=read(C/'catalog_data.json');sources=read(C/'source_manifest.json');copies=0
for r in sources:
 if 'copy' in r:
  assert sha(C/r['copy'])==r['sha256'],r['copy'];copies+=1
source_map={r['source'].replace('\\','/'):r['sha256'] for r in sources}
valid=[];inventory=[];validation=[]
for run in sorted((P/'runs').glob('opt_outer*depth62*')):
 file=run/'output/FINAL_SUMMARY.json';s=read(file) if file.exists() else {}
 included=bool(s.get('complete') and s.get('independent_checks',{}).get('accepted'))
 if included:valid.append(run.name)
 inventory.append({'run':run.name,'final_summary_exists':file.exists(),'completed_and_independently_accepted':included})
assert set(valid)=={c['run'] for c in data['cases']}
for c in data['cases']:
 id=c['id'];cfg=read(C/'sources'/id/'results/endpoint_cold/case3d.json');g=read(C/'sources'/id/'validation/final_slit_geometry.json');a=read(C/'data'/id/'axis_evaluation.json');s=read(C/'data'/id/'sampling_record.json');f=c['final'];ch=c['checks']['discretization_comparisons']
 assert cfg['ROI']['center_xyz_mm']==[0.,0.,float(c['roi_z_mm'])]
 assert len(cfg['layout']['solids'])==97 and len(cfg['angles_rad'])==c['variables']
 assert f['mean_mT']>=28 and f['minimum_gap_mm']>=.5 and g['continuous_bottom_thickness_mm']>=3
 assert f['gradient_weight']==4.562227340614752e-5 and c['checks']['accepted'] and g['passed']
 assert not c['termination']['strict_KKT_certified']
 assert s['new_FEM_solves']==0 and s['new_meshes']==0 and s['original_files_unchanged']
 for tag in ['cold','p5']:
  h=a['datasets'][tag]['source_hashes'];prefix=f"runs/{c['run']}/results/endpoint_{tag}/"
  for name in ['mesh.vol','potential.sol']:
   assert h[name]==source_map[prefix+name],(id,tag,name)
 val=dict(case=id,run=c['run'],selected=c['selected'],cold_residual=f['nonlinear_residual'],mean_margin_mT=f['mean_mT']-28,noncontact_gap_mm=f['minimum_gap_mm'],gap_margin_mm=f['minimum_gap_mm']-.5,inner_yoke_gap_mm=g['minimum_inner_yoke_distance_mm'],yoke_bottom_thickness_mm=g['continuous_bottom_thickness_mm'],minimum_remaining_thickness_mm=g['minimum_remaining_thickness_mm'],single_solid=g['topology']['solids']==1,mirror_vertex_error_mm=g['topology']['mirror_vertex_error_mm'],overlap_volume_mm3=g['overlap_volume_mm3'],p5_relative_J=ch['p5']['differences']['relative_J'],outer_relative_J=ch['outer']['differences']['relative_J'],independent_checks_passed=c['checks']['accepted'],optimality_certified=False)
 validation.append(val)
with (C/'validation_comparison.csv').open('w',newline='',encoding='utf-8-sig') as h:
 w=csv.DictWriter(h,fieldnames=list(validation[0]));w.writeheader();w.writerows(validation)
(C/'inventory.json').write_text(json.dumps(inventory,indent=2)+'\n',encoding='utf8')
pdf=C/'output/pdf/segmented_outer20_design_catalog.pdf';reader=PdfReader(pdf);assert len(reader.pages)==13
for i,p in enumerate(reader.pages):
 t=p.extract_text();assert len(t)>150 and '\ufffd' not in t,(i,'text extraction');assert abs(float(p.mediabox.width)-595.2756)<.1
layout=read(C/'layout_manifest.json');over=[]
for page in range(1,14):
 a=[r for r in layout if r['page']==page]
 for i,r in enumerate(a):
  for q in a[i+1:]:
   if min(r['x']+r['width'],q['x']+q['width'])>max(r['x'],q['x'])+.5 and min(r['y']+r['height'],q['y']+q['height'])>max(r['y'],q['y'])+.3:over.append([page,r['type'],q['type'],r['y'],q['y']])
assert not over,over
font=TTFont('check','C:/Windows/Fonts/YuGothM.ttc',subfontIndex=0)
missing=[hex(ord(c)) for c in set((C/'build_catalog.py').read_text(encoding='utf8')) if ord(c)>127 and ord(c) not in font.face.charToGlyph];assert not missing,missing
result={'utc':datetime.now(timezone.utc).isoformat(),'passed':True,'pages':13,'copies_verified':copies,'accepted_run_inventory_matches_catalog':True,'saved_field_hashes_match_original_manifest':True,'layout_rectangle_overlaps':over,'font_missing_glyphs':missing,'new_FEM_solves':0,'new_optimization_iterations':0,'pdf_sha256':sha(pdf),'pdf_bytes':pdf.stat().st_size,'visual_QA_separate':'visual_QA.json'}
(C/'technical_QA.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(result))
