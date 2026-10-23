# 凍結コピーの扱い

Study ID: `radia_2d`。原本: `C:\Users\shiro\Documents\Codex\2026-10-23\task\radia_ngsolve_compare_mu1_prepare_20261023`。
今回コピーしたコード・条件・結果・図の原本バイトを保持しています。元の結果・失敗ログは削除しません。
このディレクトリで求解・後処理・作図・report生成を実行しないでください。
リポジトリrootの `tools/prepare_session_20261023.py --study radia_2d --output <新規作業フォルダ>` で別コピーを用意できます。
メッシュ・解・NPZ/NPYはGit対象外です。必要なら `--data inputs` または `--data all` とバックアップrootを指定し、manifestのSHAを照合して復元します。Git単独は生データのバックアップになりません。
再実行の具体コマンド、依存関係、制限はrootの `docs/REPRODUCE_20261023.md` と本snapshotの既存手順を参照してください。準備ツールは実行せず、過去のauthorizationフラグも次の計算の許可にはなりません。
失敗した試行や旧報告も残します。元reportの絶対パス・Library保存状態・未push記述は当時の履歴であり、現在の移植性や公開状態の保証ではありません。

## 原本の相対リンクについて

原本のバイトを保つため、旧フォルダ名を含む報告書内リンクは変更していません。

- `../radia_validation_20261023/REPORT.md` の保存先は [基本検証](../basic_20261023/REPORT.md) です。
- `../radia_validation_20261023/REPORT_ADDENDUM.md` の保存先は [補足](../basic_20261023/REPORT_ADDENDUM.md) です。
- `runs/20261023T065031279744Z/reuse_update_fields.npz` と `refinement_20261023/results/comparison_fields.npz` は大容量配列としてGitから除外しました。manifestに原本の位置・SHAを記録しており、`--data all` で作業コピーへ復元できます。
- `refinement_20261023/metadata/library_save.json` は転送receiptのため除外しました。旧報告の添付記録は今回の添付成功を意味しません。
