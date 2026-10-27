from pathlib import Path
import json, shutil, zipfile, hashlib
ROOT=Path(__file__).resolve().parent; W=ROOT.parent
OLD=Path('C:/Users/shiro/Documents/Codex/2026-10-20/task-3')
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rect(r):
 x0,z0,x1,z1=r;return [[x0,z0],[x1,z0],[x1,z1],[x0,z1]]
spec=[]
for d in sorted(OLD.glob('A80_main20x20*'),key=lambda p:p.name[-15:]):
 spec.append(dict(source=str(d),kind='height',label='高さ最大化',status='採用点・独立冷始動検証済',validation='results/final_validation_base.json',solution='results/final_cold_base.sol',mesh='meshes/base/mesh.vol'))
new=[('ec2_2d_resume_20261026','final_2d_z44','42個 z44・傾斜未除去CV'),
 ('ec2_2d_z60_20261026','final_2d_z60','42個 z60・傾斜未除去CV'),
 ('ec2_2d_z60_outer10_inner40_allright_20261026',None,'40個 z60・平均制約なし'),
 ('ec2_2d_z60_outer10_inner40_mean40_20261026','final_inner40_outer10_z60_mean40','40個 z60・平均40mT制約'),
 ('ec2_2d_z60_outer10_inner32_mean40_slope01_20261026','final_inner32_affine','32個 z60・傾斜重み0.1'),
 ('ec2_2d_z50_outer10_inner32_mean40_slope01_20261026','final_inner32_z50','32個 z50・右向き初期値'),
 ('ec2_2d_z50_outer10_inner32_mean40_slope01_leftinit_20261026','final_inner32_z50_leftinit','32個 z50・左向き初期値')]
for directory,final,label in new:
 if final:
  spec.append(dict(source=str(W/directory/final),kind='fixed',label=label,status='最終検証済',validation='results/validation_base.json',solution='results/final_base_cold.sol',mesh='inputs/source_run/meshes/base/mesh.vol'))
 else:
  arc=W/directory/'user_stopped_low_field_preserved.zip'; dest=ROOT/'stopped_saved_state'
  names=['config/case.json','results/selected_candidate.json','results/optimizer_result.json','checkpoints/best.json','checkpoints/best.sol','inputs/source_run/meshes/base/mesh.vol']
  with zipfile.ZipFile(arc) as z:
   for n in names:
    dst=dest/n;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(z.read('runs/optimization/'+n))
  spec.append(dict(source=str(dest),archive_source=str(arc),kind='stopped',label=label,status='利用者打切り・未収束／独立最終検証なし',validation='checkpoints/best.json',solution='checkpoints/best.sol',mesh='inputs/source_run/meshes/base/mesh.vol'))
