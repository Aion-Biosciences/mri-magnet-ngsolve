# 104 mm 分割磁石・ROI高さ36 mm

このディレクトリは独立した計算runです。実行中の状態や最終採用状態は `status.json`、`results/optimization_result.json`、`independent_checks/results.json`、最終的には `completion.json` を確認してください。既存の結果へ再実行して上書きしないでください。

## 条件と初期値

- 外側は左右各20×20×20 mmの磁石5個、奥行間隙1 mm×4、全長104 mm。内側は19.6 mm×5と間隙1.5 mm×4。合計100磁石。
- 内側27角度、外側3角度（端の前後ペア・隣接ペア・中央）の計30変数。左右鏡映を維持。
- 最下段の5 mm角20個を1 mm下降済み。3 mm角内側磁石の+z2 mm移動も継承。今回は位置を変えない。
- ヨークの上側に幅1 mmの局所スリット、連続底部3 mm。ROIは全径15×10×3 mmの楕円体、中心(0,0,36) mm。z=0は中央ヨーク上面。
- 初期角度は前回104 mm・ROI40の検証済み採用候補 `eval_0126_fddf9e63c36f5c2b_linesearch` から継承。前回は反復上限で終了しており、最適性認証済みではない。`source/initial_angles.csv`、`source/initial_depth104_z40_verified.json`、`config/experiment.json` が実値。
- 固定重みλ=4.562227340614752e-5。目的は体積重み付き|B|の3D一次傾斜除去分散/平均²と、λ×傾斜norm²/(1 T/m)²の和。1 T/mはsoft目標。
- 平均28 mT以上、非接触間隙0.5 mm以上、ヨーク残厚3 mm以上、従来角度範囲を維持。

## 実行環境と数値経路

Lambda A100-SXM4-40GB、専用Python3.11環境を使用。依存関係はプロジェクトの `acceleration/requirements-gpu-linux.txt` と回収後の `reproduction/environment/` を参照。秘密鍵・認証情報はこの成果物の一部ではありません。

`linux_python.sh` は `NGSOLVE_FAST_ENV` と `NGSOLVE_FAST_DEPS` で専用環境の位置を指定できます。NGSolve本体と元の参照ソースは変更していません。FP64 GPU組立・CG/cuDSS・resident CSRとコンテキスト再利用を使い、CPUメッシュ生成・残差・BDDC構築・形状感度は残ります。

局所Schur補行列は検証済みのCholesky直接求解版 `code/cache_bddc.cpp` を使用。SHA256は `2c33524a6fa301147e95a7f7f0b2704b67739f81a53d46a461fccbea0e4e46c9`。逆行列との積を避け、閾値緩和や無条件対称化はしません。対称性ガード1e-12、非線形残差1e-12を維持します。

## 再現する順序

1. `tools/manage.py prepare --name <新規の名前> --profile local` で別runを作成し、本runの `code/`、材料データ、`config/`、初期値を明示的にコピーします。run名を参照するドライバーのパスも新runへ変更します。
2. 記録済みの隔離環境と同じ依存関係で拡張をビルドします。実行したビルド/スモークは `validation/` と回収後の `reproduction/remote_driver_source/`、プロジェクトの `artifacts/lambda104_z36_20261103/remote_build_preflight.py` を参照します。SSH接続操作自体は数値再現に不要です。
3. `outer5_lower1_depth104_z36_a100_design/run_preflight.py` が初期場、ROI積分、独立stock組立との一致、CPU/GPU随伴一致、Taylor、上限外角の片側独立再メッシュ差分を順に確認します。合格ファイルだけを手作業で作ることは禁止です。
4. 初期検証合格後に同ディレクトリの `run_optimization.py` を実行します。最大30主反復、cold/p5/外境界960 mm/ROI積分を順に検証します。最良可行解、反復上限、数値停止、収束判定を区別します。
5. 数値結果回収後、`local_finalize.py` は保存場の読み取り評価、最終幾何・実行経路監査と図を作ります。磁場の再求解や最適化は行いません。中心軸の処理は `artifacts/axis_depth104_z36_a100_20261103_v1/` にあります。
6. `build_report.py` で自己完結PDFを生成し、全ページをレンダリングして目視確認します。機械的な成功だけを画像QA扱いしません。

## 記録の読み方

`logs/iterations.csv` / `iterations.jsonl` の主反復と、線探索・境界差分の場評価、随伴workerは別です。`worker_stages.jsonl` が実際のworker起動時間です。初回感度のキャッシュ再利用と、最終callbackの後に発生する感度計算も時間内訳へ含めます。10秒間隔のGPU観測は瞬間的な最大値の保証ではありません。

中心Z軸の局所 d|B|/dz と、ROI体積に当てはめた3D一次傾斜normは別の量です。主成分Bxも|B|とは区別します。近傍z=2〜30 mmの次数依存が大きい場合、そのピーク値を確定値としません。

最終回収manifestは保存した原本のハッシュと、サーバーに保持した大きな中間場を区別します。回収操作ではサーバーのファイルを削除しません。最終結果の成立は独立検証と `completion.json` を確認してください。
