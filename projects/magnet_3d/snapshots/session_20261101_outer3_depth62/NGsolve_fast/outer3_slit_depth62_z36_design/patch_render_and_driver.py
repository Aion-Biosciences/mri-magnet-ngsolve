from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
p=D/'render_geometry.py';s=p.read_text()
s=s.replace("p.add_argument('--name',required=True);args=p.parse_args()", "p.add_argument('--name',required=True);p.add_argument('--initial',action='store_true');args=p.parse_args()")
s=s.replace("source=R/'results/endpoint_cold/case3d.json';cfg=json.loads(source.read_text())", "phase='initial' if args.initial else 'final'\nsource=R/('config/case3d.json' if args.initial else 'results/endpoint_cold/case3d.json');cfg=json.loads(source.read_text())\nyoke_surface=dict(np.load(R/'validation/slit_geometry'/(phase+'_surface.npz')))")
a=s.index("    if s['name']=='steel':");b=s.index("    poly=np.asarray(s['vertices_mm'])",a)
s=s[:a]+"    if s['name']=='steel':\n        return yoke_surface['vertices_mm'],yoke_surface['faces'],yoke_surface['edges']\n"+s[b:]
s=s.replace("target=R/'output/geometry_3d.png'", "target=R/'output'/('geometry_3d_initial.png' if args.initial else 'geometry_3d.png')")
s=s.replace("(R/'output/geometry_3d_metadata.json')", "(R/'output'/('geometry_3d_initial_metadata.json' if args.initial else 'geometry_3d_metadata.json'))")
s=s.replace('one-piece triangulated yoke','one-piece yoke with localized bottom-connected slits')
s=s.replace('Outer3 independent angles and connected yoke (inner hidden)','Outer3 angles and localized slits (inner hidden)')
s=s.replace("f'Depth{D:g}; ROI z36; 30 angles; orthographic equal spatial scale", "f'{phase.capitalize()} slit model; depth{D:g}; ROI z36; 30 angles; orthographic equal spatial scale")
p.write_text(s)
p=D/'execute_condition.py';s=p.read_text();s=s.replace("('geometry_image','render_geometry.py',[])", "('geometry_image','render_geometry.py',[])")
# Independent solves and final rendering are intentionally separate: final CAD
# audit/export must precede any drawing of the final slit geometry.
s=s.replace("('independent_and_plots','finalize.py',[]),('geometry_image','render_geometry.py',[])", "('independent_and_plots','finalize.py',[])")
p.write_text(s)
p=D/'validate_gradient.py';s=p.read_text()
s=s.replace('# Only the outer-controlled yoke connection triangulation changed in v2.','# The new slit CAD and steel interface motion affect all three outer angles.')
s=s.replace("scope='v2 mirrored yoke-connection repair:three independent outer Taylor directions with factor-four steps and unchanged error gates;6 independently converged perturbation fields;four residual derivatives and GPU/CPU action checks retained. Inner mappings and all numerical solvers unchanged. Prior v1 mixed30 test retained only as implementation evidence,not valid-model acceptance.'", "scope='Bottom-connected slit geometry: three independent outer Taylor directions, six independently converged perturbation fields, four residual derivatives and GPU/CPU tangent action checks. Inner mappings, magnetization and numerical solvers unchanged; no prior invalid-geometry result is used for acceptance.'")
p.write_text(s)
print('Slit-aware actual-surface rendering and validation scope configured.')
