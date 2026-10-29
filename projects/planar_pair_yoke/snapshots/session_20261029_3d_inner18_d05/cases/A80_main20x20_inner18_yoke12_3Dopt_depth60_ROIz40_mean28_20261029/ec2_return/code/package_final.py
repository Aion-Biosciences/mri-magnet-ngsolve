from pathlib import Path
import json,csv,hashlib,zipfile,ast,math
R=Path(__file__).resolve().parents[1];O=R/'output';V=json.loads((R/'results/final_validation.json').read_text());m=V['reference'];base=json.loads((R/'baseline/fit_result.json').read_text());cfg=json.loads((O/'final_config.json').read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert V['all_mean_constraints_passed'] and all(q['mean_mT']>=28 for q in V['independent_checks'].values())
(O/'adopted_angles.json').write_text(json.dumps(dict(
 source='results/final_validation.json:adopted_design',
 angles10_rad=cfg['angles10_rad'],angles10_deg=[math.degrees(x) for x in cfg['angles10_rad']],
 order='nine symmetric inner-pair angles, then symmetric outer tilt',
 mean_floor_mT=28.,geometry_guard=cfg['geometry_guard'],
 change_from_raw_endpoint_deg=V['angle_change_from_raw_deg'],
 note='These are the adopted parameters used for all final plots and independent checks. selected_candidate.json is the raw search checkpoint.'
),indent=2),encoding='utf8')
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
with (O/'initial_final_comparison.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['metric','initial_p4','final_cold_p4','final_p5_independent','change_same_p4','p5_minus_final_p4','unit'])
 cold=V['independent_checks']['cold']
 for k,u in [('center_mT','mT'),('mean_mT','mT'),('gx_T_m','T/m'),('gz_T_m','T/m'),('residual_RMS_ppm','ppm'),('residual_RMS_mT','mT'),('total_RMS_ppm','ppm'),('total_RMS_mT','mT'),('slope_RMS_ppm','ppm'),('slope_RMS_mT','mT'),('weighted_RMS_ppm','ppm')]:w.writerow([k,base[k],cold[k],m[k],cold[k]-base[k],m[k]-cold[k],u])
with (O/'final_magnets.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['material','center_x_mm','center_z_mm','Br_x_T','Br_y_T','Br_z_T','strength','magnetization_angle_deg'])
 for p in cfg['layout']['solids']:
  n=p['name']
  if n=='steel':continue
  b=cfg['magnets'][n]['Br_xyz_T'];pts=p['vertices_mm'];w.writerow([n,sum(v[0] for v in pts)/len(pts),sum(v[1] for v in pts)/len(pts),*b,1,math.degrees(math.atan2(b[2],b[0]))])
remote='/mnt/ngsolve/experiments/'+R.name
heavy=[]
for p in (R/'ec2_return').rglob('*'):
 if p.is_file() and p.suffix in ['.vol','.sol','.npz']:
  heavy.append(dict(local_path=str(p.resolve()),remote_path=remote+'/'+p.relative_to(R/'ec2_return').as_posix(),bytes=p.stat().st_size,sha256=sha(p)))
(O/'heavy_data_index.json').write_text(json.dumps(heavy,indent=2),encoding='utf8')
reason=json.loads((R/'results/optimization_result.json').read_text())['termination']
note=f'''Constrained 3D optimization, 20x20mm main magnets +18 inner magnets
Depth60mm, central y=0 ROI ellipse15x3mm at z40mm, fixed central yoke topz0.
Mean|B| >=28mT is a per-case area-mean constraint, not center or volume mean.
config/experiment.json and output/final_config.json define this3D28mT constraint.
The inherited geometry_template retains source2D metadata (including its60mT floor)
only as provenance; that source floor is not the constraint used in this3D run.
J=(area mean affine residual squared +0.4*slope variance)/area mean(|B|)^2.
Ten symmetric angles:9 inner pairs +1 outer tilt; all strengths1; centers fixed.
Outer7deg..asin(.45), yoke central thickness12mm, edge>=3mm, polygon gaps>=.5mm.
Outer geometry and magnetization follow the exact inherited coupled recessed cut.
Initial source: corrected final 2D adopted design, then independently solved3D.
The initial3D field was reused exactly; no previous20x10mm design was substituted.
FEM: H1 scalar potential, original ma2015 H(B) + vacuum_c1 0.05T tail.
NGSolve6.2.2608/Python3.11.17, BLAS1, up to6 separate16-thread workers.
No state-dependent tangent/preconditioner is shared across different geometries.
Newton relative tolerance1e-12; unconverged fields are rejected.
Optimization uses feasible one-sided0.25deg (or reduced for geometry) finite differences.
Line-search objective values and derivative batches are separate; angle scale0.1rad.
The initial combined-function phase and its costly rejected trial are retained in phase_archive.
A subsequent scaled-variable phase omitted the objective-gradient chain-rule factor0.1.
That optimizer-only defect caused unnecessary line-search evaluations; it was corrected and
verified by a quadratic regression (maximum gradient error1.831e-9) before continuing.
All field evaluations retained from these phases independently met the same FEM residual criteria.
Callback iteration records are SLSQP major-iteration trial points, not necessarily finally
accepted line-search points. Best-feasible checkpoints are selected from converged fields.
Actual termination: {reason}
Strict KKT and global optimality are not certified.
Independent cold p4, p5 accuracy, and doubled outer-boundary checks are saved separately.
Final map/CSV use the p5 independent field on the adopted parameters.
For a subsequent warm start use output/adopted_angles.json, not the raw selected_candidate.json.
Any angular feasibility margin restoration is explicit in final_validation.json.
The raw practical endpoint was on the28mT boundary. The adopted design uses
a minimum-angular-displacement projection with a linear mean prediction, exact
polygon clearance constraints, then three fresh converged FEM validations.
The first interpolation-to-initial attempt is retained as superseded_large_margin;
its unnecessarily large change was rejected and is NOT used for final outputs.
Physical mean lower bound remains28mT; a numerical margin is not a relaxed constraint.
Height scans move the same15x3mm ROI throughz25..55, every1mm, on ONE final field.
Only z40 was optimized. Axis derivatives are local d|B|/dz, not ROI affine gz.
All RMS subtract the constant area mean; detrended RMS additionally removes affine slope.
Map white streamlines follow(Bx,Bz) on y=0, not complete3D field lines.
Provisional steel input is not measured for a purchased lot; high-field tail extrapolates.
Full per-evaluation meshes/potentials remain on EC2 and Deer; see heavy_data_index.json.
SSH credentials, transport helpers and Library receipts are excluded from this ZIP.
Read status.json for numerical events and heartbeat.json for liveness/worker Newton updates.
Rerun only in a new isolated directory, with config/code/inputs_2d/baseline preserved.
No EC2 stop or Git operation is part of this case.
'''
(O/'README_RESULTS.txt').write_text(note,encoding='utf8')
files={}
for folder in ['code','config','source','inputs_2d','results','validation','baseline']:
 for p in (R/folder).rglob('*'):
  if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ['.vol','.sol'] and p.stat().st_size<2_000_000:files[p.relative_to(R).as_posix()]=p
for p in (R/'ec2_return/phase_archive').rglob('*'):
 if p.is_file() and p.suffix in ['.json','.py','.log'] and p.stat().st_size<2_000_000:
  files[p.relative_to(R/'ec2_return').as_posix()]=p
for p in O.iterdir():
 if p.is_file() and p.suffix in ['.png','.csv','.json','.txt']:files[p.relative_to(R).as_posix()]=p
manifest={n:dict(bytes=p.stat().st_size,sha256=sha(p)) for n,p in files.items()}
z=O/'3D_depth60_mean28_reproducible.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as a:
 for n,p in files.items():a.write(p,n)
 a.writestr('manifest_sha256.json',json.dumps(manifest,indent=2))
with zipfile.ZipFile(z) as a:
 assert a.testzip() is None;assert all(hashlib.sha256(a.read(n)).hexdigest()==v['sha256'] for n,v in manifest.items())
assert z.stat().st_size<10_000_000
(R/'validation/package_verified.json').write_text(json.dumps(dict(zip_bytes=z.stat().st_size,zip_sha256=sha(z),files=len(files),all_zip_hashes_match=True,heavy_files_indexed=len(heavy)),indent=2));print('ZIP verified',z.stat().st_size,len(files))
