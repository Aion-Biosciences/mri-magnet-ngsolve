import numpy as np

def stable_objective_change(values,base_values,weights):
    """Algebraically J(values)-J(base), using stable vector magnitude changes."""
    m0=np.linalg.norm(base_values,axis=-1);m=np.linalg.norm(values,axis=-1)
    dm=np.sum((values-base_values)*(values+base_values),axis=-1)/(m+m0)
    mu0=float(np.sum(weights*m0));dmu=float(np.sum(weights*dm));mu=mu0+dmu
    if mu<=0 or not np.isfinite(mu):raise FloatingPointError('Invalid objective mean')
    r0=m0-mu0;dr=dm-dmu;v0=float(np.sum(weights*r0*r0));j0=v0/mu0**2
    dv=float(np.sum(weights*(2*r0*dr+dr*dr)))
    return float((dv-j0*(2*mu0*dmu+dmu*dmu))/mu**2)
