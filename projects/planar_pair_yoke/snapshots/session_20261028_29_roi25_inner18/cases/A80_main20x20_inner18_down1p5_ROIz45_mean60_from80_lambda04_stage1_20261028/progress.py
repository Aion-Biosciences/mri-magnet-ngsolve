from pathlib import Path
import json,datetime
R=Path(__file__).resolve().parent
def get(p):return json.loads(p.read_text(encoding='utf8')) if p.exists() else {}
b=get(R/'checkpoints/best.json');l=get(R/'checkpoints/latest_iteration.json');j=get(R/'logs/optimize_base_job.json')
print(json.dumps(dict(now_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),job=j,latest={k:l.get(k) for k in ['utc','iteration','objective_evaluations','weighted_RMS_ppm','mean_mT','feasible','KKT_projected_gradient','elapsed_optimizer_s']},best={k:b.get(k) for k in ['utc','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','RMS_ppm','mean_B_T','center_Bmag_T','strengths','angles_deg']}),indent=2))

