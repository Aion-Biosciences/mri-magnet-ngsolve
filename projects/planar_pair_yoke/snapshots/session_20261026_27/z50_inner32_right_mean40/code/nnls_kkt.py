import numpy as np
from scipy.optimize import nnls
from constraint_tools import chain,projected
def diagnostics(p,g,gm,mean,scale,bound):
 gf=chain(p,np.asarray(g))*scale;gc=chain(p,np.asarray(gm))/bound;cols=[gc];names=['mean'];slacks=[mean/bound-1]
 for j,s in enumerate(p[16:]):
  if s<=1e-8:c=np.zeros(32);c[16+j]=1;cols.append(c);names.append('lower_'+str(j));slacks.append(float(s))
  if s>=3-1e-8:c=np.zeros(32);c[16+j]=-1;cols.append(c);names.append('upper_'+str(j));slacks.append(float(3-s))
 A=np.column_stack(cols);mu,_=nnls(A,gf,maxiter=10000);res=gf-A@mu;comp=np.abs(mu*np.asarray(slacks));pg=projected(p,gf-mu[0]*gc)
 return dict(method='NNLS estimates nonnegative mean and active-strength-bound multipliers; actual complementarity checked',mean_B_T=float(mean),requested_mean_floor_T=bound,mean_margin_T=float(mean-bound),mean_feasible=bool(mean>=bound),strength_feasible=bool(np.min(p[16:])>=-1e-12 and np.max(p[16:])<=3+1e-12),lambda_estimated=float(mu[0]),bound_multipliers={n:float(v) for n,v in zip(names[1:],mu[1:])},projected_Lagrangian_gradient_inf=float(np.max(abs(pg))),stationarity_full_inf=float(np.max(abs(res))),complementarity_abs=float(max(comp)),mean_complementarity=float(comp[0]),constraint_scaled=float(mean/bound-1),objective_scale=scale,original_stationarity_target=1e-6,original_strict_KKT_passed=bool(np.max(abs(pg))<=1e-6 and max(comp)<=1e-6 and mean>=bound),sign='L=f_scaled-lambda*(mean/bound-1)-mu_lower*s+mu_upper*(s-3)')
