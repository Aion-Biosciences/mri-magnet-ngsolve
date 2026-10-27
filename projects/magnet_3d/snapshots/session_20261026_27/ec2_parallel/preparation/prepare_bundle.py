"""Create a new, explicit-input snapshot. Never writes to the source experiments."""
import ast, csv, hashlib, json, shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SOURCE_ROOT=Path(r'C:\Users\shiro\Documents\Codex\2026-10-20\task-3')
S3=SOURCE_ROOT/'A80_3D_depth80_fixed42_upper90_20261025_134020'
S2=SOURCE_ROOT/'A80_main20x20_out15_wedges_yoke12_42inner_sym21_stationary_height43_upper90_20261025_080013'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def main():
    case=ROOT/'case'
    if case.exists(): raise SystemExit('Refusing to overwrite existing case snapshot')
    entries=[]
    def copy(src,dst):
        before=sha(src);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
        assert before==sha(src)==sha(dst)
        entries.append(dict(source=str(src),copy=str(dst.relative_to(ROOT)),sha256=before,bytes=src.stat().st_size))
    for rel in ['code/forward3d.py','code/geometry3d.py','code/material_inverse.py','code/test_fixed_design.py',
                'config/case3d.json','config/environment.json','inputs_2d/material_law.py','inputs_2d/best.json',
                'inputs_2d/layout.json','README.md']:
        copy(S3/rel,case/rel)
    for name in ['mesh.vol','geometry.json']:
        copy(S3/'runs/same_mesh_p4_L480'/name,case/'runs/reference_mesh'/name)
    for name in ['result.json','settings.json','Newton_history.json','ROI90.npz','potential.sol']:
        copy(S3/'runs/same_mesh_p4_L480'/name,ROOT/'reference/p4'/name)
    copy(S3/'runs/coarse_p3_L480/result.json',ROOT/'reference/p3/result.json')
    for rel in ['code/optimize_height.py','code/height_engine.py','code/symmetry.py','code/stationary_fit.py',
                'config/trial.json','README.md']:
        copy(S2/rel,ROOT/'reference/2d'/rel)
    (case/'validation').mkdir()
    dump(ROOT/'source_manifest.json',entries)
    result=json.loads((ROOT/'reference/p4/result.json').read_text())
    with (ROOT/'reference_timing.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['machine','case','phase','seconds','EC2_measurement'])
        for key,value in result['timing_s'].items():w.writerow(['Deer original','depth80_p4_same_mesh_L480',key,value,False])
    dump(ROOT/'baseline_contract.json',{
        'status':'prepared_not_reproduced_on_EC2','source_case':S3.name,'degree':4,'DOF':1113497,
        'elements':104070,'mesh_sha256':sha(case/'runs/reference_mesh/mesh.vol'),
        'config_sha256':sha(case/'config/case3d.json'),'state':'zero for cold PDE solve',
        'mesh_semantics':'p4 reference was mesh-load + cold PDE, NOT new mesh generation',
        'reference_center_mT':result['center_Bnorm_mT'],'reference_ROI90':result['ROI90'],
        'reference_seconds':result['Python_entry_total_s'],'reference_machine':'Deer; not an EC2 timing',
        'nonlinear_relative_residual_limit':1e-12,
        'initial_reproduction_gates':{'relative_center_difference':1e-5,'relative_ROI_mean_difference':1e-5,'absolute_CV_ppm_difference':1.0},
        'gate_role':'Provisional strict cross-platform reproduction diagnostic; stop/investigate on failure, not a discretization-error certificate',
        'physics_unchanged':True,'original_source_manifest':'source_manifest.json'})
    for e in entries:assert sha(Path(e['source']))==e['sha256']
    print(json.dumps({'files_copied':len(entries),'bytes':sum(e['bytes'] for e in entries),'source_hashes_unchanged':True}))

if __name__=='__main__':main()
