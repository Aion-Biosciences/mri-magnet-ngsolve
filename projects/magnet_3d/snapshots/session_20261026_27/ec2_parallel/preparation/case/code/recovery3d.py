"""Unsymmetrized local vector-polynomial recovery used only as a labeled diagnostic.

The polynomial family and sampling variants follow the original stationary_saved.py.
This module never moves the design or asserts that a recovered zero is certified.
"""
import functools
import numpy as np

@functools.lru_cache(maxsize=12)
def basis(degree,n):
    q=np.linspace(-1,1,n);X,Y,Z=np.meshgrid(q,q,q,indexing='ij')
    coords=np.column_stack([X.ravel(),Y.ravel(),Z.ravel()])
    powers=[(i,j,k) for i in range(degree+1) for j in range(degree+1-i) for k in range(degree+1-i-j)]
    design=np.column_stack([np.prod(coords**np.array(e),axis=1) for e in powers])
    return coords,powers,design

def recover(values,center_mm=(0.,0.,90.),radius_mm=2.,degree=4,n=9):
    coords,powers,design=basis(degree,n);values=np.asarray(values,dtype=float)
    if values.shape!=(len(coords),3) or not np.all(np.isfinite(values)):raise ValueError('Invalid vector samples')
    coeff,_,rank,singular=np.linalg.lstsq(design,values,rcond=None)
    if rank!=len(powers):raise RuntimeError('Rank deficient recovery')
    c={e:coeff[i] for i,e in enumerate(powers)};b=c[(0,0,0)];bn=float(np.linalg.norm(b))
    if bn<1e-12:raise ValueError('Field norm derivative is undefined near a reversal cusp')
    first=[];second=np.zeros((3,3,3))
    for i in range(3):
        e=[0,0,0];e[i]=1;first.append(c[tuple(e)]/radius_mm)
        for j in range(3):
            ee=[0,0,0];ee[i]+=1;ee[j]+=1
            second[i,j]=c[tuple(ee)]*(2 if i==j else 1)/radius_mm**2
    first=np.array(first);dot=first@b;gradient=dot/bn
    hessian=(first@first.T+np.einsum('ijk,k->ij',second,b))/bn-np.outer(dot,dot)/bn**3
    return {'center_mm':list(center_mm),'radius_mm':radius_mm,'degree':degree,'sample_points':len(coords),
        'center_fit_mT':bn*1000,'gradient_fit_uT_per_mm':(gradient*1e6).tolist(),
        'Hessian_norm_fit_uT_per_mm2':(hessian*1e6).tolist(),
        'vector_fit_RMS_error_uT':float(np.sqrt(np.mean((design@coeff-values)**2))*1e6),
        'design_matrix_condition':float(singular[0]/singular[-1]),'symmetry_enforced':False,
        'certified_full_gradient_zero':False}

def sample_recover(value_function,center_mm=(0.,0.,90.),radius_mm=2.,degree=4,n=9):
    coords,_,_=basis(degree,n);points=coords*radius_mm+np.array(center_mm)
    return recover(value_function(points),center_mm,radius_mm,degree,n)
