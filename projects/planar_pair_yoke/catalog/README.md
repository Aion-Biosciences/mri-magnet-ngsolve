2026-10-24追加：[停留点高さ11試行](stationary_height_20261024/README.md)。4磁石、8磁石の上限30/45/70、A80構成、対称24磁石、主磁石傾斜10/15度、5層30磁石を保存。以下の既存索引は保全しています。

2026-10-23追加：[今回の2D性能・3D・Radia索引](../../../catalog/session_20261023/README.md)。以下の既存24件は保持しています。

# 保存結果索引（2026-10-22 JST 更新）

既存19件を保持し、今回5件を追加しました（計24件）。[日別の条件・状態](daily_20261022.json)、[取り込みと全原本ハッシュ](daily_20261022_import_manifest.json)、[保存・再現手順](../../../docs/PLANAR_20261022.md)を参照してください。

- [第二段階・z5固定](../snapshots/a60_stage2_outer_in1_shape_adjoint_20261021/README.md)：RMS 2825.262 ppm、30反復。
- [第一段階・z7.5固定](../snapshots/a60_stage1_z7p5_roi10_20261022/README.md)：RMS 1340.819 ppm、30反復。
- [第二段階・z7固定／検証停止](../snapshots/a60_stage2_z7_paused_20261022/README.md)：RMS 4544.138 ppm、27反復。
- [第二段階・角度＋高さ8変数](../snapshots/a60_stage2_angle_height8_roi10_20261022/README.md)：RMS 2747.956 ppm、30反復。
- [第二段階・角度＋高さ＋横位置12変数](../snapshots/a60_stage2_angle_x_height12_roi10_20261022/README.md)：RMS 2543.841 ppm、30反復。

z7固定は検証途中停止・図なし、他の今回4件は30反復上限で未収束です。下記は初回移行時の19件の索引です。

---

# 平面2Dの保存結果索引

原本は削除・変更せずローカルに保持しています。Gitのコードスナップショットは最新1ケースです。
各レポートの寸法・ROI・材料・停止理由を確認してください。異なるROIのRMSを同一問題の順位と解釈しないでください。

| run | Gitに保存したレポート | ローカル容量 MiB |
|---|---|---:|
| A40_delivery_finish_20261020 | [README](../reports/A40_delivery_finish_20261020/README.md) | 7.24 |
| A50_inner4_postprocess_accel_20261021 | [README](../reports/A50_inner4_postprocess_accel_20261021/README.md) | 644.23 |
| A50_inner_pair3_reversed_x9p5_no_center_20261020 | [README](../reports/A50_inner_pair3_reversed_x9p5_no_center_20261020/README.md) | 89.33 |
| A50_inner_pair4_reversed_x9p5_no_center_20261020 | [README](../reports/A50_inner_pair4_reversed_x9p5_no_center_20261020/README.md) | 91.20 |
| A50_inner_pair5_center5_mx_contact_20261020 | [README](../reports/A50_inner_pair5_center5_mx_contact_20261020/README.md) | 39.03 |
| A50_inner_pair5_no_center_20261020 | [README](../reports/A50_inner_pair5_no_center_20261020/README.md) | 98.89 |
| A50_inner_pair5_shift3_no_center_20261020 | [README](../reports/A50_inner_pair5_shift3_no_center_20261020/README.md) | 89.81 |
| A60_angle_strength10_opt_20261021 | [README](../reports/A60_angle_strength10_opt_20261021/README.md) | 42.46 |
| A60_five_inner3_rotating_ellipse_initial_20261021 | [README](../reports/A60_five_inner3_rotating_ellipse_initial_20261021/README.md) | 29.59 |
| A60_four_inner3_no_center_strength0to260_opt_20261021 | [README](../reports/A60_four_inner3_no_center_strength0to260_opt_20261021/README.md) | 50.22 |
| A60_four_inner3_no_center_strength0to300_opt_20261021 | [README](../reports/A60_four_inner3_no_center_strength0to300_opt_20261021/README.md) | 50.25 |
| A60_four_inner3_no_center_strength80_opt_20261021 | [README](../reports/A60_four_inner3_no_center_strength80_opt_20261021/README.md) | 46.96 |
| A60_four_inner3_outer2_inner_original_ROI10x2_strength300_opt30_20261021 | [README](../reports/A60_four_inner3_outer2_inner_original_ROI10x2_strength300_opt30_20261021/README.md) | 62.99 |
| A60_four_inner3_outward2_ROI10x2_strength300_opt50_20261021 | [README](../reports/A60_four_inner3_outward2_ROI10x2_strength300_opt50_20261021/README.md) | 63.00 |
| A60_four_inner3_ROI10x2_continue_to50_20261021 | [README](../reports/A60_four_inner3_ROI10x2_continue_to50_20261021/README.md) | 64.84 |
| A60_four_inner3_ROI10x2_strength0to300_opt_20261021 | [README](../reports/A60_four_inner3_ROI10x2_strength0to300_opt_20261021/README.md) | 63.83 |
| A60_four_inner3_strength300_Bnorm_20261021 | [README](../reports/A60_four_inner3_strength300_Bnorm_20261021/README.md) | 17.92 |
| A60_stage1_magnetization_opt_20261021 | [README](../reports/A60_stage1_magnetization_opt_20261021/README.md) | 39.12 |
| A60_stage1_recovery_20261021 | [README](../reports/A60_stage1_recovery_20261021/README.md) | 15.17 |

原本絶対パス・既存manifestのハッシュ・未統合範囲は [runs.json](runs.json)。
コピーした全ファイルの原本対応とSHA-256は [import_manifest.json](import_manifest.json)。
今回の再照合はコピー全件と直近2runの既存manifest全201ファイル。その他の生データ全件再ハッシュは実施していません。
