"""Use the existing evaluation-boundary stop mechanism, preserving feasible best."""
import json,datetime
from pathlib import Path
R=Path(__file__).resolve().parent
h=json.loads((R/'results/history.json').read_text());b=json.loads((R/'checkpoints/best.json').read_text())
window=12;improvement=(h[-window-1]['best_feasible_J']-h[-1]['best_feasible_J'])/h[-window-1]['best_feasible_J']
assert len(h)>=36 and improvement<.001 and b['mean_B_T']>=.1 and b['strength_constraints_passed']
decision=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),requested_by='agent under authorized practical-termination policy, not a new user cancellation',reason='Best feasible weighted J improvement below0.1% over12 iterations; retain best feasible point and independently validate',iteration=h[-1]['iteration'],relative_best_feasible_J_improvement_last12=improvement,feasible_trials_last12=sum(x['feasible'] for x in h[-12:]),best_mean_T=b['mean_B_T'],best_weighted_RMS_ppm=b['weighted_RMS_ppm'],original_automatic_plateau_gate='Requires8 feasible trials in last12; not met due SLSQP crossing the exact mean boundary',original_automatic_gate_passed=False,strict_KKT_claimed=False,physical_mean_floor_T=.1,mechanism='Existing STOP_REQUESTED evaluated between completed evaluations; legacy guard uses User requested text for any marker')
(R/'results/practical_stop_decision.json').write_text(json.dumps(decision,indent=2))
(R/'STOP_REQUESTED').write_text(decision['reason'])
print(json.dumps(decision))
