# JST2026-10-26〜27の追加保存台帳

`copied_files.json`: 保存対象1355件の出典とSHA256。識別子削除のある記録はsource_sha256と保存sha256を併記。
`source_inventory.jsonl`: 対象原本と除外物。秘密/転送ファイル名は内容を読まずhash=nullとする。
`import_summary.json`: 対象範囲、分類、除外理由、個別計算の保存単位。
`payload_files.json`: 新規生成した説明・検査コードも含む固定版ファイル台帳（自己参照するこの台帳と検査結果自体は対象外）。
`verification_results.json`: 今回実行した軽量検査の結果。

原本rootはimport_summaryのsource_roots参照。コピーしない生データはそこに残る。Gitは完全バックアップではない。
ファイル単体は2 MiB以下。既存凍結コピー・既存履歴・remoteの設定は変更しない。
