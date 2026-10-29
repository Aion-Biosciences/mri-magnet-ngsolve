"""Catalog inventory and saved-state metrics; never solves a PDE."""
from pathlib import Path
import json, hashlib, shutil, csv
import numpy as np
R=Path(__file__).resolve().parent; W=R.parent
T=Path('C:/Users/shiro/Documents/Codex/2026-10-20/task-3')
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
sources={};cases=[]
def remember(p):sources[str(p)]={'sha256':sha(p),'bytes':p.stat().st_size}
def fit(points,values,weights,center_z):
 w=weights/weights.sum();b=np.linalg.norm(values,axis=1);mean=w@b
 A=np.column_stack([np.ones(len(b)),points[:,0]*.001,(points[:,2]-center_z)*.001])
 coef=np.linalg.lstsq(A*np.sqrt(w[:,None]),b*np.sqrt(w),rcond=None)[0]
 residual=b-A@coef;slope=A[:,1:]@coef[1:];slope-=w@slope
 rv=w@residual**2;sv=w@slope**2;tv=w@(b-mean)**2
 assert abs(rv+sv-tv)<max(tv*1e-9,1e-20)
 return dict(mean_mT=float(mean*1000),gx_T_m=float(coef[1]),gz_T_m=float(coef[2]),
  residual_RMS_ppm=float(np.sqrt(rv)/mean*1e6),total_RMS_ppm=float(np.sqrt(tv)/mean*1e6),
  residual_RMS_mT=float(np.sqrt(rv)*1000),total_RMS_mT=float(np.sqrt(tv)*1000),
  slope_RMS_ppm=float(np.sqrt(sv)/mean*1e6),slope_RMS_mT=float(np.sqrt(sv)*1000),
  weighted_RMS_ppm=None,slope_weight=None,affine_identity_error_T2=float(rv+sv-tv))
for i,(depth,tag) in enumerate([(60,'refined_p4_L480'),(80,'same_mesh_p4_L480')],1):
 s=next(T.glob(f'A80_3D_depth{depth}_fixed42_upper90_*'));cfgp=s/'config/case3d.json';cfg=read(cfgp)
 d=s/'runs'/tag;rr=read(d/'result.json');q=np.load(d/'ROI90.npz')
 m=fit(q['points_mm'],q['B_T'],q['weights'],90);m['center_mT']=rr['center_Bnorm_mT'] if 'center_Bnorm_mT' in rr else rr.get('center_mT')
 # Retain the actual keys in the source; no substitution of local gradient for affine fit.
 if m['center_mT'] is None:m['center_mT']=float(np.linalg.norm(rr['center_Bxyz_mT']))
 old=rr.get('ROI90',rr.get('ROI',{}));m['source_raw_RMS_ppm']=old.get('CV_ppm')
 if m['source_raw_RMS_ppm'] is not None:assert abs(m['total_RMS_ppm']-m['source_raw_RMS_ppm'])<1e-6
 m.update(nonlinear_residual=rr['nonlinear_relative_residual'],accuracy=dict(order=rr['order'],scale=rr['mesh_scale'],extent=rr['extent_mm']))
 ident=f'D{i:02d}';dest=R/'data'/ident;dest.mkdir(parents=True,exist_ok=True)
 write(dest/'config.json',cfg);write(dest/'metrics.json',m)
 for p in [cfgp,d/'result.json',d/'ROI90.npz',d/'mesh.vol',d/'potential.sol']:remember(p)
 checks=[]
 for rp in (s/'runs').glob('*/result.json'):
  cr=read(rp);remember(rp);checks.append(dict(run=rp.parent.name,order=cr['order'],extent_mm=cr['extent_mm'],mean_mT=cr['ROI90']['mean_mT'],CV_ppm=cr['ROI90']['CV_ppm'],residual=cr['nonlinear_relative_residual']))
 write(dest/'independent_saved_checks.json',checks)
 cases.append(dict(id=ident,label=f'42個配置・奥行{depth} mm',kind='3D固定評価',status='p4 / 次数照合済・外境界検証なし' if depth==60 else 'p4 / 外境界拡大で平均約+0.72%',
  source=str(s),field_folder=str(d),config_path=str(cfgp),metrics_path=str(d/'ROI90.npz'),
  depth_mm=depth,inner_count=42,yoke_mm=12,outer_deg=15,ROI_z_mm=90,ROI_width_mm=10,ROI_height_mm=2,
  yoke_style='旧くさび形状',mean_floor_mT=None,slope_weight=None,
  note='3D再最適化なし。内側磁化強度は旧設計の0～3。',map_pending=not(dest/'map.npz').exists()))
