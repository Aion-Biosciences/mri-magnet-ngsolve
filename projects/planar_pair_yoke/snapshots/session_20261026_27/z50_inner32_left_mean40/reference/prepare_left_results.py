from pathlib import Path
import ast
R=Path(__file__).resolve().parent;S=R.parent/'ec2_2d_z50_outer10_inner32_mean40_slope01_20261026'
t=(S/'postprocess_z50.py').read_text(encoding='utf8').replace('final_inner32_z50','final_inner32_z50_leftinit').replace('deliverables_inner32_z50','deliverables_inner32_z50_leftinit')
a=t.index("audit=json.loads((R/'CASE_CHANGE_AUDIT.json')");b=t.index("for n in ['environment_readiness.json'",a);t=t[:a]+t[b:]
t=t.replace("i['full_components_xz']==[1.]*32+[0.]*32","i['full_components_xz']==[-1.]*32+[0.]*32")
t=t.replace('Allright+x strength1 initialization.','Allleft-x strength1 initialization. Outer magnets unchanged; same hashed meshes as right-start comparison.')
t=t.replace("title=f'32 inner magnets / outer10 / ROI{cz:g}; original IDs'", "title=f'32 inner magnets / outer10 / ROI{cz:g}; LEFT initial; original IDs'")
a=t.index('prior=load(');t=t[:a]+"print(json.dumps(dict(final=s['final'],checks=s['checks'],stop_reason=s['stop_reason']),indent=2))\n"
ast.parse(t);(R/'postprocess_left.py').write_text(t,encoding='utf8')
print('Prepared left-start result processing; old results remain read-only.')
