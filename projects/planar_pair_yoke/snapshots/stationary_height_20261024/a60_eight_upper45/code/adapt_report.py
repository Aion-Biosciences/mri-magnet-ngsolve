"""One-time scoped report adaptation; modifies only this new experiment's renderer."""
from pathlib import Path
import ast
R=Path(__file__).resolve().parents[1];p=R/'code/make_trial_report.py';s=p.read_text(encoding='utf-8')
changes=[
("R/'prior_recovery_knot1/results/initial_objective.json'","R/'results/initial_objective.json'"),
('np.linspace(-6,34,281)','np.linspace(-6,48,379)'),
('np.linspace(10,31,841)','np.linspace(10,46,1441)'),
('ylim=(-6,34)','ylim=(-6,48)'),
('figsize=(12,5.3)','figsize=(12,6.6)'),
('figsize=(12,5.6)','figsize=(12,6.6)'),
("ax.axvspan(30,31,color='gray'","ax.axvspan(45,46,color='gray'"),
('Optimization window10-30 mm','Optimization window10-45 mm'),
("prior_history=[json.loads(l) for l in (R/'prior_recovery_knot1/results/iterations.jsonl').read_text().splitlines()]","prior_history=[]"),
("rec['recovery_knot_mm']=1. if i<=8 else .5","rec['recovery_knot_mm']=.5"),
("ax.axvline(8.5,color='red',ls=':');ax.axvspan(.5,8.5,color='orange',alpha=.12);ax.grid(alpha=.2)","ax.grid(alpha=.2)"),
("Iterations1-8:1 mm recovery failed native-FEM check; then0.5 mm recovery\\nIntermediate candidates may violate constraints","Continuation from verified30mm solution;0.5mm recovery knots\\nFeasibility and height phases included; intermediate candidates may violate constraints"),
("Finite 10?30 mm height window; any upper-bound candidate is censored","Finite10..45mm height window; any upper-bound candidate is censored"),
("Boundary is inherited �}960 mm; a new expanded-boundary check has not been performed for this geometry","Optimization boundary+/-960mm; independent expanded-boundary check recorded separately"),
("d|B|/dx (��T/mm)","d|B|/dx (microT/mm)"),
("d|B|/dz (��T/mm)","d|B|/dz (microT/mm)"),
("Recovered |gradient| (��T/mm)","Recovered |gradient| (microT/mm)"),
("|grad |B|| (mT/mm), log scale 0.001?10","|grad |B|| (mT/mm), log scale0.001-10"),
("(|B| / center |B| ? 1) �~ 10? ppm","(|B| / center |B| - 1) x 1e6 ppm")]
for a,b in changes:
    if a not in s:print('label not found:',repr(a))
    s=s.replace(a,b)
ast.parse(s);p.write_text(s,encoding='utf-8')
print('New height45 renderer prepared; no numerical evaluation or drawing performed')
