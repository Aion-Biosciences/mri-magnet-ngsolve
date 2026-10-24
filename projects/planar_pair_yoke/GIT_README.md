# 平面2D・対向主磁石とヨークのGit管理

## 最新保存：停留点高さ系列（2026-10-24 UTC）

[11試行の比較](../../docs/STATIONARY_HEIGHT_20261024.md)／[保存台帳](catalog/stationary_height_20261024/README.md)／[再現準備](../../docs/STATIONARY_HEIGHT_REPRODUCE_20261024.md)。最新は外向き15度主磁石・鋼くさび・厚12 mmヨーク、固定30磁石の磁化角/強度を左右15ペアに縮約した第一段階です。高さ65.312765 mm、29反復の45分ガード停止・未収束。ROI均一性最小化や3Dの結果ではありません。

以下の「最新」は過去の保存時点の記録です。

2026-10-23追記：[2D性能調査](snapshots/cpu_gpu_feasibility_20261023/README.md) と [有限奥行3D/Radiaを含む日別記録](../../docs/SESSION_20261023.md) を追加。2D最適化結果自体は更新していません。下記の「端効果未評価」は前回保存時点の記述です。

最新保存は2026-10-22 JSTの第二段階12変数（角度4＋高さ4＋横位置4）です。これは軸対称モデルとは別の平面2D Ay・無限奥行きモデルで、実物奥行き60 mmの端効果は未評価です。

- [最新の条件・コード・結果](snapshots/a60_stage2_angle_x_height12_roi10_20261022/README.md)／[保存時の注意](snapshots/a60_stage2_angle_x_height12_roi10_20261022/IMPORT_NOTE.md)
- [最新の7ページPDF](snapshots/a60_stage2_angle_x_height12_roi10_20261022/figures/angle_x_height12_report.pdf)
- [全体カラー |B| 図](snapshots/a60_stage2_angle_x_height12_roi10_20261022/figures/field_norm_whole.png)／[ROI ppm図](snapshots/a60_stage2_angle_x_height12_roi10_20261022/figures/ROI_center_normalized_ppm_final.png)
- [24件の結果索引](catalog/README.md)／[今日の5ケースと再現・Git操作](../../docs/PLANAR_20261022.md)

最新のcold RMSは2543.841190 ppm、平均55.962293621 mT、中心55.995635448 mTです。30反復上限で未収束です。外側5 mm角・内側3 mm角、N40係数1、本体と磁化を同時回転、楕円ROI中心(0,18) mm・全幅10 mm・全厚2 mmを固定しています。高さは元z5基準[3,7] mm、xは基準位置±2 mm、実形状の非干渉を保持。一次傾斜を除かない面積平均基準RMSで、平均場下限は設けていません。

直前の[第一段階z5原本](snapshots/a60_inner_return_roi10_20261021/README.md)を含む既存成果は保持しています。第一段階は全て3 mm角・本体固定・Br倍率可変であり、第二段階と同じ設計条件ではありません。今日のz7固定第二段階は最終検証途中でユーザー停止し、図/PDF未作成です。詳しい停止理由は日別索引にあります。

`snapshots/`と`reports/`は凍結コピーです。中で求解・後処理・作図スクリプトを実行しないでください。将来の計算は一意の`runs/<run-id>/`に準備し、ケース固有寸法と元PCへのパス依存を確認してください。汎用run生成CLIは未統合です。

原本のTASK3は`C:\Users\shiro\Documents\Codex\2026-10-20\task-3`です。メッシュ・解・配列・ZIP・キャッシュはGit対象外で、原本を削除していません。コピーと全原本のSHA-256はcatalogに保存します。Gitだけでは生データを復元できず、別媒体バックアップは今回未実施です。rootの旧READMEはA50初回解析の歴史的記録です。

日々の操作は上記の保存手順を参照してください。private originを維持し、force push・履歴改変・他プロジェクトの変更は行いません。
