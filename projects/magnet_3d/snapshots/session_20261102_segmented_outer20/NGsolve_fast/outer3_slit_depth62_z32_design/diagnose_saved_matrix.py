"""Replay the unchanged guard from its saved CSR; no solve or modification."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
from scipy.sparse import csr_matrix
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/a.name
records=[]
for f in R.glob('evaluations/*/diagnostics/coarse/coarse_*.json'):
 m=json.loads(f.read_text())
 if not m['failed']:continue
 prefix=str(f.with_suffix(''));rows=np.fromfile(prefix+'_rowptr.u64',dtype='<u8');cols=np.fromfile(prefix+'_colind.i32',dtype='<i4');values=np.fromfile(prefix+'_values.f64',dtype='<f8');projection=np.fromfile(prefix+'_projection.i32',dtype='<i4')
 assert len(rows)==m['full_n']+1 and rows[-1]==len(cols)==len(values) and len(projection)==m['free_n']
 assert np.isfinite(values).all() and cols.min()>=0 and cols.max()<m['full_n']
 A=csr_matrix((values,cols,rows.astype(np.int64)),shape=(m['full_n'],m['full_n']))
 F=A[projection][:,projection];delta=(F-F.T).tocoo()
 lower=F.tocoo();mask=lower.row>=lower.col
 norm=float(np.max(np.abs(lower.data[mask])));diff=float(np.max(abs(delta.data)))
 assert norm==m['norm'] and diff==m['diff']
 tolerance=1e-12*max(norm,1e-300);bad=np.abs(delta.data)>tolerance
 idx=np.argsort(abs(delta.data))[-10:][::-1]
 worst=[dict(full_row=int(projection[delta.row[i]]),full_col=int(projection[delta.col[i]]),difference=float(delta.data[i]),
  value=float(F[delta.row[i],delta.col[i]]),transpose=float(F[delta.col[i],delta.row[i]])) for i in idx]
 rec=dict(metadata=f.relative_to(R).as_posix(),diff=diff,scale=norm,relative_asymmetry=diff/norm,threshold_relative=1e-12,
  absolute_threshold=tolerance,nonfinite_values=0,guard_failure_reproduced_from_saved_values=True,
  asymmetric_oriented_entries=int(np.count_nonzero(bad)),max_pair_relative_difference=abs(m['lower_value']-m['transpose_value'])/max(abs(m['lower_value']),abs(m['transpose_value'])),worst_entries=worst,
  interpretation='Nonsymmetry exists in input BDDC coarse CSR before cuDSS numerical factorization during a Newton assembly. Exact upstream origin not established by this saved matrix alone; see candidate status for the Newton iteration.',
  new_field_solves=0,new_factorizations=0,threshold_changed=False,matrix_changed=False)
 records.append(rec)
out=dict(records=records,root_cause_resolved=False,prior_saved_point_not_recomputed=True)
(R/'validation/failure_diagnosis.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
