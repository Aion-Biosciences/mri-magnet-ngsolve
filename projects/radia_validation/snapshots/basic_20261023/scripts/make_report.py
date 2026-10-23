import os,json,pathlib,hashlib,csv,datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(ROOT/'mplconfig')
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
def load(name):return json.loads((ROOT/'results'/(name+'.json')).read_text(encoding='utf-8'))
probe=load('probe');a=load('analytic');p=load('planar');c=load('compression');f=load('compression_far');o=load('objective_demo');m=load('material_adapter');r=load('recoil_api')
names=['probe','analytic','planar','compression','compression_far','objective_demo','material_adapter','recoil_api']
rows=[]
for name in names:
    d=load(name);rows.append({'test':name,'status':d['status'],'elapsed_s':d['elapsed_s'],'peak_working_set_MiB':d['memory']['peak_wset']/2**20,'cpu_s':d.get('cpu_s')})
with (ROOT/'results'/'run_summary.csv').open('w',newline='',encoding='utf-8') as fh:
    w=csv.DictWriter(fh,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
fig,axs=plt.subplots(2,2,figsize=(10,7))
axs[0,0].plot([q['n_el'] for q in p['disk']],[q['relative_vector_error']*1e6 for q in p['disk']],'o-');axs[0,0].set(xlabel='Iron elements',ylabel='Relative M error [ppm]',title='Nonlinear disk vs exact demag relation')
bars=p['magnet_iron'];ref=np.array(bars[-1]['B_T']);err=[np.max(np.linalg.norm(np.array(q['B_T'])-ref,axis=1)/np.linalg.norm(ref,axis=1))*1e6 for q in bars[:-1]]
axs[0,1].plot([q['n_el'] for q in bars[:-1]],err,'o-');axs[0,1].set(xlabel='Iron elements',ylabel='Field difference [ppm]',title='Bar vs finest sampled mesh (not exact)')
xx=np.arange(3);axs[1,0].bar(xx-.17,[q['fresh_solve_field_s']*1e3 for q in p['reuse']],.34,label='Fresh');axs[1,0].bar(xx+.17,[q['reuse_projection_solve_field_s']*1e3 for q in p['reuse']],.34,label='Reuse');axs[1,0].set(xticks=xx,xticklabels=['Base','Rotate + shift 1','Rotate + shift 2'],ylabel='Wall time [ms]',title='Fixed iron operator, tiny model');axs[1,0].legend()
lc=m['law_check'];axs[1,1].semilogx(lc['H_A_m'][1:],lc['exact_inverse_B_T'][1:],label='Preserved H(B), inverted');axs[1,1].semilogx(lc['H_A_m'][1:],lc['standard_B_T'][1:],'--',label='Radia table B(H)');axs[1,1].set(xlabel='H [A/m]',ylabel='B [T]',title='Same knots do not mean same law');axs[1,1].legend(fontsize=8)
fig.tight_layout();fig.savefig(ROOT/'results'/'planar_validation.png',dpi=170);plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(10,3.5))
hist=o['history'];axs[0].plot([q['cv_ppm'] for q in hist[13:]],'o-',ms=3);axs[0].set(xlabel='Optimizer function evaluation',ylabel='CV [ppm]',title='Toy 2-variable optimization, fixed ROI')
axs[1].loglog([q['eps'] for q in f['cases']],[q['relative_demag_action_error'] for q in f['cases']],'o-');axs[1].set(xlabel='ACA tolerance',ylabel='Relative action difference',title='Two-island H-matrix vs dense quadrature');fig.tight_layout();fig.savefig(ROOT/'results'/'optimization_compression.png',dpi=170);plt.close(fig)
hashes=json.loads((ROOT/'metadata'/'existing_reference_hashes.json').read_text());verify=[]
for entry in hashes:
    current=hashlib.sha256(pathlib.Path(entry['path']).read_bytes()).hexdigest();verify.append({**entry,'current_sha256':current,'unchanged_since_read_copy':current==entry['sha256']})
