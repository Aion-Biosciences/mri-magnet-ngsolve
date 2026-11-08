# ヨーク11.5 mm・98磁石構成とROI36/40の保存結果

2026-11-07～08 JSTの2件の幾何提案と3件の完了した最適化を保存しました。
前回 d9a341d0 以降の5 runが対象です。それ以前の未収録の探索試行を一括追加したものではありません。
原本は Deer の C:/dev/NGsolve_fast/runs/ に保管し、変更していません。

**最適化3件とも30反復上限で終了した最良可行候補です。最適化収束・大域最適性・製造公差は未認定です。**
この保存作業では磁場求解、最適化、サーバー操作、数値基準の変更を行っていません。
このフォルダーは凍結アーカイブです。内部で書き込みスクリプトを実行しないでください。

## 条件の区別

- ヨーク11.5 mm提案・82磁石最適化: 外側は16度固定、内側80磁石を0.5 mm上昇、24角度。
- 98磁石提案・ROI36最適化: 5 mm角60個は12 mm×5分割、3 mm角36個は10 mm×6分割。外側2個と合わせ98個、27角度。
- 98磁石ROI40最適化: 前項の配置・材料を維持し、ROI中心をz=36から40 mmへ変更。ROI36採用27角度から開始。
- 共通: 奥行70 mm、外側16度、中央ヨーク厚11.5 mm、R30端部、スリットなし。
  ROIは全径15×15×3 mmの楕円体体積。平均磁場28 mT以上、非接触間隙0.5 mm以上、残鋼厚3 mm以上。
  目的関数は傾斜除去分散/平均² + 4.562227340614752e-5 × 体積fit傾斜norm²/(1 T/m)²。
  正本は各runのconfig、source、材料・検証記録です。ROIの異なる値を同条件として比較しません。

## 保存したrunと成果

### proposal_yoke11p5_outer16_innerup0p5_depth70_roi36_20261107_v1

- [実行条件](NGsolve_fast/runs/proposal_yoke11p5_outer16_innerup0p5_depth70_roi36_20261107_v1/config/experiment.json)
- [幾何提案 cross_section_proposal.pdf](NGsolve_fast/runs/proposal_yoke11p5_outer16_innerup0p5_depth70_roi36_20261107_v1/output/cross_section_proposal.pdf)
- [幾何提案 cross_section_proposal.png](NGsolve_fast/runs/proposal_yoke11p5_outer16_innerup0p5_depth70_roi36_20261107_v1/output/cross_section_proposal.png)
- 幾何提案のみ。磁場最適化の結果ではありません。

### opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1

- [実行条件](NGsolve_fast/runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1/config/experiment.json)
- [最終数値・検証](NGsolve_fast/runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1/output/FINAL_SUMMARY.json) / [図入りPDF](NGsolve_fast/runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1/output/pdf/yoke11p5_outer16_innerup0p5_ROI36_report.pdf) / [原本の再現手順](NGsolve_fast/runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1/REPRODUCE.txt)
- 採用 eval_0036、82磁石・24変数、ROI中心z=36 mm。
- 採用p4: 平均 62.936016 mT、raw RMS 4705.808 ppm、傾斜除去RMS 3459.355 ppm、体積fit傾斜 0.299305 T/m。
- 独立p5: 平均 62.938031 mT、raw RMS 4705.901 ppm、傾斜除去RMS 3459.333 ppm。
- 保存済み検証: cold, p5, outer, ROI_quadrature。目視QA完了記録も原本のまま保存。

### proposal_3mm6seg_raise_addlower_depth70_roi36_20261107_v1

- [実行条件](NGsolve_fast/runs/proposal_3mm6seg_raise_addlower_depth70_roi36_20261107_v1/config/experiment.json)
- [幾何提案 proposed_geometry.png](NGsolve_fast/runs/proposal_3mm6seg_raise_addlower_depth70_roi36_20261107_v1/output/proposed_geometry.png)
- [幾何提案 proposed_geometry.svg](NGsolve_fast/runs/proposal_3mm6seg_raise_addlower_depth70_roi36_20261107_v1/output/proposed_geometry.svg)
- 幾何提案のみ。磁場最適化の結果ではありません。

### opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1

- [実行条件](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1/config/experiment.json)
- [最終数値・検証](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1/output/FINAL_SUMMARY.json) / [図入りPDF](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1/output/pdf/magnet98_3mm6seg_ROI36_report.pdf) / [原本の再現手順](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1/REPRODUCE.txt)
- 採用 eval_0033、98磁石・27変数、ROI中心z=36 mm。
- 採用p4: 平均 62.357646 mT、raw RMS 4662.836 ppm、傾斜除去RMS 3394.461 ppm、体積fit傾斜 0.297168 T/m。
- 独立p5: 平均 62.359529 mT、raw RMS 4662.895 ppm、傾斜除去RMS 3394.455 ppm。
- 保存済み検証: cold, p5, outer, ROI_quadrature。目視QA完了記録も原本のまま保存。

### opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1

- [実行条件](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1/config/experiment.json)
- [最終数値・検証](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1/output/FINAL_SUMMARY.json) / [図入りPDF](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1/output/pdf/magnet98_3mm6seg_ROI40_report.pdf) / [原本の再現手順](NGsolve_fast/runs/opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1/REPRODUCE.txt)
- 採用 eval_0031、98磁石・27変数、ROI中心z=40 mm。
- 採用p4: 平均 61.306782 mT、raw RMS 11028.000 ppm、傾斜除去RMS 4684.058 ppm、体積fit傾斜 0.912428 T/m。
- 独立p5: 平均 61.308279 mT、raw RMS 11027.970 ppm、傾斜除去RMS 4684.215 ppm。
- 保存済み検証: p5, ROI_quadrature。目視QA完了記録も原本のまま保存。
- ROI40の追加検証は限定範囲です。cold-p4、外境界拡大、非線形Taylorは新規実行していません。source/validation_inheritance.json と FINAL_SUMMARY の validation_reuse が継承範囲を示します。

## 保存内容と再現時の注意

- 実際の入口から辿れるPython/C++コード、条件、材料、採用場と独立検証の軽量JSON、ログ、CSV、選択したPNG/PDFを原本バイトのままコピーしました。
- 全原本の容量・SHA-256は catalog/session_20261108_yoke11p5_magnet98/inventories/、保存ファイルの対応は source_copies.json に記録しています。
- メッシュ、保存場、NPZ/NPY、BREP、共有ライブラリ、キャッシュ、計時マーカー、圧縮回収データ、重複HTML/PDFレンダリング、転送/認証/Space管理情報、監視状態、未使用の継承コード・旧設定はGitに入れていません。元フォルダーに保持しています。
- 各runのREPRODUCE.txtは当時の原本です。そこから参照されるデプロイ・監視・回収スクリプト、保存場、転送記録の一部はGit外です。記録中の完了前pendingは当時の途中経過で、最終completion.jsonとFINAL_SUMMARY.jsonを併せて読んでください。
- 新しい計算は一意な別runにコード・config・source・inputs_2dをコピーし、パスと環境をレビューしてから、別途明示的な実行依頼の下で開始します。保存済み完了状態や旧PIDを新規runへ転用しません。
- GPU実行には元環境に対応したNGSolve/CUDA/cuDSSと新環境用の共有ライブラリ構築が必要です。元のDeerビルドアダプターを保全しており、GitコピーだけでH100環境を自動復元するものではありません。
- 再描画にはGit外の保存場が必要です。Gitは完全な計算データバックアップではなく、別媒体への複製も今回行っていません。
- 原本の数値・目視検証と、今回新規に実施するコピー整合・構文・モデル写像・秘密情報・サイズ・リンク検査は別の記録です。今回の検査は catalog/.../archive_checks.json に残します。
