"""One-time adaptation of copied drivers; no numerical execution."""
from pathlib import Path
import ast
P=Path(__file__).resolve().parent
def edit(name, old, new):
    p=P/name;s=p.read_text(encoding='utf8');assert old in s,(name,old)
    p.write_text(s.replace(old,new),encoding='utf8',newline='\n')

edit('design3d.py','SEGMENT_LENGTH = 11.2','DEPTH = 80.\nSEGMENT_LENGTH = 15.2')
edit('design3d.py',"INTERVALS = {'front_outer': (-30., -18.8), 'front_near': (-17.8,-6.6),\n             'center': (-5.6,5.6), 'back_near': (6.6,17.8), 'back_outer': (18.8,30.)}","INTERVALS = {'front_outer': (-40.,-24.8), 'front_near': (-23.8,-8.6),\n             'center': (-7.6,7.6), 'back_near': (8.6,23.8), 'back_outer': (24.8,40.)}")
edit('design3d.py','y_interval_mm=[-30., 30.]','y_interval_mm=[-DEPTH/2, DEPTH/2]')
edit('design3d.py','axial_total_length_mm=60.','axial_total_length_mm=DEPTH')
edit('design3d.py','depth_mm=60.','depth_mm=DEPTH')

edit('configure_run.py',"previous=PROJECT/'runs/opt_segment3_ellipsoid_20261031_v1'", "previous=PROJECT/'runs/opt_segment5_ellipsoid_20261031_v1'")
edit('configure_run.py',"initial = [a for j in range(9) for a in (best['angles_rad'][2*j],best['angles_rad'][2*j+1],best['angles_rad'][2*j+1])]+best['angles_rad'][-1:]", "initial = best['angles_rad'].copy()")
edit('configure_run.py',"initial_design_source='runs/opt_segment3_ellipsoid_20261031_v1/results/selected_candidate.json'", "initial_design_source='runs/opt_segment5_ellipsoid_20261031_v1/results/selected_candidate.json'")
oldrule='New segment center lies in old center or old end: center=old center, near=old end, outer=old end. New near segments cross old boundaries; not an exact physical transplant.'
edit('configure_run.py',oldrule,'Exact 28-angle transfer from five-segment 60 mm best feasible; center/near/end group identities unchanged. All magnets and yoke lengthened to 80 mm.')
edit('configure_run.py',"changed_physics=['inner segmentation: 11.2 mm x5 and four 1 mm gaps; inner volume 56/58 of previous design']", "changed_physics=['All solids depth 60 to 80 mm; inner 15.2 mm x5 and four 1 mm gaps; outer magnets and yoke depth80'], physical_depth_mm=80.")
edit('configure_run.py',"t=read(RUN/'config/geometry_template.json')", "t=read(RUN/'config/geometry_template.json')\nt['physical_depth_mm']=80.")
edit('configure_run.py',"for base in (previous,PROJECT/'segmented_design')", "for base in (previous,PROJECT/'segmented5_design',PROJECT/'runs/opt_segment3_ellipsoid_20261031_v1',PROJECT/'segmented_design')")
edit('configure_run.py',"'validation/three_segment_before.json'", "'validation/previous_designs_before.json'")
edit('configure_run.py',"new_centers_y_mm=[-24.4,-12.2,0.,12.2,24.4],\n      old_center_interval_mm=[-29/3,29/3],old_positive_end_interval_mm=[32/3,30.],\n      new_positive_near_interval_mm=[6.6,17.8],inner_volume_before_mm3=20532.,inner_volume_after_mm3=19824.,\n      inner_volume_reduction_percent=100*(1-56/58),total_magnet_volume_before_mm3=68532.,total_magnet_volume_after_mm3=67824.", "new_centers_y_mm=[-32.4,-16.2,0.,16.2,32.4],\n      old_depth_mm=60.,new_depth_mm=80.,inner_volume_before_mm3=19824.,inner_volume_after_mm3=26904.,\n      inner_volume_increase_percent=100*(76/56-1),outer_volume_before_mm3=48000.,outer_volume_after_mm3=64000.,\n      yoke_volume_ratio_at_same_angle=80/60,total_magnet_volume_before_mm3=67824.,total_magnet_volume_after_mm3=90904.")
edit('configure_run.py','Local Deer RTX5090 five-segment initial evaluation, fixed weight optimization and final checks','Local Deer RTX5090 five-segment depth80 initial evaluation, fixed weight optimization and final checks')

