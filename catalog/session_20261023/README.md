# 2026-10-23 作業セッションの保存索引

対象は10月23日の2D性能調査、有限奥行3D評価、高速化、形状表示修正、JST日付をまたいだ4角度CPU/GPU試験と、並行したRadia検証です。数値計算を再実行せず、原本をコピーして保存しました。

| ID | 原本名と保存レポート | バイト同一コピー数 | MiB |
|---|---|---:|---:|
| `cpu2d` | [parallel_gpu_feasibility_20261023_0553](../../projects/planar_pair_yoke/snapshots/cpu_gpu_feasibility_20261023/README.md) | 76 | 0.60 |
| `depth3d` | [A60_3D_depth60_fixed12_20261023_0800](../../projects/magnet_3d/snapshots/depth60_fixed12_20261023/README.md) | 152 | 3.73 |
| `accel3d` | [A60_3D_acceleration_fixed12_20261023_1007](../../projects/magnet_3d/snapshots/acceleration_fixed12_20261023/README.md) | 84 | 0.59 |
| `webgl` | [A60_3D_geometry_webgl_fix_20261023_1105](../../projects/magnet_3d/snapshots/geometry_webgl_fix_20261023/README.md) | 49 | 1.19 |
| `angle4` | [A60_3D_angle4_CPU_GPU_20261023_1457](../../projects/magnet_3d/snapshots/angle4_cpu_gpu_20261023/README.md) | 209 | 0.86 |
| `radia_basic` | [radia_validation_20261023](../../projects/radia_validation/snapshots/basic_20261023/REPORT.md) | 64 | 0.66 |
| `radia_2d` | [radia_ngsolve_compare_mu1_prepare_20261023](../../projects/radia_validation/snapshots/planar_mu1_20261023/COMPARISON_REPORT.md) | 108 | 2.66 |
| `radia_3d` | [radia_3d_depth60_speed_20261023](../../projects/radia_validation/snapshots/depth60_speed_20261023/REPORT.md) | 117 | 2.31 |

[全体の判断・時系列](../../docs/SESSION_20261023.md)／[再現と復元](../../docs/REPRODUCE_20261023.md)／[全原本manifest](manifest.json)。
manifestの `source_root_default + source_relative` が正確な原本保存先です。`sha256` と `bytes` はコピー前に記録し、保存後に再照合します。
`tracked=false` はGitに本体を保存していません。`restorable_data=true` は準備ツールからSHA照合して復元できるメッシュ・解・数値配列です。ZIP、環境、配布package、ブラウザプロファイルは復元対象にしません。

過去の同じsnapshot内の `commit/push未実施` 等は、その実験が完了した時点の記録です。今回のGit保存の事実はこの日別索引とGit履歴で区別します。