(ROOT/'metadata'/'existing_reference_verification.json').write_text(json.dumps(verify,indent=2),encoding='utf-8')
table='\n'.join('| {test} | {status} | {elapsed_s:.3f} | {peak_working_set_MiB:.1f} |'.format(**q) for q in rows)
mesh_delta=np.max(np.linalg.norm(np.array(bars[-2]['B_T'])-ref,axis=1)/np.linalg.norm(ref,axis=1))*1e6
tol_delta=np.max(np.abs(np.array(p['nonlinear_tolerance'][0]['B_T'])-np.array(p['nonlinear_tolerance'][-1]['B_T'])))
material_field_delta=abs(m['cases'][0]['B_T'][1][1]-m['cases'][1]['B_T'][1][1])
report=f'''# Radia 5.3.3 — Deer 環境適合・小規模検証 中間報告

[追加説明：3.28 ppmの平均・ノルム、分割、時間の計測区間と試行回数](REPORT_ADDENDUM.md)。この追記は保存済み記録の読み取りのみで作成した。

作成 UTC: {datetime.datetime.now(datetime.timezone.utc).isoformat()}

**結論: 独立検証と固定ヨークを再利用する粗い候補探索の候補として有望。現行 NGSolve 2D 本番の置換判断は保留。**
指定された ksugahar/Radia の NGSolve 拡張を実際に導入し、有限 3D 磁石の独立解析検証、非線形 2D、剛体変換、有限差分、短い最適化、材料則アダプターと行列再利用を実行した。古典的 ESRF Radia の説明だけで評価していない。後続の大規模計算・本番 12 変数の最適化は開始していない。

## 配布物と隔離

- ホスト DEER、Windows x64、既存の Python 3.12.13 ランタイムから専用 `.venv` を作成。`include-system-site-packages=false`。既存 NGSolve の更新・ダウングレードは実施していない。
- [PyPI JSON](https://pypi.org/pypi/radia/5.3.3/json) と wheel の METADATA の双方で Radia 5.3.3、cp312-cp312-win_amd64 を確認。
- wheel SHA256: `0e2a43900f6b7331dd3bc4a2aa8ba917545e9dc56be50514de840b5e66d34f23`。
- 必須依存は **ngsolve==6.2.2608 / netgen-mesher==6.2.2608**。PyPI 本文の 6.2.2607 表記と不一致。実 wheel の指定を優先し、インストール後も 6.2.2608 を確認した。
- 主要依存: numpy 2.5.4、scipy 1.18.1、h5py 3.16.0、threadpoolctl 3.7.0、mkl/intel runtime 2026.2.0。全29件は `metadata/requirements-lock.txt` と `results/probe.json`。依存整合チェックは成功。
- [PyPI provenance](https://pypi.org/project/radia/#files) は GitHub Actions、公開元 ksugahar/Radia、コミット `9ffb933fe933153fa51831b223ee45d5d2eae90e`。provenance JSON を保存。wheel とこのコミットの `_vim2d.py` は改行正規化後に一致。SHA の差は改行由来で、内容を照合した。
- License-Expression は `Apache-2.0 AND LicenseRef-ESRF-Radia AND MIT AND MPL-2.0`。LICENSE / NOTICE / THIRD_PARTY_NOTICES / Apache 全文と sparseSolv のライセンスを wheel から保存。単一 MIT として扱わない。インストール時は既知の PyPI 科学計算依存のみ、ソースビルド・有料製品・MCP 登録はなし。
- 全 solver プロセスを BELOW_NORMAL、NGSolve/BLAS/OpenMP 1 スレッドに設定。threadpoolctl による実値も保存。外部へのプロジェクトデータ送信、Git commit/push、アカウント・セキュリティ設定変更はなし。

## 実行時間とピーク RAM

時間は各 Python 内での import 等を含む壁時計時間。RAM は Windows のプロセス peak working set。既存タスクとの並行稼働環境での一回の小規模測定なので、性能ベンチマークの代用にはしない。

| 試験 | 状態 | 秒 | ピーク MiB |
|---|---|---:|---:|
{table}

`.venv` 導入は uv ログで依存準備 13.30 秒、インストール 1.00 秒。導入工程のピーク RAM は未計測。最初の `planar_test-process.json` の sampled RSS は Windows venv launcher だけを観測しているため採用しない。上表は実計算プロセス自身の OS peak を採用。以後のガードは子孫も監視し、60–90秒・1 GiB の上限を設定した。上限による停止はない。

## 有限 3D 磁石 — 実行済み

試験専用 10 mm 立方体、Br=1.2 T、M=Br/μ0 A/m、評価点 (0,0,20 mm)。本番の有限奥行き・ROI 体積を設定したものではない。

- 公式例 Bz={a['official']['B_T'][2]:.14f} T。独立な軸上立体角解析式との差 {a['official']['abs_error_T']:.3g} T。
- 別の 10×8×6 mm 角柱、斜め磁化・複数軸外点で、独立な表面磁荷 Coulomb 積分と比較。最大ベクトル相対差 {a['surface_reference']['max_relative_vector_error']:.3g}、最大成分差 {a['surface_reference']['max_abs_T']:.3g} T。参照 Gauss 16→32 の差 {a['surface_reference']['reference_16_to_32_max_abs_T']:.3g} T。
- 磁化反転・2倍化、幾何と観測点の同時3倍化、平行移動・剛体回転が整合。最大変換差は 7.2e-17 T 未満。回転は形状と磁化を同時に変換した。
- 双極子遠方近似との差は 50/100/200/400 mm で 0.9226/0.2304/0.05757/0.01439%。距離とともに減少し、有限サイズ効果に整合。
- 固定観測点での中心有限差分は角度・x位置とも刻みを縮小して安定。最後の二刻み間の相対変化は角度 {a['fd_theta_last_relative_change']:.3g}、位置 {a['fd_x_last_relative_change']:.3g}。

![有限3D検証](results/analytic_validation.png)

## 2D 非線形・ヨーク再利用 — 実行済み

`vim.PlanarSolve` / `PlanarDemagBody` が実在し、三角形 HDiv BDM1 と非線形 Picard 解が動作。試験は周囲の空気メッシュを作らず、磁性体だけをメッシュ化した。

円半径5 mm、Hext=(0,3e5) A/m、合成 M(H)=1.2e6 tanh(H/1e5) の表を用い、API と同じ表補間に対して独立な円の反磁場関係 `M = Mlaw(Hext - M/2)` をスカラー求根した。24要素→58要素で平均磁化相対差 4.21 ppm→3.28 ppm。最初の maxh 4 mm と2.5 mm は同じ24要素となったため、3段階の独立メッシュ収束ではない。最大194 DOF。これはこの幾何・材料則の平均磁化検証であり、本番 ROI の ppm 精度保証ではない。

4 mm角固定磁化磁石と16×4 mm合成鉄材の例を別途実行。鉄材8/30/132要素（34/110/436 DOF）、3つの空気中観測点を使用。場は `μ0*(H_PM + H_iron)` として全寄与を合算。30→132要素の最大ベクトル相対変化は {mesh_delta:.3f} ppm。これは細かい側を基準とする差で、真値誤差ではない。非線形許容値1e-4/1e-6/1e-8の最大成分差は {tol_delta:.3g} T。残差だけで物理精度を判定していない。

同一鉄材 body/ChargeGram を再利用し、磁石角度と位置を3候補に変更。新規構築との場の差は今回すべて0（同じ離散系、保存された数値精度）。新規求解+場評価 27.9–31.9 ms、再利用時の投影+非線形求解+場評価 3.79–3.88 ms。磁石メッシュ準備は両者の比較タイマー外。最初のbody構築は別の同一サイズ試験で25.6 ms。速度比はこの小例に限る。

### recoil と API 制限

- `PlanarSolve(..., magnets=[(mesh,M),...])` は一方向の固定磁化源。単一軟磁性材のみで、辞書の領域別材料や埋め込み PM は未配線。
- **一般の `vim.Solve(mesh2d,mu_r=1.05,B_r=(0,1.2))` は単体2D recoilを実行できた。** 円柱の厳密な平均磁化 `Br/μ0 / (1+(μr-1)/2)` との差は {r['single_2d_recoil']['relative_vector_error']*1e6:.4f} ppm。したがって「Radiaは2D recoil未対応」と一括して言うのは誤り。
- しかし `vim.CoupledBody(mesh2d,...)` は実行時に `ValueError: vim.CoupledBody requires a 3D NGSolve mesh`。単体対応は、複数2D recoil磁石＋非線形ヨークの相互結合が完成している証拠にはならない。独自のブロック反復の構築・検証は未実行。

## 現行鋼材の補間を保つ方法

既存 snapshot の `material_law.py` と設定だけを読み取りコピー。ma2015 の **PCHIP H(B)**、B>1.91 T の C1 真空傾き漸近 tail、遷移0.05 Tを保持。既存ファイルでは実行せず、コピーを独立環境から `-B` で参照した。

Radia標準 `law_from_table` は PCHIP **B(H)**、上限Hを超えると一定M。元の点列が同じでも同じ構成則ではない。検査点で B の差は最大 {m['law_check']['max_abs_B_difference_standard_table_T']:.6f} T（元表の範囲内を含む）。この差を solver 誤差として扱ってはいけない。

元 H(B) を brentq で反転する callable M(H), χ(H) を `PlanarDemagBody.solve_nonlinear` に渡して動作確認した。反転残差の最大は {m['law_check']['max_abs_inversion_residual_A_m']:.3g} A/m（0–1e6 A/m の検査点）。小鉄材モデルでは13反復、約57 msで収束。Radia標準表を使った場合との差は中央観測点で {material_field_delta:.3g} T（約 {material_field_delta/m['cases'][0]['B_T'][1][1]*1e6:.2f} ppm）。本番モデルをこの材料アダプターで計算したわけではない。

![平面検証](results/planar_validation.png)

## 行列メモリ・圧縮誤差

空気メッシュ不要と、磁性体同士の全域相互作用の計算量は別問題。理論的な非圧縮 double 行列は電荷数Nに対し8N² bytes。H行列は遠隔ブロックを低ランク化するが、近接ブロックは密で、圧縮率は形状・分割・許容値に依存する。大規模メモリ則・速度・ピークRAMは未検証。

連続した小鉄材では電荷212、16ブロックすべて密。Gramは0.343 MiBで圧縮利益なし。同じ求積の dense backend との作用差は3.60e-14。

別の離れた2島形状では電荷196、低ランクブロック2。dense 0.293 MiBに対し0.151–0.154 MiB。eps=1e-3/1e-5/1e-7 で、固定乱数ベクトルの反磁場作用の相対差は 1.67e-5 / 4.86e-8 / 4.35e-8。これは一ベクトルの作用差であり、作用素ノルム上界やROI場の誤差保証ではない。また比較する dense 側も同一求積なので、求積・メッシュ誤差はこの比較から除かれている。最後の精度停滞も保存した。

## 最適化・微分・並列化

小例で角度とx位置の2変数、ROI中心(0,18) mm・半軸(5,1) mm、面積重み付き160点、**CV=1e6×RMS(|B|-平均)/平均** を実装。一次傾斜除去なし、平均磁場下限なし。これは目的関数の扱いを確かめる試験で、本番の4磁石・12変数ではない。中心有限差分は刻み1e-3→3e-4→1e-4で安定。SciPy L-BFGS-Bは5反復/21評価で停止条件を満たし、CV 85325.74→83032.43 ppm。この値を本番の既存成績と比較しない。

公開ソースには密度随伴に加え、`topology_optimization.production_vim_rms_adjoint_gradient_streaming` 等の形状微分もある。対象サンプリングはtet/hex/wedgeで、線形 inv_chi、指定された応答行列・その微分を使う経路。本番の非線形平面2D、移動・回転する4磁石、平均|B|で正規化したCVの12変数を自動で微分する完成APIは今回確認・実行していない。形状微分が全くないとも、目的関数まで自動対応とも結論しない。汎用自動微分の検証、随伴と有限差分の一致試験も未実行。

NGSolve TaskManager/native C++ の並列経路はAPIとソースで確認し、今回は1スレッドのみ実行。並列スケーリング、候補間プロセス並列、安全な同時アクセスは未検証。旧形式Radiaオブジェクトはグローバルhandle管理を使うため、候補同時評価の安全性も別試験が必要。

![最適化と圧縮](results/optimization_compression.png)

## 役割の判断と次に必要な比較

| 役割 | 現時点の判断 |
|---|---|
| 現行 solver の全面代替 | 保留。2D多体recoil結合、同じ材料則、同じ本番ROI・メッシュ収束・12変数微分の確認が残る |
| 独立検証 | 有用。解析PM磁場を独立積分と検証済み。ただしNGSolve空間とランタイムを共有するので完全に独立した実装全体とはいえない |
| 粗い候補探索 | 有望。固定M近似なら鉄材演算子再利用を実証。μr=1.05とのモデル差や候補順位の安定性は未検証 |
| 併用 | 推奨候補。Radiaで候補を絞り、元のNGSolveでμr=1.05・同じH(B)・本番CVを再評価する流れを次に検証 |

次段階は、両solverを検証用μr=1・同じH(B)・同じ2D幾何に揃えた少数候補の比較。メッシュと非線形許容値を詰め、CVだけでなく場の成分・平均・候補順位を評価する。その後μr=1.05を戻した差をモデル差として分離する。固定ヨーク再利用は保持できる可能性が高いが、recoilを含む相互結合での演算子と変換の扱いは別途実装検証が必要。

実本番の12変数最適化、既存NGSolveの新規求解、有限3D本番計算、随伴/AD、並列性能、大規模圧縮試験は**未実行**。有限奥行きとROI体積は新規設定していない。過去の2D値との不一致を有限3Dの数値誤差として比較していない。

## 失敗・制限・保存内容

- 初回標準venvの ensurepip が失敗したがPython環境本体は作成されていた。uvを専用環境に向けて導入し復旧。システムpipを変更していない。
- 初回probeのJSON保存はndarrayのシリアライズで失敗。list化して再実行成功。`logs/probe.log` に保存。
- 初回圧縮試験はbool propertyを関数として呼んだ試験コードの誤り。修正して成功。`compression-first-failed.json/.log`を保持。
- 2D CoupledBody は上記のAPI制約で拒否。これはソルバーの計算失敗でも許可拒否でもなく、対応次元の制限。回避用の3D本番条件は作っていない。
- sandbox内の最初のPyPI取得は名前解決失敗。指定済み配布元からの取得はsandbox外ネットワーク許可で成功し、ダウンロードと導入を完了。未解決の承認拒否・結果不明の操作はない。
- `inputs/`: 形状、材料、ROI点・重み、保存メッシュ、既存設定の読み取りコピー。`scripts/`: 全実行コード。`results/`: JSON/CSV/PNG。`logs/`: 生ログ・失敗ログ。`metadata/`: PyPI JSON、provenance、依存固定、参照ハッシュ。`source/`: wheel展開と公開コミットの文書。`downloads/`:元wheel。
- 参照した既存6ファイルは読み取りコピー時と終了時のSHA256が一致（`metadata/existing_reference_verification.json`）。既存プロジェクト全体の再ハッシュや別タスクの結果監視は実施していない。本作業の書き込み先はこの検証フォルダだけ。

保存先: `{ROOT}`

再実行手順は `REPRODUCE.md`。各数値の元JSONと図に到達できるよう、`metadata/artifact_manifest.json` にファイル一覧とSHA256を保存する。
'''
(ROOT/'REPORT.md').write_text(report,encoding='utf-8')
manifest=[]
for folder in ['metadata','inputs','scripts','results','logs','source','downloads']:
    for path in sorted((ROOT/folder).rglob('*')):
        if path.is_file() and path.name!='artifact_manifest.json':
            b=path.read_bytes();manifest.append({'path':str(path.relative_to(ROOT)),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
for file in ['REPORT.md','REPORT_ADDENDUM.md','REPRODUCE.md']:
    path=ROOT/file
    if path.exists():b=path.read_bytes();manifest.append({'path':file,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
(ROOT/'metadata'/'artifact_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print(json.dumps({'report':str(ROOT/'REPORT.md'),'runs':rows,'mesh_last_delta_ppm':mesh_delta,'artifacts':len(manifest),'reference_hashes_unchanged':all(x['unchanged_since_read_copy'] for x in verify)},indent=2))
