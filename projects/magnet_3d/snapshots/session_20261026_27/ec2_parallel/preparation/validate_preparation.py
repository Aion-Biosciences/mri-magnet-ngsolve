"""Validate design mapping and finite-difference formulas without launching a FEM solve."""
import json, math
from pathlib import Path
from fd_plan import ROOT, load, feasible, stencil, candidate, apply_components, make_plan
from prepare_bundle import sha

cfg=load(ROOT/'case/config/case3d.json');best=load(ROOT/'case/inputs_2d/best.json');q=best['components_xz']
regenerated=apply_components(cfg,q)
max_br_error=max(abs(a-b) for n in cfg['magnets'] for a,b in zip(cfg['magnets'][n]['Br_xyz_T'],regenerated['magnets'][n]['Br_xyz_T']))
assert max_br_error<5e-15
for key in cfg:
    if key!='magnets':assert cfg[key]==regenerated[key]
for key in ['mag_left','mag_right']:assert cfg['magnets'][key]==regenerated['magnets'][key]
assert len(cfg['source_case']['symmetry']['pairs'])==21
plan=make_plan(cfg,best,[1e-3,3e-4,1e-4])
worst=0.0
for batch in plan['batches']:
    assert len(batch['jobs'])==84
    for j in batch['jobs']:
        assert feasible(j['components'])
        changes=[i for i,(a,b) in enumerate(zip(q,j['components'])) if a!=b]
        assert changes==[j['variable']]
        c=apply_components(cfg,j['components'])
        changed=[n for n in c['magnets'] if c['magnets'][n]['Br_xyz_T']!=regenerated['magnets'][n]['Br_xyz_T']]
        assert len(changed)==2 and all(n.startswith('mag_inner_') for n in changed)
    for d in batch['derivatives']:
        h,offsets,weights,kind=stencil(q,d['variable'],batch['requested_h'])
        for degree,expected in [(0,0.),(1,1.),(2,0.)]:
            error=abs(sum(w*(k*h)**degree for w,k in zip(weights,offsets))-expected)
            worst=max(worst,error);assert error<1e-10
# Actual disk boundary: outward steps must not be clipped/projected.
edge=[0.]*42;edge[0]=3.
h,offsets,weights,kind=stencil(edge,0,.01)
assert kind=='one_sided' and offsets==[0,-1,-2]
assert all(feasible(candidate(edge,0,k*h)) for k in offsets)
for degree,expected in [(0,0.),(1,1.),(2,0.)]:
    assert abs(sum(w*(k*h)**degree for w,k in zip(weights,offsets))-expected)<1e-10
manifest=load(ROOT/'source_manifest.json')
for e in manifest:
    assert sha(Path(e['source']))==e['sha256']==sha(ROOT/e['copy'])
report={'passed':True,'max_baseline_remanence_reconstruction_error_T':max_br_error,
        'preserved_geometry_materials_main_magnets':True,'finite_difference_candidates_checked':252,
        'only_intended_two_paired_magnets_changed':True,'second_order_polynomial_stencils_passed':True,
        'inward_stencil_at_strength_3_boundary_passed':True,'source_files_hash_verified':len(manifest),
        'PDE_solves_run':0,'limitations':'No PDE gradient, EC2 reproducibility, Linux execution or speedup validated.'}
(ROOT/'preparation_validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
print(json.dumps(report))
