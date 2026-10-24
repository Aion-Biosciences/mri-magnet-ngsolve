# 保存時の注意 — 外向き10度・鋼くさび・対称24個

原本は `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A80_main20x20_out10_wedges_yoke12_24inner_sym12_stationary_height25_upper70_20261024_104235`。このsnapshotはコード・設定・結果・図のバイト一致コピーです。
原本のREADMEにある「今回pushしない」は計算当時の記録で、2026-10-25 00:58 JSTの別途保存・push依頼により今回追加しました。

- 停止区分: **iteration_limit_unconverged**。近似場の数値停止判定。大域最大・連続体の厳密ゼロは未証明。
- 保存済み高さ 53.119291843 mm、中心 39.973882919 mT、参考ROI CV 10129.477792 ppm。
- 局所の停留点高さが目的です。参考10×2 mm楕円ROIの均一性を最適化した結果ではありません。
- 原本の図・PDF・検証記録を保存しました。今回のGit整理では数値計算・描画・PDF再表示を実行していません。
- mesh/sol/NPZ等はGit外。元manifestには除外ファイルも載っています。[今回の全原本・除外台帳](../../../catalog/stationary_height_20261024/manifest.json)で保存先とSHA256を確認してください。
- コード/設定中の元PCパスは来歴として保持。凍結snapshot内では実行せず、[再現手順](../../../../../docs/STATIONARY_HEIGHT_REPRODUCE_20261024.md)から新規作業コピーを準備してください。
- 材料は仮の公開45#鋼曲線と表外延長を使用。係数最大3は仮想磁化源で、実物N40の製造可能性を保証しません。2D無限奥行きの計算です。
