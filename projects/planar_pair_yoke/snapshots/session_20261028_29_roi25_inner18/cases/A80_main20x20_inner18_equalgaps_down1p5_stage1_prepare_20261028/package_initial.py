from pathlib import Path
import json,hashlib,zipfile,datetime,os,csv
from PIL import Image
R=Path(__file__).resolve().parent;O=R/'output'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
job=json.loads((R/'logs/initial_job.json').read_text());assert job['status']=='completed' and job['exit_code']==0
m=json.loads((R/'results/initial_metrics.json').read_text());done=json.loads((R/'results/completion.json').read_text())
assert done['FEM_solve_count']==1 and not done['optimization_started'] and done['mean_floor_T'] is None
originals=json.loads((R/'preparation/source_manifest.json').read_text());assert all(sha(Path(x['original_path']))==x['sha256'] for x in originals)
p=O/'main20x20_inner18_down1p5_initial_field.png';im=Image.open(p);im.verify();im=Image.open(p)
q={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'visual_QA_passed':True,'PNG_dimensions':list(im.size),'original_sources_unchanged':len(originals),'initial_field_only':True,'FEM_solve_count':1,'optimization_performed':False,'mean_field_floor_T':None,'strict_original_residual_target_passed':m['state_solve']['final_relative_residual']<2e-14,'mesh_and_boundary_independent_validation':'not performed for one-initial-field request','routine_gradient_check_performed':False}
(O/'QA.json').write_text(json.dumps(q,indent=2))
readme='初期磁場1回のみ。最適化は未開始。平均磁場下限は未設定で、ユーザー回答待ち。\n全内側18個の初期ベクトルは左-x、強度1。主磁石20x20、外傾15度、ヨーク中央厚10、ROI楕円15x3中心z40。\n内側全体を等間隙案から1.5mm下降。主磁石・ヨーク・ROI不変。\n2D奥行無限モデル。lambda0.4の重み付き指標は参考値で、最適化を意味しない。\n既存Python3.11.9/NGSolve6.2.2608を再利用。環境変更なし。\nメッシュ生成・cold状態求解を1回のみ実施。定例FDなし。濃密ROI積分と生の左右対称性は同じ保存場で点検。\n未実施：メッシュ/外境界感度・最終最適解検証。\n再実行時は元フォルダを保存し、新しい独立フォルダへコピーすること。run_initial_field.pyは重複求解防止ガードあり。\n重いmesh.vol/initial_field.sol/initial_field_map.npzはローカル保持しLOCAL_FILES_SHA256.jsonで所在とハッシュを記録。\n'
(R/'README_INITIAL_FIELD.txt').write_text(readme,encoding='utf8')
allfiles=[p for d in ['code','config','meshes','results','output','preview','preparation'] for p in (R/d).rglob('*') if p.is_file() and p.suffix not in ['.zip','.pending'] and '__pycache__' not in p.parts]
allfiles += [R/n for n in ['run_initial_field.py','guard_initial.py','render_initial_map.py','prepare_initial_field.py','build_preview.py','README_INITIAL_FIELD.txt']]
manifest={'root':str(R),'files':[{'path':p.relative_to(R).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)} for p in allfiles]}
(R/'LOCAL_FILES_SHA256.json').write_text(json.dumps(manifest,indent=2))
files=list((R/'code').glob('*.py'))+list((R/'config').glob('*.json'))+list((R/'results').glob('*.json'))+[R/'meshes/base/metadata.json',O/'ROI_quadrature.npz',O/'initial_metrics.csv',O/'QA.json',R/'preview/geometry_config.json',R/'preview/geometry_validation.json',R/'preview/centers_before_after.csv',R/'preview/vertices.csv',R/'preparation/initial_solver_manifest.json',R/'LOCAL_FILES_SHA256.json',R/'README_INITIAL_FIELD.txt',R/'run_initial_field.py',R/'guard_initial.py',R/'render_initial_map.py',R/'logs/initial_field.log',R/'logs/initial_job.json']
archive=O/'main20x20_inner18_down1p5_initial_data.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as f:
 for p in files:f.write(p,p.relative_to(R))
 f.writestr('archive_manifest.json',json.dumps({p.relative_to(R).as_posix():sha(p) for p in files},indent=2))
with zipfile.ZipFile(archive) as f:
 assert f.testzip() is None
 assert all(hashlib.sha256(f.read(p.relative_to(R).as_posix())).hexdigest()==sha(p) for p in files)
receipt={'files_in_zip':len(files)+1,'ZIP_bytes':archive.stat().st_size,'ZIP_sha256':sha(archive),'PNG_bytes':(O/'main20x20_inner18_down1p5_initial_field.png').stat().st_size,'PNG_sha256':sha(O/'main20x20_inner18_down1p5_initial_field.png'),'full_local_index_files':len(allfiles),'source_files_unchanged':len(originals)}
(O/'package_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
