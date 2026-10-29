from pathlib import Path
import json,hashlib,shutil,datetime,difflib,csv,ast
W=Path(r'C:/Users/shiro/Documents/Codex/2026-10-26/task-2')
S=W/'A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz35_mean28_fromz40_20261029';E=S/'ec2_return'
T=Path(r'C:/dev/NGsolve_fast');A=Path(__file__).resolve().parent/'project_files'
assert T.is_dir() and not list(T.iterdir()),'Destination must remain empty; refuse overwriting unrelated contents'
assert shutil.disk_usage(T).free>2*2**30
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
 return h.hexdigest()
def write(rel,value):
 p=T/rel;p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes((json.dumps(value,indent=2,ensure_ascii=False) if not isinstance(value,str) else value).encode('utf8'))
copied=[]
def copy(src,rel):
 src=Path(src);dst=T/rel;dst.parent.mkdir(parents=True,exist_ok=True);before=sha(src);shutil.copy2(src,dst)
 assert sha(dst)==before and sha(src)==before
 copied.append(dict(destination=rel,source=str(src),bytes=src.stat().st_size,sha256=before))
write('project.json',dict(project='D05 CPU reference for GPU feasibility review',created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_case=S.name,physical_changes=False,GPU_implementation=False))
for p in A.rglob('*'):
 if p.is_file():copy(p,p.relative_to(A).as_posix())
for p in (E/'code').glob('*.py'):copy(p,'reference/original_code/'+p.name)
active=['air_roi.py','case_spec.py','design3d.py','evaluate_candidate.py','export_final.py','final_checks_adaptive.py','forward3d.py','geometry3d.py','material_inverse.py','outer_geometry.py','plot_final.py','roi_objective.py','run_optimize.py','test_case_change.py','test_linesearch_fix.py','validate_deliverables.py']
patches=[]
for name in active:
 src=E/'code'/name;old=src.read_text(encoding='utf8');new=old.replace('.read_text()',".read_text(encoding='utf8')")
 if name=='run_optimize.py':
  replacements={
   'ThreadPoolExecutor(max_workers=6)':"ThreadPoolExecutor(max_workers=int(self.spec.get('maximum_concurrent_workers',6)))",
   'threading.BoundedSemaphore(6)':"threading.BoundedSemaphore(int(self.spec.get('maximum_concurrent_workers',6)))",
   'psutil.virtual_memory().available>48*2**30':"psutil.virtual_memory().available>float(self.spec.get('memory_before_eval_gib',48))*2**30",
   'threads=16))':"threads=int(self.spec.get('worker_threads',16))))",
   'time.monotonic()-start>1200 or peak>48*2**30 or psutil.virtual_memory().available<32*2**30':"time.monotonic()-start>float(self.spec.get('evaluation_timeout_s',1200)) or peak>float(self.spec.get('max_worker_RSS_gib',48))*2**30 or psutil.virtual_memory().available<float(self.spec.get('memory_reserve_gib',32))*2**30"
  }
  for before,after in replacements.items():assert new.count(before)==1,(name,before);new=new.replace(before,after)
 if name=='forward3d.py':
  oldguard="getattr(m,'peak_pagefile',m.rss)>64*2**30 or av<32*2**30"
  assert oldguard in new
  new=new.replace(oldguard,"getattr(m,'peak_pagefile',m.rss)>float(os.environ.get('D05_FEM_MEMORY_LIMIT_GIB','64'))*2**30 or av<float(os.environ.get('D05_MEMORY_RESERVE_GIB','32'))*2**30")
 if name=='final_checks_adaptive.py':new=new.replace("concurrency='3 separate16-thread processes, BLAS1'","concurrency=f\"{min(3,int(s.spec.get('maximum_concurrent_workers',6)))} separate workers, {s.spec.get('worker_threads',16)} NGSolve threads each, BLAS1\"")
 ast.parse(new);write('template/code/'+name,new)
 if new!=old:patches.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='reference/original_code/'+name,tofile='template/code/'+name))