recent=[('D03','18個配置・3D初期評価','A80_main20x20_inner18_yoke12_3D_depth60_ROIz40_initial_20261029',False),
 ('D04','18個配置・z40最適化','A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz40_mean28_20261029',True),
 ('D05','18個配置・z35最適化','A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz35_mean28_fromz40_20261029',True)]
pending=[]
for ident,label,name,opt in recent:
 s=W/name;mp=s/('output/final_metrics.json' if opt else 'fit_result.json')
 if not mp.exists():pending.append(dict(id=ident,label=label,source=str(s),status='計算中・最終値未確定'));continue
 cp=s/('output/final_config.json' if opt else 'config/case3d.json');mapfile=s/('output/final_central_plane_map.npz' if opt else 'output/central_plane_map.npz')
 cfg=read(cp);m=read(mp);dest=R/'data'/ident;dest.mkdir(parents=True,exist_ok=True)
 write(dest/'config.json',cfg);write(dest/'metrics.json',m);shutil.copy2(mapfile,dest/'map.npz')
 for p in [cp,mp,mapfile]:remember(p)
 checks=None
 if opt:
  vp=s/'results/final_validation.json';remember(vp);checks=read(vp);write(dest/'validation.json',checks)
 corrected=bool(checks and checks.get('validation_margin_restoration'))
 termination=None
 if opt and (s/'results/optimization_result.json').exists():
  tp=s/'results/optimization_result.json';remember(tp);termination=read(tp).get('termination');write(dest/'optimizer_termination.json',termination)
 cases.append(dict(id=ident,label=label,kind='3D最適化' if opt else '3D初期評価',status=('補正後採用設計' if corrected else '採用設計')+' / p5 / 独立検証済' if opt else 'p4初期場 / 最適化前',
  source=str(s),config_path=str(cp),metrics_path=str(mp),depth_mm=60,inner_count=18,yoke_mm=12,
  outer_deg=cfg['outer_angle_deg'],ROI_z_mm=cfg['ROI']['center_mm'][1],ROI_width_mm=15,ROI_height_mm=3,
  yoke_style='切り下げ形状',mean_floor_mT=28 if opt else None,slope_weight=.4,
  note='実用終了。厳密KKT・大域最適を保証しない。' if opt else '2D採用解をそのまま3D評価。',optimizer_termination=termination,validation_angle_correction=corrected,map_pending=False))
for c in cases:
 if c['id']=='D05':
  c['status']='継続後採用 / p5 / 独立検証済'
  c['phase_note']='前半25反復は上限終了。最良可行点から継続5反復でSLSQP数値終了。厳密KKTは未証明。'
 cfg=read(R/'data'/c['id']/'config.json')
 mains=[s for s in cfg['layout']['solids'] if s['name'] in ['mag_left','mag_right','main_left','main_right']]
 assert len(mains)==2,(c['id'],[s['name'] for s in cfg['layout']['solids'][:4]])
 for s in mains:
  pts=np.asarray(s['vertices_mm']);edges=np.linalg.norm(np.roll(pts,-1,axis=0)-pts,axis=1);assert np.max(abs(edges-20))<1e-8,(c['id'],edges)
write(R/'cases.json',cases);write(R/'pending.json',pending);write(R/'source_hashes.json',sources)
write(R/'scope.json',dict(roots=[str(T),str(W)],included=[c['id'] for c in cases],pending=pending,
 excluded=[dict(pattern='A60_3D_*',reason='source_config geometry main_left/right shows10x10mm main magnets'),
 dict(pattern='A80_yoke13_* and thin20x10 families',reason='20x10mm main magnets, not requested20x20'),
 dict(pattern='A80_3D_depth80_fixed42_band10kHz_heightscan_*',reason='same saved p4 field as D02, different postprocessing ROI; no additional design'),
 dict(pattern='coarse/p-refined/outer-boundary runs',reason='same physical design, validations not duplicate catalog cards'),
 dict(pattern='2D-only cases',reason='no actual3D field')],new_FEM_solves=0,new_optimizations=0,
 definitions='b=norm(Bxyz), central y0 plane physical-area ellipse. Constant mean removed for both RMS; affine gx/gz removed only for residual RMS. Old objective weight not retroactively assigned.'))
print(json.dumps(dict(ready=len(cases),pending=len(pending),ids=[c['id'] for c in cases])))
