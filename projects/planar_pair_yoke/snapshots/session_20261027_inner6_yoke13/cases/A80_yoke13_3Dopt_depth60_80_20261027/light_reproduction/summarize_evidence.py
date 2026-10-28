from pathlib import Path
import json,csv
R=Path(__file__).resolve().parent
cross=json.loads((R/'results/cross_depth_comparison.json').read_text())
rows=[]
for r in cross['rows']:
 m=r['metrics'];rows.append({'evaluation_depth_mm':r['evaluation_depth_mm'],'design_depth_mm':r['design_optimized_depth_mm'],**{k:m[k] for k in ['center_mT','mean_mT','weighted_RMS_ppm','residual_RMS_ppm','total_RMS_ppm','residual_RMS_mT','total_RMS_mT','gx_T_m','gz_T_m']}})
with (R/'output/cross_depth_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
cross['interpretation']='At fixed depth, the selected designs differ by only0.82424/0.30010ppm weightedRMS, smaller thanp3/p4differences1.12416/1.35202ppm. The designs are numerically distinct, but distinct depth-specific optima are not resolved. Both clearly improve overthe same2Dsource design under3Dobjective. 2Dvs3Dconstraints differ because3Dhasnomeanfloor.'
(R/'output/cross_depth_comparison.json').write_text(json.dumps(cross,indent=2))
profile=json.loads((R/'results/completed_profile.json').read_text());rows=[]
for depth,p in profile.items():
 for stage,t in p['initial']['timing_s'].items():rows.append({'depth_mm':int(depth),'stage':stage,'initial_evaluation_s':t,'fraction_of_python_entry_total':t/p['initial']['total_s'],'summed_stage_s_across_optimized_evaluations':p['sum_stage_s'][stage]})
with (R/'output/solver_profile.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
note={'denominator':'Initial single cold FEM evaluation Python entry elapsed67.7837/79.5897s. Tangent_and_BDDC_refresh is combinedassembly+preconditioner refresh, NOT isolated factorizationtime. Sumofjobtimes isnotCPUtime andnotparallel elapsed.','implementation':'Each geometric angle perturbation changes geometry and normally requires remeshing. Fresh Jacobian assembly perNewton; BDDC mayreuse withinone nonlinear solve only. No cross-state tangent reuse.','untested':['Warmstart mapped betweenchangingmeshes: requires interpolation/accuracy testing.','Multiright-hand-side/adjoint shape sensitivity: not implemented; current4variables useparallelfinite differences.','Fullbatch throughput at16threads versus8: not measured.','Further meshcoarsening changes accuracy andisnot claimedassamequalityspeedup.']}
(R/'output/profile_interpretation.json').write_text(json.dumps(note,indent=2))
speed=json.loads((R/'speed_trials/output/speed_comparison.json').read_text())
srows=[{k:r[k] for k in ['name','threads','BDDC_period','total_s','solver_loop_s','Newton_updates','CG_iterations','BDDC_refreshes','nonlinear_residual','weighted_RMS_ppm','mean_mT','agreement_passed']} for r in speed['rows']]
with (R/'output/speed_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(srows[0]));w.writeheader();w.writerows(srows)
(R/'output/speed_comparison.json').write_text(json.dumps(speed,indent=2))
print(json.dumps({'cross_comparison_cells':len(cross['rows']),'same_depth_design_difference_ppm':[cross['rows'][1]['metrics']['weighted_RMS_ppm']-cross['rows'][0]['metrics']['weighted_RMS_ppm'],cross['rows'][3]['metrics']['weighted_RMS_ppm']-cross['rows'][2]['metrics']['weighted_RMS_ppm']]}))