copy(E/'inputs_2d/material_law.py','template/inputs_2d/material_law.py')
for p in (E/'source').glob('*.json'):copy(p,'template/source/'+p.name)
template=read(E/'config/geometry_template.json');write('template/config/geometry_template.json',template);write('template/config/case.json',template)
phase1=read(E/'phase_archive/phase1/config/experiment.json');phase2=read(E/'config/experiment.json')
assert phase1['max_accepted_iterations']==25 and phase2['max_accepted_iterations']==10
initial=read(E/'source/initial_adopted_angles_z40.json');assert phase1['initial_x_rad']==initial['angles10_rad']
runtime=dict(phase1);runtime.update(maximum_concurrent_workers=1,worker_threads=1,memory_before_eval_gib=16,memory_reserve_gib=8,max_worker_RSS_gib=24,evaluation_timeout_s=1200,resume_from_best=False,source_initial_file='source/initial_adopted_angles_z40.json')
write('template/config/experiment.json',runtime)
write('profiles/local.json',dict(maximum_concurrent_workers=1,worker_threads=1,memory_before_eval_gib=16,memory_reserve_gib=8,max_worker_RSS_gib=24,evaluation_timeout_s=1200,BLAS_threads=1))
write('profiles/ec2_original.json',dict(maximum_concurrent_workers=6,worker_threads=16,memory_before_eval_gib=48,memory_reserve_gib=32,max_worker_RSS_gib=48,evaluation_timeout_s=1200,BLAS_threads=1))
for p,rel in [(E/'phase_archive/phase1/config/experiment.json','reference/config/phase1_experiment.json'),(E/'config/experiment.json','reference/config/phase2_experiment.json'),(S/'output/adopted_angles.json','reference/final/adopted_angles.json'),(S/'results/final_validation.json','reference/final/final_validation.json'),(S/'output/final_config.json','reference/final/final_config.json'),(S/'output/final_metrics.json','reference/final/final_metrics.json'),(S/'output/termination_summary.json','reference/final/termination_summary.json')]:copy(p,rel)
for phase,folder in [('phase1',E/'phase_archive/phase1/results'),('phase2',E/'results')]:
 for p in folder.glob('*.json'):copy(p,f'reference/phases/{phase}/results/{p.name}')
for n in ['phase2_launch.json','source_files_sha256.json']:copy(E/n,'reference/'+n)
for n in ['history.json','last_gradient.json','optimization_result.json']:assert (T/'reference/phases/phase1/results'/n).exists()
validation=read(S/'results/final_validation.json');folders={'baseline':E/'baseline'}
for label,m in validation['independent_checks'].items():folders[label]=E/Path(m['source_folder']).relative_to('/mnt/ngsolve/experiments/'+S.name)
index={}
for label,folder in folders.items():
 index[label]=f'reference/fields/{label}'
 for rel in ['fit_result.json','request.json','config/case3d.json','runs/state/mesh.vol','runs/state/potential.sol','runs/state/ROI.npz','runs/state/result.json','runs/state/geometry.json','runs/state/Newton_history.json','runs/state/settings.json','runs/state/axis.csv']:
  copy(folder/rel,f'reference/fields/{label}/{rel}')
write('reference/fields/index.json',index)
for p in (S/'output').iterdir():
 if p.is_file() and p.suffix in ['.png','.csv','.npz','.json','.txt'] and p.name not in ['heavy_data_index.json','README_RESULTS.txt']:copy(p,'reference/output/'+p.name)
for n in ['full_result_return_verified.json','deliverable_consistency.json','visual_review.json','executed_code_copy_check.json']:copy(S/'validation'/n,'reference/validation/'+n)
# Numerical records only: no transport credentials or Library transfer helpers/receipts.
fits=[]
for p in sorted((E/'evaluations').glob('*/fit_result.json')):
 m=read(p);fits.append(dict(relative_source=p.relative_to(E).as_posix(),label=m.get('label'),order=m['accuracy']['order'],total_s=m['total_s'],wall_s=m.get('wall_s'),peak_RSS_bytes=m.get('peak_RSS_bytes'),timing_s=m['timing_s']))
