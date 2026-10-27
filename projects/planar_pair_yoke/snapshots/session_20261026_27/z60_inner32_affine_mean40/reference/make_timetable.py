"""Audit timestamps, not inferred CPU/model-thinking durations."""
import datetime,csv,json
from pathlib import Path
R=Path(__file__).resolve().parent;F=R/'final_inner32_affine';UTC=datetime.timezone.utc;JST=datetime.timezone(datetime.timedelta(hours=9))
def dt(x):return datetime.datetime.fromisoformat(x)
def load(p):return json.loads(p.read_text())
rows=[]
def add(stage,start,end,category,evidence,overlap=''):
 a=dt(start);b=dt(end);rows.append(dict(stage=stage,start_UTC=a.isoformat(),end_UTC=b.isoformat(),start_JST=a.astimezone(JST).strftime('%m/%d %H:%M:%S'),end_JST=b.astimezone(JST).strftime('%m/%d %H:%M:%S'),elapsed_s=(b-a).total_seconds(),category=category,overlap=overlap,evidence=evidence))
t=load(F/'timeline_origin.json');stages=load(F/'timing_stages.json');meshing=stages[0]
add('依頼から準備タスク開始',t['request_utc'],t['prep_admitted_utc'],'dispatch','Parent-provided event times; admission approximately recorded')
add('起動承認待ち',t['prep_admitted_utc'],t['restart_approval_utc'],'approval_wait','Parent-provided approval time','Local geometry/code preparation continued; not additive')
add('Codex: 形状確認・実装・試験・起動/転送操作',t['prep_admitted_utc'],meshing['start_UTC'],'agent_work_combined','Parent admission and remote controller first mesh launch; includes model/tool waits','Includes approval wait, environment startup, transfer; not pure active coding')
add('EC2起動からSSH・環境確認',t['instance_start_utc'],load(R/'environment_readiness.json')['UTC'],'environment','AWS launch time and remote probe UTC','Overlaps Codex preparation; first SSH timed out, second passed')
for x in stages:add(x['stage'],x['start_UTC'],x['end_UTC'],'compute_criticalpath','Controller monotonic and UTC stage log',str(x.get('concurrency',1))+' concurrent jobs; individual times separate')
for name in ['mesh_base','mesh_refined','mesh_expanded','baseline','optimization','validation_base','validation_refined','validation_expanded']:
 x=load(F/'job_states'/(name+'.json'));end=dt(x['UTC']);start=end-datetime.timedelta(seconds=x['external_s']);add(name,start.isoformat(),end.isoformat(),'individual_job','Supervisor end time minus measured monotonic external_s','Nested in stage criticalpath; do not sum with stages')
summary=load(F/'COMPUTATION_SUMMARY.json');return_receipt=load(R/'DEER_RETURN_VERIFIED.json')
add('結果梱包・EC2からDeer転送・SHA照合',summary['optimization_validation_end_UTC'],return_receipt.get('local_verified_UTC',return_receipt['UTC']),'preservation','Controller final validation and local receive verification','Includes orchestration/tool waiting')
now=datetime.datetime.now(UTC).isoformat()
add('Codex: 監視・資料コード作成・結果確認・報告',meshing['start_UTC'],now,'agent_work_combined','Observed task interval through current report build','Overlaps compute; model thinking/tool waits not separately observable')
add('依頼から現在の報告・保存準備',t['request_utc'],now,'end_to_end','Parent request time and current local UTC','Elapsed, not sum of rows; final backup/stop are subsequent records')
for file in ['timing.csv','results/timing.csv']:
 with (F/file).open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
out=dict(as_of_UTC=now,request_to_report_elapsed_s=(dt(now)-dt(t['request_utc'])).total_seconds(),agent_task_elapsed_s=(dt(now)-dt(t['prep_admitted_utc'])).total_seconds(),approval_wait_s=(dt(t['restart_approval_utc'])-dt(t['prep_admitted_utc'])).total_seconds(),optimization_validation_criticalpath_s=summary['optimization_validation_criticalpath_s'],timing_methodology='Combined agent intervals include reasoning, code edits, tool execution/wait and compute monitoring. Not pure model thinking, CPU time or exact active coding. Overlapping intervals are not additive. Parent timestamps are explicitly identified; admission approximate.',rows=rows,final_stop='Pending parent coordination after verified backup; not yet counted')
(F/'TIMETABLE.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n',encoding='utf8');print(json.dumps({k:v for k,v in out.items() if k!='rows'},ensure_ascii=False))
