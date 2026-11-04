"""Read-only source/diagnostic assessment; no solve, assembly, or threshold change."""
import hashlib,json
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1]
R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1'
def block(path):
 s=path.read_text(encoding='utf8');a=s.index('    void AddMatrix (');i=s.index('{',a);level=1;j=i+1
 while level:
  if s[j]=='{':level+=1
  elif s[j]=='}':level-=1
  j+=1
 return s[a:j]
cached=R/'code/cache_bddc.cpp';upstream=R/'code/cache_bddc_upstream.cpp'
a,b=block(cached),block(upstream)
assert a==b,'Inspect numerical differences before making the unchanged-algebra claim'
gpu=R/'code/gpu_assembly.py';s=gpu.read_text(encoding='utf8')
assert 'mats[e*ND*ND+j*ND+i]' in s
ext=R/'code/gpu_assembly_ext.cpp';t=ext.read_text(encoding='utf8')
assert 'IterateElements(*fes,VOL' in t and 'pre->AddElementMatrix(dn,m,ei,lh)' in t
result=dict(assessed_utc=datetime.now(timezone.utc).isoformat(),
 cached_BDDC_AddMatrix_identical_to_bundled_upstream=True,
 algebra_sha256=hashlib.sha256(a.encode()).hexdigest(),
 numerical_operations=['CalcInverse(d)','he = -d*c','a += b*he'],
 GPU_element_integration='One computed triangular value is written identically to both mirrored entries; not separately evaluated upper/lower products.',
 BDDC_element_coloring='Uses NGSolve IterateElements coloring; source already avoids concurrent contribution writes on shared DOFs.',
 facts=['Saved coarse CSR independently reproduces the original 1e-12 guard failure.',
 'Worst DOF-pair support contains an air tetrahedron of normalized quality 0.00401565 and edge Jacobian condition 11487.5.',
 'Local pre/post-elimination matrices were not captured in this failed run.'],
 hypothesis='Roundoff in local inversion/Schur complement of an ill-conditioned thin element is plausible, but not established causally by saved coarse CSR/support localization alone.',
 confirmed_implementation_defect=False,root_cause_resolved=False,safe_repair_validated=False,
 restart_performed=False,
 decision='Do not resume optimization without a causally demonstrated repair and regression. Keep independently validated trial33 as provisional, not a converged optimum.',
 next_investigation='In a separate diagnostic run capture pre/post local BDDC matrices for the implicated supports on the exact failed mesh, compare GPU/stock assembly and stable local solves, then regress any demonstrated fix. A remesh or solver-algebra change without this evidence is not treated as a repair.',
 guard_threshold=1e-12,threshold_relaxed=False,unconditional_symmetrization=False,
 new_field_solves=0,new_matrix_assemblies=0,numerical_code_modified=False,
 sources=[dict(path=str(p.relative_to(P)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (cached,upstream,gpu,ext)])
(R/'validation/safe_restart_assessment.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(result,indent=2))
