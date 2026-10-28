"""Resume latest checkpoint only after same-mesh cross-platform reproduction."""
import json,sys,numpy as np
from pathlib import Path
from run_resume import ROOT,atomic_json,batch,report,optimize_scaled,validate,emit,utc
assert sys.platform.startswith('linux')
seed=json.loads((ROOT/'migration/local_best_checkpoint.json').read_text())
assert not (ROOT/'results/ec2_consistency.json').exists(), 'Already attempted; inspect state before restart'
saved=ROOT/'batches/consistency_after_crlf_fix/batch_result.json'
fresh=json.loads(saved.read_text()) if saved.exists() else batch(np.array(seed['x_rad']),'consistency_after_crlf_fix')
assert np.array_equal(np.array(fresh['x_rad']),np.array(seed['x_rad']))
old=seed['record'];new=fresh['record']
a=np.load(ROOT/'migration/reference_ROI.npz');b=np.load(Path(fresh['central_folder'])/'state/ROI.npz')
coordinate_difference=float(np.max(abs(a['coordinates_mm']-b['coordinates_mm'])))
assert coordinate_difference<=32*np.finfo(float).eps*np.max(abs(a['coordinates_mm'])) and np.array_equal(a['weights'],b['weights'])
err={'coordinate_max_difference_mm':coordinate_difference,'mean_difference_T':new['mean_B_T']-old['mean_B_T'],'center_difference_T':new['center_Bmag_T']-old['center_Bmag_T'],'weighted_RMS_difference_ppm':new['weighted_RMS_ppm']-old['weighted_RMS_ppm'],'pointwise_vector_max_difference_T':float(np.max(np.linalg.norm(a['B_T']-b['B_T'],axis=-1))),'ndof_equal':new['ndof']==old['ndof'],'mesh_hash_equal':new['mesh_sha256']==old['mesh_sha256']}
passed=(abs(err['mean_difference_T'])<1e-8 and abs(err['center_difference_T'])<1e-8 and abs(err['weighted_RMS_difference_ppm'])<.1 and err['pointwise_vector_max_difference_T']<1e-7 and err['ndof_equal'] and err['mesh_hash_equal'] and new['mean_feasible'])
atomic_json(ROOT/'results/ec2_consistency.json',dict(utc=utc(),passed=passed,comparison=err,local=old,remote=new,reference='same physical geometry and exact saved mesh, independently cold solved',numerical_accuracy_changed=False))
emit('ec2_consistency_complete',passed=passed,**err)
assert passed,'EC2 same-mesh consistency gate failed; optimization not started'
atomic_json(ROOT/'results/best_feasible.json',fresh)
report(fresh,fresh,20)
optimize_scaled()
validate()
