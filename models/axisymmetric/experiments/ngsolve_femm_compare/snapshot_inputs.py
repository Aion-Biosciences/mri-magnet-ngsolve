"""Read-only snapshot of completed FEMM artifacts; never imports FEMM/COM."""
from pathlib import Path
import hashlib,json,re,shutil,time

ROOT=Path(r'C:\Users\shiro\Documents\Codex\2026-10-12\task\FemmOpt_one_sided')
OUT=Path(__file__).parent/'inputs'
OUT.mkdir(exist_ok=True)
audit=[]
def copy(src,dst):
    b=src.read_bytes(); dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(b)
    audit.append({'source':str(src),'snapshot':str(dst.relative_to(OUT)), 'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})

cases=[('D80_H40_flat','D80_H40_flat5_ppm100_20261018','initial','verification','initial_baseline'),('D50_H25_best','H25_D10_T3_ppm100_20261018','best','verification_mesh_x0.25','best_fine')]
for name,run,shape,ver,readback in cases:
    src=ROOT/'runs'/run;dst=OUT/name;dst.mkdir(exist_ok=True)
    for f in ['manifest.json','final_validation.json',f'{shape}_model.fem',f'{shape}.json' if shape=='initial' else 'best_so_far.json']:
        copy(src/f,dst/f)
    if shape=='best':copy(src/'best_profile_49.csv',dst/'profile.csv')
    for n in [24,96,192]:copy(src/ver/f'{readback}_readback_{n}x{n}.csv',dst/f'femm_{n}.csv')
    if shape=='best':
        copy(src/'verification'/'best_fine_readback_192x192.csv',dst/'femm_mesh05_192.csv')
        copy(src/'verification'/'best_baseline_readback_192x192.csv',dst/'femm_mesh10_192.csv')
        copy(src/ver/'mesh_x0.25'/'model.fem',dst/'fine_model.fem')
    val=json.loads((src/'final_validation.json').read_text())
    ref=val['initial' if shape=='initial' else 'best_fine']
    (dst/'reference.json').write_text(json.dumps({'name':name,'H_mm':40 if shape=='initial' else 25,'radius_mm':40 if shape=='initial' else 25,'center_Br_T':ref['center_Br_T'],'center_Bz_T':ref['center_Bz_T'],'center_Bmag_T':ref['center_Bmag_T'],'mesh_factor':1 if shape=='initial' else .25,'reference_metrics':{str(n):ref[f'{n}x{n}'] for n in [24,96,192]},'ans_source':ref['ans']},indent=2))
for f in ['one_sided.py','one_sided_objective.py','ppm_optimizer.py','shape.py','adapters/single_femm_evaluator.py','adapters/femm_geometry_builder.py']:
    copy(ROOT/'src'/'femm_pole_opt'/f,OUT/'source'/f)
(OUT/'audit.json').write_text(json.dumps(audit,indent=2))
print(json.dumps({'files':len(audit),'bytes':sum(x['bytes'] for x in audit)}))
