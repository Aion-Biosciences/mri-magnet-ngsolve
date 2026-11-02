分割20 mm外側磁石 設計候補カタログ
作成日: 2026-11-02 / 環境: Deer / NGsolve_fast

入口
  output/pdf/segmented_outer20_design_catalog.pdf  日本語A4・13ページ・画像埋込済み
  comparison.csv                               初期/採用値・外角・停止理由・時間
  validation_comparison.csv                    制約余裕・独立検証の比較
  catalog_data.json                            編集可能な収録データ
  figures/                                     カタログ用の全PNG
  sources/A...D/                               元設定、検証記録、既存図、角度CSV
  data/A...D/catalog_axis.csv                   軸上全B成分、|B|、局所勾配、p4/p5
  data/A...D/*.npz                             図再生成用の保存配列
  axis_quality.json                           p4/p5差・差分刻み照合・ゼロ点候補
  source_manifest.json                        元runのパス、SHA256、コピーの対応
  technical_QA.json / visual_QA.json           技術照合 / レンダリング目視記録
  deliverables_manifest.json                  カタログ内ファイルのSHA256一覧

収録候補
  A: opt_outer3_slit_depth62_z36_20261101_v1 / 評価12 / 30変数
  B: opt_outer3_slit_depth62_z32_20261102_v1 / 評価30 / 30変数
  C: opt_outer2_lower1_depth62_z50_20261102_v2 / 評価151 / 29変数
  D: opt_outer2_lower1_depth62_z40_20261102_v1 / 評価153 / 29変数
  Aは行列対称性ガード、B/Cは反復上限、Dは境界感度安定性ガードで終了。
  採用場の独立検証合格と、最適性の未認証を区別する。
  Cは旧v1の3反復とv2の27反復を合わせて30反復。評価番号は反復数ではない。
  旧連続接続ヨークv1/v2、Cの途中v1を独立した完成候補として数えない。

編集・再生成（PowerShell、カタログフォルダで実行）
  & 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe' -B build_figures.py
  & 'C:\Users\shiro\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -B build_catalog.py
  & 'C:\Users\shiro\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -B verify_catalog.py
  図は保存NPZ、PDFはPNG/JSONから作成する。上記にNGSolve求解は含まない。
  build_catalog.pyの文章・配置、catalog_data.jsonの表示データを編集できる。
  原本数値の変更は出典整合を壊すので、再計算結果と混ぜないこと。
  collect_sources.pyは最初の棚卸し用で、同フォルダへの再実行を拒否する。

保存場から再抽出する場合のみ（通常は不要、NGSolveの既存WSL環境が必要）
  wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/dev/NGsolve_fast/runs/opt_outer2_lower1_depth62_z40_20261102_v1/linux_python.sh /mnt/c/dev/NGsolve_fast/catalog/outer20_segmented_20261102_v1/sample_saved_fields.py --case A
  --case は A/B/C/D。各プロセスは1スレッド。既存mesh/potentialを読み、新規求解・メッシュ生成をしない。
  A/Bの軸は今回新規に保存場から抽出。C/Dの軸は既存axis_z50/axis_z40を再利用した。
  全体x-z分布は4候補ともcold p4保存場から抽出。元ファイルの読前/読後ハッシュ一致を確認。

数値・図の定義
  raw RMS: ROI内 |B| の体積標準偏差 / 体積平均 |B| × 1e6。
  detrended RMS: 同じROIの3D一次傾斜除去残差、同じ平均で無次元化。
  3D fit gradient: 体積重み一次フィットのベクトルgのノルム。
  軸局所勾配: x=y=0の空気領域で d|B|/dz。主成分BxやBzそのものとは異なる。
  軸は0.05 mm刻み。要素内ポテンシャルHessianによる直接微分と
  h=0.025/0.05/0.1/0.2 mm差分、p4/p5を比較した。
  |B|と微分は要素境界で線を切って描画し、偽の連続線を避けた。
  2〜30 mmの近傍ピークは次数依存が大きく未認証。ゼロ点の細かい数値を設計保証に使わない。
  Bの30 mm付近の局所最大候補はp4 z=30.3055207 mm、p5 z=30.3015194 mm。
  全体磁場は共通対数色域0.1〜2000 mT。ROI磁場はケースごとの色域、
  ROI残差は共通±30000 ppm。ROI小図は視認性のため縦横比を変更。
  3D配置は既存の実形状・XYZ等縮尺画像を再利用。

制約と範囲
  ROI/配置/自由度が異なるため、ケース間のRMS/Jで単純な順位付けをしない。
  下限28 mT、非接触0.5 mm、残厚3 mm、角度範囲、λは元条件どおり。
  スリットの数値CAD成立は確認済み。加工工具・公差・鋭角・実組立性は未認証。
  時間は元runの実測値。Aは準備から元報告書までを復元、Cは失敗と回復を含む。
  Dの全体経過は最初の保存拒否を含み、その後の再試行は含まない。
  今回カタログ作業に追加最適化、全場求解、Git操作、Spaceアップロードはない。
  元の大容量mesh/potentialは元runに保全し、本フォルダには複製していない。
