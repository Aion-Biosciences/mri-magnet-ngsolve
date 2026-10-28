"""No PDE solve: audit stored derivatives, versions, and exact polygon constraints."""
from pathlib import Path
import sys,json,platform
import numpy as np,scipy,ngsolve,netgen
from scipy.optimize import nnls
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from case_spec import read_case,gap_records,physical
c=read_case();b=json.loads((R/'results/selected_candidate.json').read_text());initial=json.loads((R/'results/initial.json').read_text());x=np.array(b['pair_angles_rad']);scale=1/initial['weighted_objective']
def gaps(y):return np.array([q['distance_mm']-.5 for q in gap_records(c,np.rad2deg(physical(y,c)))])
gg=gaps(x);cols=[];active=[]
if abs(b['record']['mean_B_T']-.06)<1e-6:cols.append(np.array(b['mean_gradient'])/.06);active.append('mean')
h=1e-6;J=np.column_stack([(gaps(x+np.eye(len(x))[i]*h)-gaps(x-np.eye(len(x))[i]*h))/(2*h) for i in range(len(x))])
for i,g in enumerate(gg):
 if g<1e-5:cols.append(J[i]);active.append('gap_'+str(i))
lag=np.array(b['gradient'])*scale;mult=[]
if cols:
 A=np.column_stack(cols);mult=nnls(A,lag)[0].tolist();lag=lag-A@mult
out=dict(Python=platform.python_version(),NGSolve=ngsolve.__version__,Netgen=getattr(netgen,'__version__',None),NumPy=np.__version__,SciPy=scipy.__version__,optimization_threads=8,independent_validation_processes=3,validation_threads_each=4,BLAS_threads=1,
 optimizer_selected_scaled_Lagrangian_gradient_inf=float(np.max(abs(lag))),strict_KKT_stationarity_target=1e-6,strict_KKT_stationarity_passed=bool(np.max(abs(lag))<=1e-6),active_constraints=active,multipliers=mult,min_geometric_gap_mm=float(gg.min()+.5),
 scope='Stored selected-point shape derivatives; final independent cold remesh does not recompute sensitivities. No global optimality claim.',routine_PDE_finite_difference_performed=False)
(R/'results/final_diagnostics.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