write('reference/timing/all_evaluation_timings.json',fits)
with (T/'reference/timing/all_evaluation_timings.csv').open('w',newline='',encoding='utf8') as f:
 keys=sorted(set(k for m in fits for k in m['timing_s']));wr=csv.writer(f);wr.writerow(['source','label','order','total_s','wall_s','peak_RSS_bytes']+keys)
 for m in fits:wr.writerow([m[k] for k in ['relative_source','label','order','total_s','wall_s','peak_RSS_bytes']]+[m['timing_s'].get(k,0) for k in keys])
regular=[m for m in fits if not str(m['label']).startswith('final_')];p5=validation['reference'];p4=validation['independent_checks']['cold'];outer=validation['independent_checks']['outer']
summary=dict(measured=True,source='Saved per-evaluation fit_result.json/result.json; no new benchmark',completed_evaluation_records=len(fits),optimization_evaluation_records=len(regular),sum_worker_wall_s=sum(m['wall_s'] or m['total_s'] for m in regular),sum_recorded_Python_entry_total_s=sum(m['total_s'] for m in regular),sum_phase_elapsed_s=sum(read(T/f'reference/phases/{ph}/results/optimization_result.json')['elapsed_s'] for ph in ['phase1','phase2']),parallel_independent_checks_wall_s=validation['parallel_check_wall_s'],p5=dict(total_s=p5['total_s'],DOF=p5['DOF'],peak_RSS_bytes=p5.get('peak_RSS_bytes'),timing_s=p5['timing_s']),note='Sums of concurrent job durations are not end-to-end elapsed or CPU core-seconds; phase elapsed excludes gaps, baseline, validation, postprocessing and transfer. Tangent+BDDC category does not separately measure assembly and factorization.')
write('reference/timing/summary.json',summary)
manifest=read(E/'archive_manifest.json');represented={str(Path(x['source']).resolve()) for x in copied}
omitted=[]
for rel,v in manifest.items():
 p=E/rel
 if str(p.resolve()) not in represented:omitted.append(dict(original_local_path=str(p),original_EBS_path='/mnt/ngsolve/experiments/'+S.name+'/'+rel,bytes=v['bytes'],sha256=v['sha256'],reason='Historical intermediate or duplicate record; preserved in original complete archive, not required by active portable runtime'))
