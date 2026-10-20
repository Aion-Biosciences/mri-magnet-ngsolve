# 実験索引

寸法・材料・目的関数の詳細は各実験の条件JSONと実装を正とします。フォルダ名のDとROIのDは異なる場合があります。履歴は実行せず参照用に保持します。

| フォルダ | 内容 | コピー数 | ローカル容量 MB |
|---|---|---:|---:|
| [ngsolve_d100_h25_t8_box45_45steel](../models/axisymmetric/experiments/ngsolve_d100_h25_t8_box45_45steel/) | D100・H25・初期厚8 | 246 | 203.64 |
| [ngsolve_d100_h30_t8_box45_45steel](../models/axisymmetric/experiments/ngsolve_d100_h30_t8_box45_45steel/) | D100・H30・初期厚8 | 236 | 193.87 |
| [ngsolve_d100_h35_45steel](../models/axisymmetric/experiments/ngsolve_d100_h35_45steel/) | D100・H35、45#鋼の設計 | 185 | 141.56 |
| [ngsolve_d100_h35_t8_box45_45steel](../models/axisymmetric/experiments/ngsolve_d100_h35_t8_box45_45steel/) | D100・H35・初期厚8、係数±4.5 | 197 | 151.26 |
| [ngsolve_femm_compare](../models/axisymmetric/experiments/ngsolve_femm_compare/) | 導入、FEMM比較、境界診断、H17再評価、随伴、速度、45#鋼の初期検討 | 1381 | 2449.63 |
| [ngsolve_h18_roi50_flat_start_variance30](../models/axisymmetric/experiments/ngsolve_h18_roi50_flat_start_variance30/) | H18・ROI D50、平坦から開始、今回の時間分析対象 | 555 | 782.46 |
| [ngsolve_h20_roi35_flat_start_variance30](../models/axisymmetric/experiments/ngsolve_h20_roi35_flat_start_variance30/) | H20・ROI D35、平坦から開始 | 414 | 502.86 |
| [ngsolve_h20_roi45_flat_start_variance30](../models/axisymmetric/experiments/ngsolve_h20_roi45_flat_start_variance30/) | H20・ROI D45、平坦から開始 | 536 | 742.42 |
| [ngsolve_h25_radial_variance_regularized](../models/axisymmetric/experiments/ngsolve_h25_radial_variance_regularized/) | H25、半径方向肉厚分散の正則化 | 241 | 137.21 |
| [ngsolve_h25_roi20_flat_start_variance30](../models/axisymmetric/experiments/ngsolve_h25_roi20_flat_start_variance30/) | H25・ROI D20、平坦から開始 | 317 | 188.66 |
| [ngsolve_h25_roi20_radial_variance30](../models/axisymmetric/experiments/ngsolve_h25_roi20_radial_variance30/) | H25・ROI D20、固定正則化係数 | 202 | 111.01 |
| [ngsolve_h25_roi25_radial_variance30](../models/axisymmetric/experiments/ngsolve_h25_roi25_radial_variance30/) | H25・ROI D25、固定正則化係数 | 240 | 117.61 |
| [ngsolve_h25_thickness_regularization_calibration](../models/axisymmetric/experiments/ngsolve_h25_thickness_regularization_calibration/) | H25の肉厚正則化係数の校正 | 36 | 1.79 |
| [ngsolve_h40_roi25_flat_start_variance30](../models/axisymmetric/experiments/ngsolve_h40_roi25_flat_start_variance30/) | H40・ROI D25、平坦から開始 | 280 | 232.78 |

各実験のREADME・条件ファイル・再現スクリプト・HTMLへの機械可読の対応は `catalog/experiments.json` にあります。

共通カーネルは `catalog/shared_components.json` にファイル名・SHA-256・使用実験を記録しています。同名でもハッシュが異なる版は統合していません。

旧Library登録結果は各 `deliverables/` にある既存登録台帳を保持しています。今回の整理による再アップロードは行っていません。
