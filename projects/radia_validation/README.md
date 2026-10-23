# Radia の独立検証

既存NGSolve環境と分離したPython 3.12 / Radia 5.3.3の検証記録です。計算済み成果の保存であり、本番ソルバー置換の認定ではありません。

- [基本API・解析解・小規模非線形試験](snapshots/basic_20261023/REPORT.md)／[計時と誤差の定義追記](snapshots/basic_20261023/REPORT_ADDENDUM.md)
- [固定Br・μr=1の2D比較](snapshots/planar_mu1_20261023/COMPARISON_REPORT.md)
- [2D追加細分化：Radia 0.5 mmとFEM本番mesh](snapshots/planar_mu1_20261023/refinement_20261023/REFINEMENT_REPORT.md)
- [3D奥行60 mm・全磁石μr=1.05連成と速度](snapshots/depth60_speed_20261023/REPORT.md)
- [全体の判断・再現](../../docs/SESSION_20261023.md)／[復元手順](../../docs/REPRODUCE_20261023.md)

2D比較だけはBr保持μr=1の固定磁化源モデル。元のμr=1.05解を真値として比較しません。3Dは元のrecoilと非線形鉄の連成を実行しましたが、粗いmeshの精度は未収束です。1 mmの3Dは規模確認のみで求解未実行です。
wheel、venv、upstreamの抽出ソース、メッシュ、解、配列はGitへ同梱せず、manifestと固定依存・wheel SHAを記録しています。ソースにある過去の導入手順を自動実行しません。
snapshotsは凍結、書き込み実行禁止。元成果を残し、新しい別作業フォルダでのみ再実行してください。
