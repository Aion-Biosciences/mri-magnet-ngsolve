# 凍結コピーの扱い

Study ID: `depth3d`。原本: `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_3D_depth60_fixed12_20261023_0800`。
今回コピーしたコード・条件・結果・図の原本バイトを保持しています。元の結果・失敗ログは削除しません。
このディレクトリで求解・後処理・作図・report生成を実行しないでください。
リポジトリrootの `tools/prepare_session_20261023.py --study depth3d --output <新規作業フォルダ>` で別コピーを用意できます。
メッシュ・解・NPZ/NPYはGit対象外です。必要なら `--data inputs` または `--data all` とバックアップrootを指定し、manifestのSHAを照合して復元します。Git単独は生データのバックアップになりません。
再実行の具体コマンド、依存関係、制限はrootの `docs/REPRODUCE_20261023.md` と本snapshotの既存手順を参照してください。準備ツールは実行せず、過去のauthorizationフラグも次の計算の許可にはなりません。
失敗した試行や旧報告も残します。元reportの絶対パス・Library保存状態・未push記述は当時の履歴であり、現在の移植性や公開状態の保証ではありません。

旧 `Actual rotated solids` 図とこのPDF内の旧配置図は描画順序に不具合があります。数値図と数値結果は保持し、配置表示には隣の `../geometry_webgl_fix_20261023/` の修正版PNG/HTMLを使用してください。旧版は履歴です。
