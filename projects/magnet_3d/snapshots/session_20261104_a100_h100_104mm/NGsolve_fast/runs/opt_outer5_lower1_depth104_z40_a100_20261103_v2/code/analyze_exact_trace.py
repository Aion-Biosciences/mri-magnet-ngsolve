import numpy as np,json
from pathlib import Path
from decimal import Decimal,localcontext
def highprec_schur(A,B,D,precision=70):
 with localcontext() as ctx:
  ctx.prec=precision;dec=lambda v:Decimal.from_float(float(v))
  n=len(D);m=A.shape[0];aug=[[dec(v) for v in row]+[dec(v) for v in rhs] for row,rhs in zip(D,B.T)]
  for k in range(n):
   p=max(range(k,n),key=lambda i:abs(aug[i][k]));aug[k],aug[p]=aug[p],aug[k]
   for i in range(k+1,n):
    z=aug[i][k]/aug[k][k];aug[i][k]=Decimal(0)
    for j in range(k+1,n+m):aug[i][j]-=z*aug[k][j]
  X=[[Decimal(0)]*m for _ in range(n)]
  for i in range(n-1,-1,-1):
   for j in range(m):X[i][j]=(aug[i][n+j]-sum((aug[i][k]*X[k][j] for k in range(i+1,n)),Decimal(0)))/aug[i][i]
  out=np.array([[float(dec(A[i,j])-sum((dec(B[i,k])*X[k][j] for k in range(n)),Decimal(0))) for j in range(m)] for i in range(m)])
  return out

R=Path(__file__).resolve().parents[1]
data={}
for mode in ('legacy','stable'):
 lines=(R/'validation'/('exact_'+mode+'_input.txt')).read_text().splitlines()
 n,w,i=map(int,lines[0].split());wb=np.array(list(map(int,lines[1].split())));ii=np.array(list(map(int,lines[2].split())))
 K=np.loadtxt(lines[3:]);assert K.shape==(n,n) and np.array_equal(K,K.T)
 data[mode]=(K,wb,ii,np.loadtxt(R/'validation'/('exact_'+mode+'_schur.txt')))
K,wb,ii,_=data['stable'];assert np.array_equal(K,data['legacy'][0])
ref=highprec_schur(K[np.ix_(wb,wb)],K[np.ix_(wb,ii)],K[np.ix_(ii,ii)])
out=dict(exact_CUDA_input_identical=True,element=68046,input_exact_symmetric=True,local_D_condition=float(np.linalg.cond(K[np.ix_(ii,ii)])),methods={})
for mode,(_,_,_,S) in data.items():
 out['methods'][mode]=dict(max_error_vs_70digit=float(np.max(abs(S-ref))),asymmetry=float(np.max(abs(S-S.T))))
out['passed']=bool(out['methods']['stable']['max_error_vs_70digit']<1e-12 and out['methods']['stable']['max_error_vs_70digit']<out['methods']['legacy']['max_error_vs_70digit']/100)
assert out['passed'],out
(R/'validation/exact_CUDA_local_trace.json').write_text(json.dumps(out,indent=2));print(json.dumps(out),flush=True)
