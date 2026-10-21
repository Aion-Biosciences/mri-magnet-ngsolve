# 平面2D・対向主磁石とヨークのGit管理

これは軸対称モデルとは別の平面2D `Ay`・無限奥行きモデルです。実物奥行き60 mmの端効果は未評価です。

- [最新ケースのコード・全条件・検証・図](snapshots/a60_inner_return_roi10_20261021/README.md)
- [最新の6ページPDF](snapshots/a60_inner_return_roi10_20261021/A60_inner_return_ROI10_optimization_report.pdf)
- [全体カラー |B| 図](snapshots/a60_inner_return_roi10_20261021/figures/A60_inner_return_ROI10_Bnorm_overview.png)
- [楕円ROI拡大図](snapshots/a60_inner_return_roi10_20261021/figures/A60_inner_return_ROI10_Bnorm_ROI.png)
- [19件の保存結果索引](catalog/README.md)
- [再現・依存関係・未統合部分](../../docs/PLANAR_REPRODUCTION.md)

最新ケースはA60、中央磁石なし、3 mm角4磁石の本体は非回転です。中心x=(-49/3,-43/6,43/6,49/3) mm、z=5 mm。
角度4＋基準N40比Br強度4 [0,3]、固定楕円ROI中心(0,18) mm・全幅10 mm・全厚2 mm、平均|B|基準RMSで一次傾斜を差し引きません。
30反復上限で停止（収束成功ではない）。最終cold確認はRMS 2612.995353 ppm、平均52.664281929 mT、中心52.691875461 mT。
前の全4個外側移動ケースはRMS 2351.810122 ppmで、今回の配置が最良とは断定しません。詳細な精度差と停止条件は保存レポートにあります。

`snapshots/` と `reports/` は計算済み成果のバイト同一コピーです。**その中で求解・後処理・作図スクリプトを実行しないでください。**
次の計算は一意な `runs/<run-id>/` に準備します。現時点では汎用の準備CLIは未統合で、コード中の寸法固定とパスの確認が必要です。
ルートの従来 `README.md` はA50の初回解析記録であり、現在の最新ケースを意味しません。歴史的内容は変更していません。

原本 `C:\Users\shiro\Documents\Codex\2026-10-20\task-3` の19フォルダと、このフォルダ直下・`runs/` の初期結果は保持しています。
メッシュ・解・密な配列・ZIP・描画キャッシュ・Library補助ツールはGit対象外です。コピーとSHA-256の対応はcatalogに記録しています。
Gitだけでは生データを復元できません。別媒体へのフォルダ全体バックアップは未実施です。
