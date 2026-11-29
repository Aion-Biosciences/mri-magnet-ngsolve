# A60 有限奥行3Dの評価と性能試験

平面2Dと別のH1磁気スカラーポテンシャル定式化です。`models/3d` の予約領域へ実装を混ぜず、2026-10-23に承認・実行済みの研究を凍結保存しました。軸対称・平面2Dの既存コードと成果を維持します。

- [有限奥行60 mm・固定12変数配置の評価](snapshots/depth60_fixed12_20261023/README.md)
- [CPU評価器の高速化](snapshots/acceleration_fixed12_20261023/README.md)
- [正しい遮蔽を持つ配置図・WebGL2閲覧](snapshots/geometry_webgl_fix_20261023/README.md)
- [4角度の形状随伴・CPU/GPU実測](snapshots/angle4_cpu_gpu_20261023/README.md)
- [全研究の経緯と未検証点](../../docs/SESSION_20261023.md)／[復元手順](../../docs/REPRODUCE_20261023.md)

最新の配置表示は [修正版](snapshots/geometry_webgl_fix_20261023/figures/geometry_corrected_default.png) と [反対視点](snapshots/geometry_webgl_fix_20261023/figures/geometry_corrected_opposite.png) です。[回転できるローカルHTML](snapshots/geometry_webgl_fix_20261023/viewer/geometry_depthbuffer.html) は外部通信不要です。有限奥行レポートに残る半透明mplot3d図は歴史的な旧版で、最新の配置表示として使いません。物理形状・計算結果は変更していません。

全磁石μr=1.05、元Br/非線形鋼則を維持。3D最適化本番と体積ROIの仕様は未確定。4角度は中央断面を仮目的にした局所勾配/性能検証であり、最適化完了ではありません。
snapshotsは凍結、書き込み実行禁止。新しい別作業フォルダを準備してください。


## 2026-11-07 の保存結果

- [奥行70 mm・外側13°固定・上中段3 mm角追加（82磁石・24変数、ROI36）](snapshots/session_20261107_fixedouter_add3mid_roi36/README.md)：30反復上限の最良可行候補。独立cold・p5・外境界・ROI積分検証済み。


## 2026-11-08 の保存結果

- [ヨーク11.5 mm・98磁石構成の提案とROI36/40最適化](snapshots/session_20261108_yoke11p5_magnet98/README.md)：2提案・3最適化。3件とも30反復上限の可行候補。ROI40は一部検証を継承した限定範囲の検証です。

## 2026-11-09 の保存結果

- [Magnet Studio GUI・機能仕様・18ケース閲覧データ](snapshots/session_20261109_magnet_gui/README.md)：条件編集・3D表示・CAD干渉診断の第1〜2段階。FEM/最適化起動は未接続。原本と稼働中GUIを維持し、別コピーで軽量検証を実行。


## 2026-11-12 の保存結果

- [Magnet Studio 0.4の配列編集・GPU解析・随伴最適化](snapshots/session_20261112_magnet_gui_solver/README.md)：現行コード・仕様・保存プロジェクト・37 runの軽量記録。失敗/中止、反復上限、独立検証未実施を区別して保存しています。

## 2026-11-26 の保存結果

- [Magnet Studio・Fusion 360連携の更新と追加13 run](snapshots/session_20261126_magnet_gui_fusion/README.md)：保存結果の再利用とXZ断面出力。原本の磁場・メッシュは維持し、今回の新規FEM計算は行っていません。

## 2026-11-30 snapshot

- [Magnet Studio NMR / RF stages 1-4](snapshots/20261130_rf/README.md): source, validation and compact RF run records.
