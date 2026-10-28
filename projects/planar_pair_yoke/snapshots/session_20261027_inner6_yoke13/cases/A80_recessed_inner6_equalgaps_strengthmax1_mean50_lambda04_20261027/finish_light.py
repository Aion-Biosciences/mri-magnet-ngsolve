"""One figure and compact evidence. No FEM solve, optimization or extra diagnostics."""
from pathlib import Path
import json,csv,hashlib,zipfile,datetime,sys,argparse,math,ast
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
R=Path(__file__).resolve().parent;O=R/'output';sys.path.insert(0,str(R/'code'))
from case_spec import layout
from roundoff_gate import accepted
def read(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
c=read(R/'config/case.json');o=read(R/'config/optimization.json')
assert c['strengths']['inner_bounds']==[0.,1.] and o['strength_bounds']==[0.,1.]
assert c['ROI']['slope_weight']==o['slope_weight']==.4
a=argparse.ArgumentParser();a.add_argument('mode',choices=['figure','package']);a=a.parse_args()
b=read(R/'validation/base/results/validation.json')
assert b['mean_B_T']>=.050 and max(b['strengths'])<=1.+1e-12
if a.mode=='figure':
 data=np.load(R/'validation/base/results/field_map.npz');x,z,v=data['x_mm'],data['z_mm'],data['vectors'];m=np.linalg.norm(v,axis=-1)*1000
 fig,ax=plt.subplots(figsize=(11,8.2),layout='constrained')
 im=ax.pcolormesh(x,z,m,shading='auto',cmap='turbo',norm=LogNorm(1,3000),rasterized=True)
 ax.streamplot(x[0],z[:,0],v[...,0],v[...,1],color='white',density=(3.6,3.0),linewidth=.35,arrowsize=.45,minlength=.08,broken_streamlines=True,zorder=3)
 g=c['geometry_mm']
 for s in layout(c)['solids']:
  p=np.asarray(s['vertices_mm']);ax.add_patch(Polygon(p,fc='none',ec='#141820',lw=.75,zorder=5))
  name=s['name'];d=None
  if name.startswith('mag_inner'):
   j=int(name.rsplit('_',1)[1]);strength=b['strengths'][j]
   if strength<=1e-6:continue
   th=np.deg2rad(b['angles_deg'][j]);d=np.array([np.cos(th),np.sin(th)]);length=min(g['inner_sizes_mm'][j]*.8,1.2+1.1*strength)
  elif name.startswith('mag_'):
   d=np.array(c['magnet']['main_left_direction_xz' if name=='mag_left' else 'main_right_direction_xz']);length=5
  if d is not None:
   center=p.mean(axis=0);vec=d*length;ax.arrow(*(center-vec/2),*vec,width=.10,head_width=.60,color='#101318',length_includes_head=True,zorder=7)
 ax.add_patch(Ellipse((0,35),15,3,fc='none',ec='#ff3bae',lw=1.8,zorder=8))
 fig.colorbar(im,ax=ax,label='|B| (mT), logarithmic 1-3000',shrink=.85,extend='both')
 ax.set(xlim=(-47,47),ylim=(-10,55),aspect='equal',xlabel='x (mm)',ylabel='z above central yoke top (mm)')
 ax.set_title('Recessed yoke | Equal gaps 2.2 mm | Main 20 x 10 mm, outward 10 deg | Inner strength 0-1\nROI 15 x 3 mm at z=35 mm | Mean >=50 mT | Slope weight 0.4',fontsize=12)
 fig.supxlabel('Center %.6f mT | Mean %.6f mT | gx %.3g, gz %.6f T/m\nRMS: detrended %.2f ppm | mean-removed %.2f ppm | weighted %.2f ppm\nPink ellipse: ROI | Fine white curves: actual B direction | Planar 2D infinite depth'%(b['center_Bmag_T']*1000,b['mean_B_T']*1000,b['gx_T_per_m'],b['gz_T_per_m'],b['residual_RMS_ppm'],b['RMS_ppm'],b['weighted_RMS_ppm']),fontsize=9)
 path=O/'field_streamlines_equalgaps_strengthmax1_lambda04.png';fig.savefig(path,dpi=220);plt.close(fig)
 save(O/'figure_metadata.json',dict(sha256=sha(path),bytes=path.stat().st_size,source_validation=str(R/'validation/base/results/validation.json'),source_validation_sha256=sha(R/'validation/base/results/validation.json'),visual_review_pending=True,style=read(R/'reference/style_reference.json')))
 print(json.dumps({'figure':str(path),'center_mT':b['center_Bmag_T']*1000,'mean_mT':b['mean_B_T']*1000,'weighted_RMS_ppm':b['weighted_RMS_ppm']}))
else:
 assert read(O/'figure_metadata.json')['visual_review_pending'] is False
 opt=read(R/'results/optimizer_result.json');sel=read(R/'results/selected_candidate.json')
 v={k:read(R/'validation'/k/'results/validation.json') for k in ['base','refined','expanded']}
 checks={}
 for k,d in v.items():
  assert d['slope_weight']==.4 and d['denser_quadrature_metrics']['slope_weight']==.4
  assert math.isclose(d['weighted_objective'],(d['residual_variance_T2']+.4*d['slope_variance_T2'])/d['mean_B_T']**2,rel_tol=1e-12)
  state=d['state_solve'];assert d['mean_B_T']>=.05 and min(d['strengths'])>=-1e-12 and max(d['strengths'])<=1.+1e-12
  assert state['final_relative_residual']<2e-14 or (state.get('roundoff_limited_accepted',False) and accepted(state['roundoff_evidence']))
  checks[k]=dict(mean_mT=d['mean_B_T']*1000,center_mT=d['center_Bmag_T']*1000,margin_mT=(d['mean_B_T']-.05)*1000,weighted_RMS_ppm=d['weighted_RMS_ppm'],residual_RMS_ppm=d['residual_RMS_ppm'],RMS_ppm=d['RMS_ppm'],gx_T_m=d['gx_T_per_m'],gz_T_m=d['gz_T_per_m'],mean_difference_mT=(d['mean_B_T']-b['mean_B_T'])*1000,weighted_difference_ppm=d['weighted_RMS_ppm']-b['weighted_RMS_ppm'],residual=state['final_relative_residual'],ndof=d['ndof'])
 for k,d in v.items():
  checks[k]['original_FEM_target_met']=d['state_solve']['final_relative_residual']<2e-14
  checks[k]['roundoff_limited_accepted']=d['state_solve'].get('roundoff_limited_accepted',False)
  checks[k]['roundoff_evidence']=d['state_solve'].get('roundoff_evidence')
 assert abs(b['mean_B_T']-sel['record']['mean_B_T'])<1e-12 and abs(b['weighted_RMS_ppm']-sel['record']['weighted_RMS_ppm'])<1e-6
 initial=read(R/'results/initial_metrics.json')
 metrics=['center_Bmag_T','mean_B_T','gx_T_per_m','gz_T_per_m','residual_RMS_ppm','slope_RMS_ppm','RMS_ppm','weighted_RMS_ppm','weighted_objective']
 summary=dict(status='COMPLETE_VALIDATED',case=str(R),initial={k:initial[k] for k in metrics},final={k:b[k] for k in metrics},slope_norm_T_m=math.hypot(b['gx_T_per_m'],b['gz_T_per_m']),initial_condition='Previous up1.5lambda0.4 final angles, strengths clipped to1; new equalgap cold field',mean_lower_bound_T=.050,strength_bounds=[0.,1.],iterations=opt['callback_iterations'],evaluations=opt['objective_evaluations'],stop_reason=opt['stop_reason'],strict_KKT_passed=opt['solver_success'],optimizer_KKT=opt['KKT'],scipy_success=opt['scipy_success'],practical_termination=opt['practical_termination'],checks=checks,cold_warm_mean_difference_T=b['mean_B_T']-sel['record']['mean_B_T'],cold_warm_weighted_RMS_difference_ppm=b['weighted_RMS_ppm']-sel['record']['weighted_RMS_ppm'],equal_gaps_and_strength_cap_changed=True,regular_FD_check=False,extra_saturation_diagnosis=False,PDF=False,EC2=False,Git=False,model_limitations=['Planar2D infinite depth','Provisional ma2015 steel law with unchanged extrapolation','Strength is source multiplier, not assurance of realizable N40 grade','Not a proof of global optimality'])
 if (R/'results/feasibility_restoration.json').exists():summary['feasibility_restoration']=read(R/'results/feasibility_restoration.json')
 previous=read(R/'reference/previous_summary.json')['final']
 summary['slope_weight']=.4
 summary['common_metric_comparison']={'previous_lambda':.4,'current_lambda':.4,'previous':{k:previous[k] for k in metrics},'current':{k:b[k] for k in metrics},'note':'Both caseslambda0.4, but geometry AND strength cap changed; differences cannot be attributed to only one change. New-geometry initial/final comparison recorded separately.','both_designs_weighted_RMS_at_lambda04_ppm':{'previous':math.sqrt(previous['residual_RMS_ppm']**2+.4*previous['slope_RMS_ppm']**2),'current':b['weighted_RMS_ppm']}}
 summary['selection_limitation']='Best completed feasible state including inherited initial point; no global optimality claim.'
 assert not initial['mean_field_feasible'] or b['weighted_objective']<=initial['weighted_objective']+1e-12
 summary['same_lambda04_initial_final']={'initial_weighted_RMS_ppm':initial['weighted_RMS_ppm'],'final_weighted_RMS_ppm':b['weighted_RMS_ppm'],'relative_J_improvement':1-b['weighted_objective']/initial['weighted_objective'],'initial_feasible':initial['mean_field_feasible'],'no_worse_than_initial':b['weighted_objective']<=initial['weighted_objective']+1e-12}
 summary['starting_agreement']=read(R/'results/starting_agreement.json')
 save(O/'FINAL_SUMMARY.json',summary)
 rows=[]
 for j,((x,z),size) in enumerate(zip(c['geometry_mm']['inner_centers_xz_mm'],c['geometry_mm']['inner_sizes_mm'])):
  rows.append(dict(id=j+1,x_mm=x,z_mm=z,size_mm=size,initial_source_x=initial['full_components_xz'][j],initial_source_z=initial['full_components_xz'][j+6],strength=b['strengths'][j],angle_deg_from_right=b['angles_deg'][j]%360 if b['strengths'][j]>1e-6 else None,source_x=b['full_components_xz'][j],source_z=b['full_components_xz'][j+6]))
 with (O/'final_magnets.csv').open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 with (O/'metrics.csv').open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.writer(f);w.writerow(['case']+metrics)
  for name,d in [('initial',initial)]+list(v.items()):w.writerow([name]+[d[k] for k in metrics])
 for p in list(R.glob('*.py'))+list((R/'code').glob('*.py')):ast.parse(p.read_text(encoding='utf8'))
 src=read(R/'reference/source_case_hashes.json');assert all(sha(Path(src['root'])/x['path'])==x['sha256'] for x in src['files'])
 preview=read(R/'reference/preview_hashes.json');assert all(sha(Path(preview['root'])/x['path'])==x['sha256'] for x in preview['files'])
 files=[dict(path=p.relative_to(R).as_posix(),size=p.stat().st_size,sha256=sha(p)) for p in sorted(R.rglob('*')) if p.is_file() and p.name not in ['LOCAL_FILES_SHA256.json','FINAL_COMPLETION.json','reproduce_equalgaps_strengthmax1_lambda04_light.zip']]
 save(R/'LOCAL_FILES_SHA256.json',dict(root=str(R),files=files,heavy_data_policy='Meshes .vol, saved fields .sol, dense map .npz retained locally with hashes; excluded from light ZIP'))
 package=[p for p in R.glob('*.py')]+[R/'README_REPRODUCE.txt',R/'LOCAL_FILES_SHA256.json']
 for sub in ['code','config','results','reference','output']:
  package += [p for p in (R/sub).rglob('*') if p.is_file() and p.suffix in ['.py','.json','.csv','.txt','.png']]
 for k in ['base','refined','expanded']:package.append(R/'validation'/k/'results/validation.json')
 zp=O/'reproduce_equalgaps_strengthmax1_lambda04_light.zip'
 with zipfile.ZipFile(zp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as zf:
  for p in sorted(set(package)):zf.write(p,p.relative_to(R).as_posix())
 with zipfile.ZipFile(zp) as zf:
  assert zf.testzip() is None
  for p in set(package):assert hashlib.sha256(zf.read(p.relative_to(R).as_posix())).hexdigest()==sha(p)
 assert zp.stat().st_size<10_000_000
 save(R/'FINAL_COMPLETION.json',dict(status='LOCAL_COMPLETE_LIBRARY_PENDING',files_verified=len(files),source_files_unchanged=len(src['files']),zip_files=len(set(package)),zip_bytes=zp.stat().st_size,zip_sha256=sha(zp),utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
 print(json.dumps(dict(summary=summary,files_verified=len(files),zip_bytes=zp.stat().st_size),indent=2))

