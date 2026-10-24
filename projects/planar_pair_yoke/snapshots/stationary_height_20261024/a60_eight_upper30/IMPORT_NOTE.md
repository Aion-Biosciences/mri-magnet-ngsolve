# 保存時の注意 — A60・小磁石8個・上限30 mm

原本は `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_stage1_eight_inner_stationary_height17_20261023_175236`。このsnapshotはコード・設定・結果・図のバイト一致コピーです。
原本のREADMEにある「今回pushしない」は計算当時の記録で、2026-10-25 00:58 JSTの別途保存・push依頼により今回追加しました。

- 停止区分: **optimizer_success**。粗い旧近似の失敗をprior_recovery_knot1に保持。修正後3反復、先行8を含め計11。上限30 mmに到達。
- 保存済み高さ 30.000000000 mm、中心 33.027732889 mT、参考ROI CV 18674.790113 ppm。
- 局所の停留点高さが目的です。参考10×2 mm楕円ROIの均一性を最適化した結果ではありません。
- 原本の図・PDF・検証記録を保存しました。今回のGit整理では数値計算・描画・PDF再表示を実行していません。
- mesh/sol/NPZ等はGit外。元manifestには除外ファイルも載っています。[今回の全原本・除外台帳](../../../catalog/stationary_height_20261024/manifest.json)で保存先とSHA256を確認してください。
- コード/設定中の元PCパスは来歴として保持。凍結snapshot内では実行せず、[再現手順](../../../../../docs/STATIONARY_HEIGHT_REPRODUCE_20261024.md)から新規作業コピーを準備してください。
- 材料は仮の公開45#鋼曲線と表外延長を使用。係数最大3は仮想磁化源で、実物N40の製造可能性を保証しません。2D無限奥行きの計算です。
