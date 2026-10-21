# 2026-10-21 Git管理の追加

ユーザーの明示承認に基づき、既存ローカル履歴を維持し、Aion-Biosciencesの非公開 `mri-magnet-ngsolve` を保存先とします。
元の `magnet_array_opt` は変更しません。初期のリポジトリ整理ではremote/push未承認でしたが、この作業で承認範囲が更新されています。

既存HEAD `820e7ad41d8c6554627de7481c8dddf037b39114` の1コミットを親として追加します。軸対称の実験データや既存履歴は書き換えません。
`.gitattributes` の `* -text` を維持し、既存コピーの改行やバイト列を正規化しません。

## 取り込み

- 最新平面2Dのケース専用コード、全条件、材料出典、軽量検証・図・PDFをsnapshotへコピー。
- task-3の19runについて、小さい条件・要約・READMEを選択して保存し、原本場所を索引化。
- 直前の全4個外側移動ケースの比較図・PDFも保存。
- 古い平面2D直下の結果・Library補助ツール・生データは追跡せず、そのまま保管。
- 原本task-3は削除・移動・変更せず、コピー元／コピー先のSHA-256を照合。

原本対応は `projects/planar_pair_yoke/catalog/import_manifest.json`、集計は `catalog/git_migration_20261021/import_summary.json` にあります。
コピー全件に加え、最新2runの既存manifest全201ファイルを今回読み取り再照合しました。その他の原本生データは既存manifestの所在とハッシュを記録し、全件再ハッシュは行っていません。
`models/planar2d/` と `models/3d/` の予約領域は変更しません。

## 容量・秘密情報の確認

既存全refから到達する全blob・commit・tagを検査しました。固有blobは1,861件、52,715,079 bytes、最大3,008,343 bytes。
10 MiB超のblobはなく、秘密鍵、主要token形式、認証情報を含むURL、長いsecret代入、署名付きURLパターンと認証ファイル名の該当はありません。
結果は `catalog/git_migration_20261021/history_audit.json` に記録しています。これはパターン検査で、秘密情報不存在の証明ではありません。
追加候補も同じパターンで検査し、ステージ内容を明示一覧と一致させます。`git add .` は使用しません。

## 今回実行した範囲と残る作業

今回の確認はコピー／ハッシュ、JSON・Python構文、既存結果の読み取り、Git履歴と送信内容の確認です。
大規模リファクタ、再求解、追加最適化、再作図、環境インストールは実行していません。
最新コードはケース固有の固定座標と絶対パスを残しています。汎用runner・共通モジュール化・旧ケース全コード統合は次回以降です。

GitHubは軽量資産の保管先で、無視された生データは含みません。新しい完全バックアップやLFSは作っていません。
旧READMEのLibrary転送失敗・保存時の制約は当時の記録として維持し、Library再試行は行いません。
日々の手順は [GIT_WORKFLOW.md](GIT_WORKFLOW.md)、平面2Dの制限と再実行準備は [PLANAR_REPRODUCTION.md](PLANAR_REPRODUCTION.md) を参照してください。