edit('validate_static.py','np.allclose(lengths,11.2)','np.allclose(lengths,15.2)')
edit('validate_static.py','intervals[0][0]==-30 and intervals[-1][-1]==30','intervals[0][0]==-40 and intervals[-1][-1]==40')
edit('validate_static.py',"runs/opt_segment3_ellipsoid_20261031_v1", "runs/opt_segment5_ellipsoid_20261031_v1")
edit('validate_static.py',"assert all(x[3*j]==old[2*j] and x[3*j+1]==x[3*j+2]==old[2*j+1] for j in range(9))", "assert x.tolist()==old")
edit('validate_static.py',"[b for j in range(9) for b in [old_bounds[2*j]]*3]+[old_bounds[-1]]", "old_bounds")
edit('validate_static.py','abs(volume-19824)','abs(volume-26904)')
edit('validate_static.py',"y_interval_mm=[-5.6,5.6]);b=dict(vertices_mm=square,y_interval_mm=[6.6,17.8]", "y_interval_mm=[-7.6,7.6]);b=dict(vertices_mm=square,y_interval_mm=[8.6,23.8]")
edit('validate_static.py',"assert cfg['objective']['gradient_weight']==4.562227340614752e-5", """assert cfg['objective']['gradient_weight']==4.562227340614752e-5
assert cfg['depth_mm']==t['physical_depth_mm']==80.
assert all(q['y_interval_mm']==[-40.,40.] for q in s[:3])
oldcfg=read(P/'runs/opt_segment5_ellipsoid_20261031_v1/results/endpoint_cold/case3d.json')
def solid_volume(q):
    p=np.array(q['vertices_mm']);return .5*abs(np.sum(p[:,0]*np.roll(p[:,1],-1)-p[:,1]*np.roll(p[:,0],-1)))*np.ptp(q['y_interval_mm'])
volume_rows=[]
for a,b in zip(oldcfg['layout']['solids'],s):
    assert a['name']==b['name'] and np.allclose(a['vertices_mm'],b['vertices_mm'],rtol=0,atol=1e-12)
    ratio=solid_volume(b)/solid_volume(a)
    assert abs(ratio-(80/60 if a['name'] in ('steel','mag_left','mag_right') else 76/56))<1e-12
    volume_rows.append(dict(name=b['name'],old_mm3=solid_volume(a),new_mm3=solid_volume(b),ratio=ratio))
assert cfg['magnets']==oldcfg['magnets']
assert cfg['ROI']==oldcfg['ROI']
assert cfg['layout']['minimum_inner_clearance_mm']==oldcfg['layout']['minimum_inner_clearance_mm']""")
edit('validate_static.py',"initial_angle_mapping='new segment center determines old material: center, end, end'", "initial_angle_mapping='same 28 angles from 60 mm final',solid_volume_comparison=volume_rows,all_solid_depths_and_magnetizations_checked=True")

edit('validate_gradient.py','for j in range(28):','for j in (0,1,2,12,13,14,24,25,26,27):')
edit('validate_gradient.py',"directions=[np.eye(28)[j],np.random.default_rng(2860).normal(size=28)]\n        directions[1]/=np.linalg.norm(directions[1]);checks=[]", "directions=[np.random.default_rng(2860).normal(size=28)]\n        directions[0]/=np.linalg.norm(directions[0]);checks=[]")
edit('validate_gradient.py',"            if not valid(motion.template,x+2e-4*d):d=-d\n            for h in (2e-4,1e-4,5e-5):", """            if not valid(motion.template,x+2e-4*d):d=-d
            hmax=2e-4
            for attempt in range(13):
                if valid(motion.template,x+hmax*d):break
                hmax*=.5
            assert valid(motion.template,x+hmax*d)
            emit('Taylor_direction_selected',maximum_step=hmax)
            for h in (hmax,hmax/2,hmax/4):""")
edit('validate_gradient.py','for k in range(2):','for k in range(1):')
edit('validate_gradient.py','nonlinear_perturbation_solves=6','nonlinear_perturbation_solves=3')
edit('validate_gradient.py','variables=28,Taylor_solves=6','variables=28,residual_variables_checked=10,Taylor_solves=3')
edit('validate_gradient.py','New 28-angle five-segment geometry; unchanged volume observation and GPU libraries; fixed-topology ALE derivatives, not remesher differentiation','Depth80 geometry; representative center/near/end across three pairs plus main/yoke residual derivatives; mixed28 Taylor; unchanged derivative formulas and GPU libraries; fixed-topology ALE, not remesher differentiation')
edit('validate_gradient.py','# Two changed directions: a new independent near segment and a mixed\n        # direction covering all 28 variables. Existing objective is unchanged.','# One mixed direction covers all28 after a length-only change.\n        # Ten residual checks span all slab kinds and main/yoke motion.')

edit('finalize.py',"previous=R.parent/'opt_segment3_ellipsoid_20261031_v1'", "previous=R.parent/'opt_segment5_ellipsoid_20261031_v1'")
edit('finalize.py',"'5-segment initial'", "'80 mm initial'")
edit('finalize.py',"'5-segment final'", "'80 mm final'")
edit('finalize.py',"'3-segment final'", "'60 mm final'")
edit('finalize.py','_final_3_vs_5.png','_final_60_vs_80.png')