audit={}; cases=[]
for index,s in enumerate(spec,1):
 s['id']=f'C{index:02d}';src=Path(s['source']); dst=ROOT/'data'/s['id'];dst.mkdir(parents=True,exist_ok=True)
 for k,n in [('config','config/case.json'),('validation',s['validation']),('solution',s['solution']),('mesh',s['mesh'])]:
  f=src/n;assert f.is_file(),f;audit[str(f)]={'sha256':sha(f),'bytes':f.stat().st_size};s[k+'_path']=str(f)
 c=read(src/'config/case.json');v=read(src/s['validation']); rec=v['cold'] if s['kind']=='height' else v
 roi=v['reference_ROI'] if s['kind']=='height' else rec['ROI'];g=c['geometry_mm'];count=g['inner_count']
 assert (g.get('main_width_mm'),g.get('main_height_mm'))==(20.,20.) or (g['main_left'][2]-g['main_left'][0],g['main_left'][3]-g['main_left'][1])==(20.,20.)
 geom={'inner_centers_xz_mm':g['inner_centers_xz_mm'],'inner_size_mm':g['inner_size'],
       'main_left_polygon':g.get('main_left_polygon',rect(g['main_left']) if 'main_left' in g else None),
       'main_right_polygon':g.get('main_right_polygon',rect(g['main_right']) if 'main_right' in g else None),
       'steel_polygon':g.get('steel_polygon',rect(g['yoke'])),
       'main_left_direction_xz':c['magnet']['main_left_direction_xz'],'main_right_direction_xz':c['magnet']['main_right_direction_xz'],
       'full_components_xz':rec['full_components_xz'], 'ROI':roi}
 s.update(inner_count=count,z_mm=roi['center_mm'][1],tilt_deg=abs(g.get('main_rotation_deg',[0])[0]),yoke_mm=-g['yoke'][1],
          mean_floor_mT=rec.get('mean_field_lower_bound_T',None),slope_weight=roi.get('slope_weight',None),
          center_saved_T=rec.get('center_Bmag_T',rec.get('B_native_T')),ndof_saved=rec.get('ndof',v.get('ndof')),
          mean_saved_T=rec.get('mean_B_T'),total_RMS_saved_ppm=rec.get('total_CV_ppm',rec.get('RMS_ppm')),
          final_selection=rec.get('selection','Final cold adopted parameters' if s['kind']=='height' else 'Saved last best completed feasible checkpoint'),
          initialization='左向き' if 'leftinit' in str(src) else '元記録参照',axis_zmax_mm=100 if roi['center_mm'][1]>70 else 76)
 if s['mean_floor_mT'] is not None:s['mean_floor_mT']*=1000
 if s['kind']=='height':
  s['label']=f'{count}個・外側{s["tilt_deg"]:g}度・ヨーク{s["yoke_mm"]:g}mm'
  q=src/'results/final_ROI_base.npz';audit[str(q)]={'sha256':sha(q),'bytes':q.stat().st_size};shutil.copy2(q,dst/'original_ROI_quadrature.npz')
  s['mean_saved_T']=v['ROI_metrics'][1]['ROI_mean_Bmag_T'];s['total_RMS_saved_ppm']=v['ROI_metrics'][1]['ROI_RMS_mean_ppm']
  s['height_upper_mm']=90 if 'upper90' in src.name else 70
  op=read(src/'results/optimizer_result.json');(dst/'original_optimizer.json').write_text(json.dumps(op,ensure_ascii=False,indent=2))
 else:
  opath=src/'results/optimizer_result.json'
  if opath.exists():
   op=read(opath);s['optimizer_stop_reason']=op.get('stop_reason',op.get('termination_reason',None));s['optimizer_success']=op.get('solver_success',None)
 (dst/'geometry.json').write_text(json.dumps(geom,ensure_ascii=False,indent=2));shutil.copy2(src/'config/case.json',dst/'original_case.json');shutil.copy2(src/s['validation'],dst/'original_validation.json')
 cases.append(s)
exclusions=[]
for d in sorted(OLD.iterdir()):
 if not d.is_dir() or any(str(d)==s['source'] for s in spec):continue
 if '3D' in d.name:reason='3D評価／3D検討。2D最適化カタログとは別扱い'
 elif 'fixedROI' in d.name:reason='42個z44の準備／途中経過。同一条件のEC2最終検証解C08を採用'
 elif d.name.startswith('A60'):reason='設定で主磁石10×10mm、またはその派生・準備。20×20mm対象外'
 elif 'main20x10' in d.name:reason='主磁石20×10mmで対象外'
 elif d.name.startswith(('A40','A50')):reason='A40/A50系列の旧小型主磁石モデル。20×20mm対象外'
 else:reason='画像受領／移管／性能試験／報告の補助フォルダ。独立した最適化最終結果ではない'
 exclusions.append({'source':str(d),'reason':reason})
for d in sorted(W.glob('ec2*')):
 if d.name in [x[0] for x in new]:continue
 exclusions.append({'source':str(d),'reason':'性能試験または10度変更の準備・中止枝。採用済の独立最終条件と重複しないよう除外'})
(ROOT/'cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2));(ROOT/'source_hashes_before.json').write_text(json.dumps(audit,indent=2))
(ROOT/'scope_and_exclusions.json').write_text(json.dumps({'roots':[str(OLD),str(W)],'included':len(cases),'deduplication':'One adopted final per independent condition; mesh/far-boundary validation branches omitted. 42magnet z44 local continuation deduplicated against final EC2 result.','excluded':exclusions},ensure_ascii=False,indent=2))
print(json.dumps([{'id':s['id'],'label':s['label'],'z':s['z_mm'],'kind':s['kind']} for s in cases],ensure_ascii=False))
