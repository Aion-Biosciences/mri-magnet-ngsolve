from pathlib import Path
import shutil
ROOT=Path(__file__).resolve().parent;OLD=ROOT/'ec2_2d_z60_outer10_inner40_allright_20261026';R=ROOT/'ec2_2d_z60_outer10_inner40_mean40_20261026'
t=(OLD/'launch_validations.py').read_text().replace("r['projected_polar_gradient_inf_scaled']<=r['gtol_scaled']","r['KKT']['projected_Lagrangian_gradient_inf']<=r['gtol_scaled'] and r['KKT']['mean_feasible']")
t=t.replace("initial_state_gradient_validation.json","gradient_validation.json").replace('worker_supervisor_next.py','worker_supervisor.py');(R/'launch_validations.py').write_text(t)
for name in ['package_final.py','upload_final.py','verify_final_remote.py']:
 t=(OLD/name).read_text().replace('final_inner40_outer10_z60','final_inner40_outer10_z60_mean40');(R/name).write_text(t)
print('Constrained validation release checks prepared')
