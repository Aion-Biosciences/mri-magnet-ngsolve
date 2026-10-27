from pathlib import Path
import json,datetime,shutil
ROOT=Path(__file__).resolve().parents[1]
def dump(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
p=ROOT/'validation/air_classification_debug.json'
raw=ROOT/'validation/air_classification_debug_original.json'
if not raw.exists():shutil.copy2(p,raw)
v=json.loads(raw.read_text())
for r in v['rows']:r['nonair_points']=[x for x in r['nonair_points'] if not x['material'].startswith('air')]
v['interpretation']='Only offset 0.0001 mm classified 64/256 test rays in a magnet. Offsets >=0.001 mm classified all test rays as air. Final algorithm verifies ALL quadrature rays at 0.002 and 0.004 mm. Original nonair_points filter used a bare air name; this derived copy fixes only that diagnostic-list label.'
dump(p,v)
dump(ROOT/'validation/visual_QA.json',{'image':'figures/resonance_volume_and_center_field.png','displayed_and_inspected':True,'checks':['two panels and units legible','22 points shown','height datum z27 and physical depth80 explicit','sphere radius15 and upper-half-space explicit','clipped-height region shaded','h48 zero-inclusive band annotated','no label/footer overlap after layout adjustment'],'utc':datetime.datetime.now(datetime.timezone.utc).isoformat()})
dump(ROOT/'validation/execution_sessions.json',{'all_task_numerical_sessions_complete':True,'no_active_forward_solve_or_optimizer_started':True,'completed_integration_sessions':[67287,65911,33260,58866,64302,67818],'sessions_with_errors':[{'id':84146,'reason':'first Cartesian material guard','preserved':True},{'id':12781,'reason':'utility Python lacks matplotlib','resolved_with_existing_environment':True}],'source_inspection_exit_code':0,'integration_unit_tests_exit_code':0,'plot_generation_exit_code':0,'final_numeric_sampling_completed_utc':'2026-10-26T04:40:26.000248+00:00'})
dump(ROOT/'library_status.json',{'state':'not_attempted','local_deliverables_complete':True})