write('provenance/omitted_originals.json',omitted);write('provenance/copied_originals.json',copied);write('provenance/portability_changes.diff',''.join(patches))
write('requirements-cpu-reference.txt','ngsolve==6.2.2608\nnetgen-mesher==6.2.2608\nnumpy==2.4.6\nscipy==1.17.1\nmatplotlib==3.11.2\npsutil==7.2.2\n')
write('environment_reference.json',dict(recorded_solver_python=read(T/'reference/fields/p5/runs/state/result.json')['Python'],recorded_ngsolve=read(T/'reference/fields/p5/runs/state/result.json')['ngsolve_version'],solver_platform='Existing EC2 Linux environment, 96 vCPU, about371 GiB RAM',local_dependency_snapshot='requirements-cpu-reference.txt matches the inspected existing Deer environment; exact Linux packaging beyond recorded metadata is not inferred',BLAS_threads=1,GPU=False,MPI=False,new_environment_installed=False))
write('AGENTS.md','''# D05 CPU reference workspace

- Treat reference/ as frozen evidence. Never execute a writer there.
- Use tools/manage.py to prepare unique runs/. Default is a lightweight dry-run.
- No heavy solve, optimization, GPU installation, EC2 lifecycle or Git operation without a new explicit request.
- Preserve objective, units, geometry, material law, nonlinear/linear accuracy and all physical constraints during any future acceleration study.
- Keep heartbeat separate from numerical progress. Never accept unconverged fields.
- Use local profile (one worker, one NGSolve thread, BLAS1) for smoke tests; the EC2 profile is only for an explicitly allocated 96-vCPU environment.
- Original source folders outside this project remain unchanged. provenance/ records locations and SHA256; those paths are evidence, not runtime dependencies.
''')
write('README.md', '''# D05 CPU再現プロジェクト / GPU化検討への引き継ぎ

**まず `GPU_HANDOFF.md`、`reference/final/final_metrics.json`、`template/code/run_optimize.py` を読んでください。GPU実装・インストールは行っていません。**

対象は20×20 mm主磁石2個＋内側18個の第二段階3D最適化D05。前半25反復は上限到達、その最良可行点から継続5反復でSLSQPが数値終了。厳密KKT・大域最適は未認証です。記録は `reference/phases/` に分離しています。

## 最初に実行する軽量コマンド

Windows PowerShell（既存Deer環境、インストール不要）:

```powershell
Set-Location C:\\dev\\NGsolve_fast
& C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe tools/manage.py dry-run
& C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe tools/manage.py smoke
& C:\\dev\\ngsolve_femm_compare\\.venv\\Scripts\\python.exe tools/manage.py saved-field-smoke
```

Linuxでは、このフォルダ全体を任意の場所へコピーして、その環境でNGSolve等が利用できるPythonから実行:

```bash
cd /path/to/NGsolve_fast
python tools/manage.py dry-run
python tools/manage.py smoke
python tools/manage.py saved-field-smoke
```

requirementsは検証した既存CPU依存バージョンの記録です。新規環境を勝手に作成するスクリプトはありません。LinuxのNGSolveがソースビルドの場合、既存環境のPATH/PYTHONPATH/LD_LIBRARY_PATHが正しく設定されたPythonを使用してください。絶対パスをコードに埋め込む必要はありません。

`dry-run`は設定・幾何・依存確認のみ。`smoke`は構文、依存import、保存ROIの再集計、極小unit-cube上の材料係数/AD確認のみ。`saved-field-smoke`は保存p5メッシュとポテンシャルを読み、場を評価しますが、再メッシュ・非線形/線形求解は行いません。デフォルト動作もdry-runです。

## 構成

- `template/`: 新しいrunへコピーする可搬なソルバ・メッシュ・材料・最適化・検証・描画コードと設定。
- `reference/original_code/`: 実際のEC2実行コード原本。凍結資料であり、ここでは実行しない。
- `reference/fields/{baseline,cold,p5,outer}/`: 初期場と最終3検証のmesh.vol、potential.sol、ROI、材料設定、履歴。重複checkpoint.solは省略。
- `reference/final/`, `reference/phases/`: 最終採用角度、前半/継続の履歴、終了理由、独立検証。
- `reference/output/`: マップ、軸B/勾配、高さ走査CSV、描画用格子。描画だけの再利用は `python tools/manage.py plot-reference`。
- `reference/timing/`: 元の全評価ログから抽出した時間とメモリ。実測値と合計の分母を明記。
- `provenance/`: コピー元とSHA256、省略した中間データの場所/ハッシュ、可搬化差分。
- `runs/`: 新規計算専用。既存run名は上書きしない。
- `validation/`: 今回の軽量検査結果。過去のFEM検証と区別。

## 物理条件・目的・変数

長さ設定はmm、FEM内はm。磁束密度はT、表示はmT、勾配はT/m。全磁石とヨークをy方向±30 mmに押出した奥行60 mm。
ROIは**y=0中央断面**の面積楕円、全幅15×全高3 mm、中心(x,z)=(0,35) mm。体積ROIではありません。z=0は中央ヨーク上面。
100点Gauss-Legendre面積半径変数×400方位角＝40,000点で面積重みを使用。評価値は全磁場の |B|。
面積平均μと一次面 `μ + gx*x + gz*(z-zROI)` をfitし、残差r・一次傾斜sから **J=(<r²>+0.4<s²>)/μ²**。目的RMS=sqrt(J)×10^6 ppm。
ハード制約はROI平均μ≥0.028 T、実ポリゴン間隙≥0.5 mm、ヨーク外端残厚≥3 mm。主磁石とヨークの意図した接触は除外。
内側9左右対称ペア角＋外側対称角の10変数。内側は本体と磁化が一体回転し、中心位置固定、全磁石strength=1。初期角はz40の補正後採用解（template/source/）。前半探索の内側角boundsは元の初期角±πのまま継続フェーズでも維持。
中央ヨーク厚12 mm、底面z=-12。外側角7°～asin(0.45)=26.74368395°。主磁石外側下角x=±40、内側下角z=0、ヨーク切削と位置・磁化を連動。外端残厚=12−20sinα、全幅=80＋40sinα（幅は記録値で新たな制約なし）。
材料は保存設定の磁石μr/Hc/Brと45#鋼ma2015表。H(B)単調PCHIP、1.91 T超はvacuum_c1尾部（遷移0.05 T）。ロット実測や加工強度保証ではありません。高場外挿をGPU化の際にも変更しないこと。
3D H1スカラーポテンシャルφ、H=−∇φ。空気/磁石/非線形鋼の元弱形式を保持し、外側立方体の境界 `outer` にφ=0。標準は各軸±480 mm、外境界検証は±960 mm。境界を「無限境界」と誤記しないこと。

## 数値条件と勾配（重要）

標準p4・mesh scale1.3、独立p5、外境界p4。冷開始φ=0。Newton最大35、相対残差<1e-12。CG+BDDC、相対目標min(1e-4,max(1e-12,0.1×Newton残差))、実残差チェック。900反復不足時は同じ行列/前処理/右辺/目標で最大2回継続。精度を緩めない。
BDDCはNewton偶数回または前回CG合計>160で更新し、間の回でも接線行列自体は現在状態で再組立て。別形状間で行列や前処理を流用しない。
**設計10角度の目的/平均場の勾配は片側2点有限差分**。標準0.25°、正負のうち幾何的に可行な向き・大きい幅を選び、必要時半減。0.0001°未満なら失敗。各摂動は再メッシュ・独立収束場。随伴法やend-to-end自動微分ではない。
Newtonの `AssembleLinearization(phi.vec)` と材料係数のnative ADは、設計勾配とは別。幾何間隙Jacobianは軽量な中央差分h=1e-6 rad。`results/last_gradient.json`に実際の幅と方式を保存。
SLSQPは角度を0.1 rad単位でscaled、Jを初期Jで正規化、ftol=1e-5。実用停滞は5コールバック区間のbest J改善<0.1%。コールバックは必ずしも最終受理線探索点ではありません。未収束場を採用せず、最良可行点を保存。

## 後で完全再実行する場合（今回は未実行）

以下は高負荷の明示コマンドです。軽量確認だけなら実行しません。

```bash
python tools/manage.py prepare --name d05_repro --profile local
python tools/manage.py baseline --name d05_repro
python tools/manage.py optimize --name d05_repro
# 前半終了理由と改善量を見て必要な場合だけ、元と同じ上限10の継続:
python tools/manage.py continue --name d05_repro
python tools/manage.py validate --name d05_repro
python tools/manage.py postprocess --name d05_repro
```

localは1プロセス×NGSolve1 thread、BLAS1。実際のEC2は最大6プロセス×16 thread、検証3×16、BLAS1であり、96 vCPUと十分なRAMを確保したときだけ `--profile ec2_original` を使用。CPU/RAM不足ならprecisionを変えず並列度を下げる。各profileのメモリ/時間ガードも確認してください。
historyや終了点が同じになる保証はなく、再メッシュ・並列・依存版により経路が変わり得ます。25+5は保存実績で、再実行時に5回へ強制停止する仕様ではありません。
`python tools/manage.py status --name d05_repro` でstatus.json数値イベントとheartbeat.json（5秒）を別々に確認。heartbeatだけでは数値進展を示さない。`stop-request` は新規評価を止める要求で、進行中FEMの完了を待ち、収束を宣言しません。ACTIVE.lockが残る場合はプロセス状態を確認してから手動判断し、盲目的に再起動しないこと。

## 可搬化と保全

能動コードはproject相対パスのみ。元パスはreference/provenanceの証拠用文字列として残り、実行時には読みに行きません。データ照合は `python tools/audit_project.py`。
変更はUTF-8読取、profileによるCPU/メモリ資源設定、実行ラッパー、検証の並列表示だけ。物理式、材料、メッシュ規則、FEM許容誤差、FD方式、目的関数は維持。差分はprovenance/portability_changes.diff。
原本は変更せず、鍵・認証・Library補助・大量の中間mesh/fieldは収録しません。省略原本はSHA256索引から元の完全アーカイブで取り出せます。また同一角度/設定でbaselineや独立検証を再実行して再生成できます。
''')
times=p5['timing_s'];tangent=times['tangent_and_BDDC_refresh']+times['tangent_only_reusing_BDDC'];total=p5['total_s']
write('GPU_HANDOFF.md',f'''# GPU化検討：実測CPU基準と置換候補

GPUコード、GPU測定、新環境インストールは今回ありません。下記の「候補」「提案」は未実施で、速度向上率を保証しません。

## 読む順序と計算フロー

1. `tools/manage.py`：独立run作成、CPU並列profile、起動・検証・停止要求。
2. `template/code/run_optimize.py`：SLSQP、値/勾配呼出分離、キャッシュ、最大6 worker、片側FD。
3. `design3d.py`→`outer_geometry.py`/`case_spec.py`：10角→左右磁化/実形状、実ポリゴン間隙、ヨーク切削。
4. `geometry3d.py`：OCC押出し、Glueと空気局所細分、材料体積・境界検査、新メッシュ。
5. `forward3d.py`：H1 φ、残差→AD接線組立て→BDDC/CG→Newton線探索。
6. `material_inverse.py`/`inputs_2d/material_law.py`：元H(B)と検証済み逆補間。AD微分はこの場の接線用。
7. `roi_objective.py`：4万点楕円面積統計・一次fit。これを角度の摂動ごとに独立FEMで評価。
8. `final_checks_adaptive.py`→`export_final.py`→`plot_final.py`：cold/p5/外境界、保存場からマップ・軸・高さ走査。

この設計勾配は随伴や自動微分ではなく **10個の可行片側差分**。中心1回＋摂動10回が典型的な勾配バッチ。線探索は値だけを評価し、同一角度の完了値/勾配はキャッシュ。形状が異なる場合、メッシュ・行列・BDDCを無条件共有しない。

## D05で実測された負荷

最終p5検証1ジョブ（16 NGSolve threads、BLAS1、他の2検証と同時実行）:

| 計測区間 | 秒 | Python入口からの全時間に占める割合 |
|---|---:|---:|
| Python入口からROI/保存まで | {total:.6f} | 100% |
| 接線＋BDDC更新 | {times['tangent_and_BDDC_refresh']:.6f} | {100*times['tangent_and_BDDC_refresh']/total:.2f}% |
| BDDCを再利用する回の接線組立て | {times['tangent_only_reusing_BDDDC'] if 'tangent_only_reusing_BDDDC' in times else times['tangent_only_reusing_BDDC']:.6f} | {100*times['tangent_only_reusing_BDDC']/total:.2f}% |
| 線形CG（継続分を含む） | {times['linear_CG']:.6f} | {100*times['linear_CG']/total:.2f}% |
| メッシュ生成 | {times['mesh_generation']:.6f} | {100*times['mesh_generation']/total:.2f}% |
| 基本ROI/軸評価 | {times['basic_ROI_and_axis']:.6f} | {100*times['basic_ROI_and_axis']/total:.2f}% |

接線関連＋CGは {tangent+times['linear_CG']:.6f}秒、{100*(tangent+times['linear_CG'])/total:.2f}%。**接線＋BDDCの区間は組立てと前処理構築の合計で、factorization単体時間ではありません。** 詳細全項目はreference/timing/summary.json。
DOF={p5['DOF']:,}、Newton更新{p5['Newton_updates']}、CG合計{p5['CG_iterations']}、BDDC更新{p5['BDDC_refreshes']}。監視によるpeak RSS={p5.get('peak_RSS_bytes',0)/2**30:.3f} GiB。RSSはCPUワーカ全体で、必要GPU VRAMと同義ではありません。
最終3検証の同時実行critical-pathは{validation['parallel_check_wall_s']:.6f}秒。全{len(fits)}個の完了評価記録（最適化{len(regular)}＋最終検証3）の個別時間もCSV/JSONに保持。並列ジョブ時間の和を利用者の壁時計時間やCPUコア秒と扱わない。
GPU転送、GPUカーネル、CSR変換、単体factorization、全行列実メモリは未計測。以前の別形状のthread/update比較をこのD05の速度と同一視しない。今回D05のBDDC更新は2回間隔＋CG>160時、update3ではない。

## 段階的な置換検討（未実施）

- まず固定メッシュ・固定角・同じ非線形反復のCPU基準を確立。保存p5場/ROIは回帰入力として使う。
- 実測上大きい接線組立てとCG/前処理を分離計測し、どちらをdeviceへ移すか検討。BDDCをCPUに残す場合は反復ごとの転送が支配し得るため、その転送も測る。
- 材料のPCHIP/逆B-splineとその微分、quadrature、境界free DOFs、対称SPD性、CG実残差を保持。自動微分を単に有限差分へ置き換えない。
- 形状/OCCメッシュ生成やSLSQP自体は現測定では主費用ではない。GPU化対象を小コスト部へ広げすぎない。
- ROI後処理は一つの保存場から再利用可能。目的/勾配ごとに不必要に再求解しない。
- 同時6 FEMをGPUへそのまま移すとVRAM不足の可能性。device上の実測メモリと転送を見てworker数を再配分する。別角度の状態依存行列の流用は不可。
- 随伴/形状AD、matrix-free、新前処理、混合精度は別のアルゴリズム変更であり、同一問題の実装高速化と区別。今回実装・性能主張なし。

## CPU基準と誤差の扱い

採用設計は外角7°、gap={p5['minimum_gap_mm']:.12f} mm、外端残厚={p5['geometry_guard']['outer_remaining_thickness_mm']:.12f} mm。
| 検証 | 平均mT | 中心mT | 目的RMS ppm |
|---|---:|---:|---:|
| cold p4 | {p4['mean_mT']:.12f} | {p4['center_mT']:.12f} | {p4['weighted_RMS_ppm']:.9f} |
| p5（描画基準） | {p5['mean_mT']:.12f} | {p5['center_mT']:.12f} | {p5['weighted_RMS_ppm']:.9f} |
| p4 外境界±960 mm | {outer['mean_mT']:.12f} | {outer['center_mT']:.12f} | {outer['weighted_RMS_ppm']:.9f} |

p5残差={p5['nonlinear_residual']:.6g}。全検証で平均≥28 mT。p4→p5差と外境界差は**異なる離散化の実測感度**でありGPU誤差の許可枠ではない。
既存ROI配列の再集計テストは平均1e-8 mT、RMS1e-6 ppm、gz1e-10 T/m以内。保存field再読込テストは成分最大差1e-5 mT、平均1e-5 mT、目的0.01 ppm以内。この許容値は今回の可搬性スモークの数値一致確認用。
将来GPUの同一メッシュ/同一角の初期受入れ案（**提案、GPU未検証**）: 非線形残差<1e-12と元CG実残差基準を維持、成分RMS差≤1e-6 T、平均差≤0.001 mT、目的差≤1 ppm、ROI gz差≤1e-4 T/m。条件を超えた場合は原因を確認し、物理制約の緩和で通さない。局所角の鋼ピークだけで等価性を判断しない。
最適化軌道は小差で変わるため、最終角だけの一致に依存せず、可行性、場成分、ROI統計、線探索/残差、独立p/外境界感度を比較する。28 mT・gap0.5 mm・残厚3 mmは厳密に維持。

## 保存/省略

初期z35基準場と最終cold/p5/outer場、正確な初期z40採用角と最終角、各コード・材料・ROI統計を収録。全中間mesh/potentialはprovenance/omitted_originals.jsonから元の完全アーカイブを参照。原本SHAは以前の回収照合を継承し、今回コピーした全ファイルは再照合する。
reference/original_codeの古い出力パスは凍結記録。能動templateとtoolsは旧ケースを参照せず、このフォルダ単独から新runを作成する。
''')
write('provenance/build_summary.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),copied_files=len(copied),copied_bytes=sum(x['bytes'] for x in copied),omitted_files=len(omitted),omitted_bytes=sum(x['bytes'] for x in omitted),source_originals_unchanged_and_copies_SHA256_verified=True,active_physics_changes=False,active_changes='UTF8 reads, resource profile parameters, portable orchestration, accurate concurrency metadata only',new_FEM_solves=0,new_GPU_installations=0))
for n in ['runs','artifacts','validation']:(T/n).mkdir(exist_ok=True)
print(json.dumps(read(T/'provenance/build_summary.json')))