edit('render_geometry.py','[34,-34,0],[34,34,0]','[34,-44,0],[34,44,0]')
edit('render_geometry.py','[-40.,-34.,-13.]','[-40.,-44.,-13.]')
edit('render_geometry.py','[-24.,-34.,0.]','[-24.,-44.,0.]')
edit('render_geometry.py','ticks=[-30.,-18.8,-17.8,-6.6,-5.6,5.6,6.6,17.8,18.8,30.]','ticks=[-40.,-24.8,-23.8,-8.6,-7.6,7.6,8.6,23.8,24.8,40.]')
edit('render_geometry.py','11.2 mm','15.2 mm')
edit('render_geometry.py','60 mm total','80 mm total')
edit('render_geometry.py','segment_length_mm=11.2','segment_length_mm=15.2')
edit('render_geometry.py','depth_mm=60','depth_mm=80')
edit('render_geometry.py','Final 3D geometry |','Final 80 mm depth geometry |')

edit('report_run.py',"'validation/three_segment_before.json'", "'validation/previous_designs_before.json'")
edit('report_run.py','changed_three_segment:','changed_previous_design:')
edit('report_run.py','preserved_three_segment_files','preserved_previous_design_files')
edit('report_run.py',"previous=PROJECT/'runs/opt_segment3_ellipsoid_20261031_v1'", "previous=PROJECT/'runs/opt_segment5_ellipsoid_20261031_v1'")
edit('report_run.py','output/initial_evaluation_and_weight.json','output/initial_evaluation_fixed_weight.json')
edit('report_run.py',"('3_initial',3,19,20532,old_initial),('3_final',3,19,20532,old_final),('5_initial',5,28,19824,initial),('5_final',5,28,19824,final)","('60_initial',5,28,19824,old_initial),('60_final',5,28,19824,old_final),('80_initial',5,28,26904,initial),('80_final',5,28,26904,final)")
edit('report_run.py','comparison_3_vs_5','comparison_60_vs_80')
edit('report_run.py','five_vs_three_final_J_reduction_percent','depth80_vs_depth60_final_J_reduction_percent')
edit('report_run.py','three_vs_five=comparison','depth60_vs_depth80=comparison')
edit('report_run.py','Inner magnet volume reduced by 3.448275862 percent: not a pure variable-count comparison','All solid depths increased: inner volume +35.7143%, outer and yoke +33.3333% at same angle; not a segmentation-count comparison')
# Replace old localized summary with a concise portable report.
p=P/'report_run.py';s=p.read_text(encoding='utf8');start=s.index("text=f'''");end=s.index("(R/'output/RESULTS.txt')",start)
s=s[:start]+'''text=f"""Five-segment depth80 magnet optimization: {args.name}
92 magnets, 28 angles. Inner15.2mm x5 +1mm x4 gaps; outer/yoke depth80mm.
Initial angles transferred exactly from 5-segment60mm best feasible.
Same ellipsoid full dimensions15x10x3mm, center(0,0,35)mm.
J = volume_mean(detrended_magnitude_residual**2)/mean_B**2 + lambda*norm(g)**2/(1T/m)**2.
lambda={initial['gradient_weight']:.16g}, fixed. Gradient1T/m is soft only.

Same p4/scale1.3/outer+-480mm/49152 volume points comparison:
"""
for row in comparison:
    text += f"{row['label']}: mean={row['mean_mT']:.6f}mT; rawRMS={row['total_RMS_ppm']:.3f}ppm; detrendedRMS={row['residual_RMS_ppm']:.3f}ppm; gradient={row['gradient_norm_T_m']:.6f}T/m; J={row['J']:.12g}\\n"
text += f"""
Final minimum gap {final['minimum_gap_mm']:.9f}mm; yoke thickness {final['geometry_guard']['outer_remaining_thickness_mm']:.9f}mm.
Iterations {result['iterations']}; termination {result['termination']['reason']}.
Optimizer success {result['termination']['optimizer_success']}; global optimum and strict KKT not certified.
Independent cold/p5/outer/refined ROI accepted {endpoint['accepted']}; provenance audit {audit['passed']}.
Inner magnetic volume19824 to26904mm3 (+35.7143%); outer48000 to64000mm3 (+33.3333%).
Yoke volume increases33.3333% at same angle; its final shape also follows optimized main angle.
This is a depth/volume change, not a segment-count comparison.
Windows wall times: initial{timing['initial_s']:.2f}s; gradient checks{timing['gradient_s']/60:.2f}min; optimization{timing['optimize_s']/60:.2f}min; independent checks{timing['independent_checks_s']/60:.2f}min.
See FINAL_SUMMARY.json,comparison_60_vs_80.csv,angles.csv,metrics.csv,slice_*.npz.
Figures: field_sections.png,residual_sections.png,field_final_60_vs_80.png,residual_final_60_vs_80.png,geometry_3d.png.
Reproduction: ../../../segmented5_depth80_design/README.txt.
"""
''' +s[end:];p.write_text(s,encoding='utf8',newline='\n')
for p in P.glob('*.py'):ast.parse(p.read_text(encoding='utf8'),filename=str(p))
print('Depth80 driver adaptation complete; AST checks passed; no solves.')
