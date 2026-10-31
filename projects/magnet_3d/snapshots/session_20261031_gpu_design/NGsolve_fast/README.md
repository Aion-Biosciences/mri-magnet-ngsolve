# D05 CPU再現プロジェクト / GPU化検討への引き継ぎ

**RTX 5090でのCG/BDDC適用のGPU化と、CPUでの2右辺随伴法を実装・検証しました。** 実測結果は [RESULTS.txt](runs/gpu_adjoint_20261029T123102Z/output/RESULTS.txt)、再実行手順は [acceleration/README.txt](acceleration/README.txt) を参照してください。CPU基準の `reference/` と `template/` は保持しています。以下は元のCPU再現手順です。

最適化全体の比較は [optimization_acceleration/README.txt](optimization_acceleration/README.txt) に手順を追加しました。WSL内部タイマーとWindowsの経過時間に差を確認したため、全体の速度比にはWindowsホスト側の計時を使います。以前の単一求解の秒数はWSL内部タイマー値です。

**2026-10-30の途中比較:** GPU＋2随伴は30反復・51.70分で完走。CPU＋有限差分はユーザーの依頼により14反復・350.34分で停止しました。反復数換算は約14.5倍（完了反復の境界で切ると14.3倍）の推定、同じ目的Jを初期の10%／5%以下にするまでの実測比は約14.0倍／13.1倍です。CPU完走同士の比較と最終p5等の独立検証は未完了です。[途中比較レポート](runs/opt_e2e_gpu_v2_20261029T1900Z/output/PARTIAL_OPTIMIZATION_COMPARISON.txt) と [実測進捗図](runs/opt_e2e_gpu_v2_20261029T1900Z/output/partial_optimization_progress.png) を参照してください。

対象は20×20 mm主磁石2個＋内側18個の第二段階3D最適化D05。前半25反復は上限到達、その最良可行点から継続5反復でSLSQPが数値終了。厳密KKT・大域最適は未認証です。記録は `reference/phases/` に分離しています。

## 最初に実行する軽量コマンド

Windows PowerShell（既存Deer環境、インストール不要）:

```powershell
Set-Location C:\dev\NGsolve_fast
& C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe tools/manage.py dry-run
& C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe tools/manage.py smoke
& C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe tools/manage.py saved-field-smoke
```

Linuxでは、このフォルダ全体を任意の場所へコピーして、その環境でNGSolve等が利用できるPythonから実行:

```bash
cd /path/to/NGsolve_fast
python tools/manage.py dry-run
python tools/manage.py smoke
python tools/manage.py saved-field-smoke
```

requirements-cpu-reference.txtは検証した既存CPU依存バージョンの記録です。GPU用の環境準備は `acceleration/setup_linux_env.sh` を明示実行する方式で、通常のdry-runやprepareではインストールしません。LinuxのNGSolveがソースビルドの場合、既存環境のPATH/PYTHONPATH/LD_LIBRARY_PATHが正しく設定されたPythonを使用してください。

`dry-run`は設定・幾何・依存確認のみ。`smoke`は構文、依存import、保存ROIの再集計、極小unit-cube上の材料係数/AD確認のみ。`saved-field-smoke`は保存p5メッシュとポテンシャルを読み、場を評価しますが、再メッシュ・非線形/線形求解は行いません。デフォルト動作もdry-runです。

## 構成

- `template/`: 新しいrunへコピーする可搬なソルバ・メッシュ・材料・最適化・検証・描画コードと設定。
- `acceleration/`: 検証済みCUDA CG/BDDC、2右辺随伴、ベンチマークの追加コード。`tools/prepare_acceleration.py` がmanage.py経由で独立runを作成します。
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

## CPU基準を完全再実行する場合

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
