# 停留点高さ最大化 — 2026-10-23〜24 UTC の保存

2026-10-25 00:58 JSTの保存・push依頼により、前回 be6c71a 以後の11試行を保存しました。暦日で分割せず、4磁石の初期試行から5層30磁石までをまとめています。数値計算の追加実行はありません。

## 最新の結果

最新は外向き15度の主磁石20×20 mm、厚12 mmの幅80 mmヨークと同材鋼くさび、内側30個（5層、左右15ペア）の平面2D第一段階です。小磁石本体は固定し、磁化源だけを最適化しています。目的はx=0の滑らかな非ゼロ停留点の高さで、10×2 mm楕円ROIは参考評価です。

- 高さ65.312765 mm、中心23.333744 mT、参考ROI平均23.497411 mT、CV7311.595 ppm。CVとp2p（29860.305 ppm）は異なる指標です。一次傾斜を除去していません。
- 29 callback（可行化1＋高さ28）、31状態評価、31接線評価。2700秒ガードを評価境界で検出し、実測最適化時間2728.286秒で停止。30回上限到達や収束成功とは扱いません。
- 完了callbackの最大強度3.0000019677587444を、角度・高さ固定で上限3へ一度だけ戻して再求解しました。18.277秒、追加optimizer反復0回。未補正履歴・失敗ログ・補正記録を保持しています。許容値を変更して成功表示にしたものではありません。
- 独立cold・細密・境界拡大の生FEM点勾配は従来許容内。細密で中心場差−0.0203 µT、境界±1920 mmで−59.858 µT（約−0.257%）、停留点位置差約−0.00495 mmが残ります。
- 連続場の厳密な停留点・大域最適性・非対称解の不存在は証明していません。最新は70 mm上限未到達です。

[最新README](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_out15_yoke12_sym30/README.md)／[図付きPDF](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_out15_yoke12_sym30/stationary_height_trial_report.pdf)／[全30磁石の角度・強度](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_out15_yoke12_sym30/results/optimal_magnets.csv)／[生FEM検証](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_out15_yoke12_sym30/results/summary.json)。

## 比較（各試行固有の条件を維持）

| 構成 | 高さ mm | 中心 mT | ROI平均 mT | CV ppm | 全段階反復数 | optimizer停止 | 生FEM点勾配 |
|---|---:|---:|---:|---:|---:|---|---|
| [A60・小磁石4個・上限30 mm](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a60_four_upper30/IMPORT_NOTE.md) | 24.026336 | 48.039579 | 48.848669 | 17569.81 | 12 | 近似場の停止条件達成 | 未認定 |
| [A60・小磁石8個・上限30 mm](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a60_eight_upper30/IMPORT_NOTE.md) | 30.000000 | 33.027733 | 33.627661 | 18674.79 | 11 | 近似場の停止条件達成 | 合格（保存済み） |
| [A60・小磁石8個・上限45 mm](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a60_eight_upper45/IMPORT_NOTE.md) | 45.000000 | 10.669870 | 10.799055 | 12501.97 | 7 | 近似場の停止条件達成 | 合格（保存済み） |
| [A60・小磁石8個・上限70 mm](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a60_eight_upper70/IMPORT_NOTE.md) | 50.773674 | 6.013432 | 6.072347 | 10156.57 | 28 | 近似場の停止条件達成 | 合格（保存済み） |
| [A80・主磁石20×10・小磁石8個](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_main20x10_eight/IMPORT_NOTE.md) | 39.403506 | 28.262872 | 28.619269 | 13036.54 | 18 | 近似場の停止条件達成 | 合格（保存済み） |
| [A80・主磁石20×10・小磁石12個](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_main20x10_twelve/IMPORT_NOTE.md) | 47.984834 | 14.026388 | 14.176784 | 11110.83 | 26 | 近似場の停止条件達成 | 合格（保存済み） |
| [主磁石20×20・ヨーク8・対称24個](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_main20x20_yoke8_sym24/IMPORT_NOTE.md) | 53.927959 | 23.710804 | 23.968504 | 11262.59 | 30 | 30反復上限・未収束 | 合格（保存済み） |
| [ヨーク12・対称24個](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_main20x20_yoke12_sym24/IMPORT_NOTE.md) | 52.079945 | 32.788404 | 33.137050 | 11019.81 | 30 | 30反復上限・未収束 | 合格（保存済み） |
| [外向き10度・鋼くさび・対称24個](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_out10_yoke12_sym24/IMPORT_NOTE.md) | 53.119292 | 39.973883 | 40.363933 | 10129.48 | 30 | 30反復上限・未収束 | 合格（保存済み） |
| [外向き15度・鋼くさび・対称24個](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_out15_yoke12_sym24/IMPORT_NOTE.md) | 54.137022 | 41.973696 | 42.357849 | 9511.55 | 30 | 30反復上限・未収束 | 合格（保存済み） |
| [外向き15度・鋼くさび・5層対称30個](../projects/planar_pair_yoke/snapshots/stationary_height_20261024/a80_out15_yoke12_sym30/IMPORT_NOTE.md) | 65.312765 | 23.333744 | 23.497411 | 7311.59 | 29 | 29反復・45分ガード・未収束 | 合格（保存済み） |

