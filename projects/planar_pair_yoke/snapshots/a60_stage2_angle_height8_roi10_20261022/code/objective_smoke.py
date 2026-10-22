"""Cheap physics-contract checks, no FEM solve."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import numpy as np
from objective import value_and_derivative
from telemetry import ROOT,atomic_json,utc
x=np.array([-1.,0,1]);w=np.array([.25,.5,.25]);B=np.column_stack((.05+.001*x,np.zeros(3)));dB=np.column_stack((np.full(3,.003),np.zeros(3)))
J,m,d=value_and_derivative(B,w,dB);expected=.001**2*.5/.05**2
assert abs(J-expected)<1e-15 and m['RMS_ppm']>14000
h=1e-6;fd=(value_and_derivative(B+h*dB,w)[0]-value_and_derivative(B-h*dB,w)[0])/(2*h)
assert abs(fd-d)<1e-10
try:value_and_derivative(np.zeros((3,2)),w)
except FloatingPointError:zero_rejected=True
else:raise AssertionError('Zero mean must raise, never silently clip')
atomic_json(ROOT/'validation/objective_contract.json',dict(utc=utc(),passed=True,linear_field_RMS_ppm=m['RMS_ppm'],linear_gradient_retained=True,mean_normalization_derivative=d,FD_derivative=fd,zero_mean_rejected=zero_rejected,no_FEM_solve=True))
print('Objective contracts passed: slope retained, normalization differentiated, zero mean rejected')