4磁石の初回は近似場が収束しても細密FEMの横勾配が許容を超え、未認定です。8磁石・上限30 mmは粗い局所近似の失敗を保存したうえで修正し、修正後3反復、前の8反復を含め計11です。上限30/45 mmへの到達は探索窓に制約された結果です。

主磁石寸法、ヨーク、磁石数、対称拘束、傾斜を変えた結果を単一要因の効果と断定しません。2D無限奥行きと別の3D研究を混同しません。磁場下限は設けていませんが、低磁場の尖点・遠方の単純減衰との区別を各runの中心線、局所曲率、勾配符号に記録しています。

## 定式化・材料・検証の留保

角度0度は+x、正方向は+z側。独立4/8/12磁石から、24/30磁石では左右12/15ペアに縮約しました。左右のMxが偶、Mzが奇となるよう設計変数だけを結び、全領域FEMを維持しています。全ペア強度0〜3、主磁石強度1固定。N40 recoil μr=1.05、Hc=969969 A/m。係数3は仮想的な磁化源であり、実物N40の製造可能性を主張しません。

鋼は保存コードmaterial_law.pyの公開解析用45#鋼入力（[Ma 2015 Table 3](https://www.extrica.com/article/16015/pdf)、B上限1.91 T）をPCHIP補間し、vacuum_c1、遷移幅0.05 Tで表外延長しています。購入材の実測同定ではありません。上限を超えると H=Hend+s_end*x+(1/μ0−s_end)*(x−δ*(1−exp(−x/δ)))、x=B−Bend。出典・表・式は各snapshotに同梱されています。

最新の細密鋼標本は742/219499点（0.3380%）が表外、最大標本2.392538 T。直前4層は62/219499点（0.02825%）、最大2.162587 T。三角要素あたり7点の標本比率であり面積率ではなく、角部最大はメッシュ依存です。他runの強い表外使用も各summaryのsteel_checksに保持しました。

生FEM点勾配の許容値はgx=1.1117749123、gz=1.8052953318 µT/mm。近似場の厳しい内部停止条件と区別し、中央差分幅、近似変更、cold、細密、境界感度を保存しています。楕円は面積重み付き40000点を基本とし、平均基準CVと中心基準ppm図の正規化を混ぜません。

## 保存と再現

[原本と除外物の台帳](../projects/planar_pair_yoke/catalog/stationary_height_20261024/README.md)／[再現手順](STATIONARY_HEIGHT_REPRODUCE_20261024.md)。約49.5 MBの原本軽量成果をバイト一致で保存し、約896.5 MBのメッシュ・解・配列・重複レンダー等はローカル原本に残しています。Gitはこれらの生データのバックアップではありません。

今回のGit整理は構文・JSON/JSONL・参照・ハッシュ・復元準備と拒否動作の検査です。以前の数値検証やPNG/PDF実表示は保存済み記録として引き継ぎ、今回実行した検査とは分けます。原本の「pushしない」は当時の実行範囲です。今回の明示保存依頼で別途取り込んでいます。
