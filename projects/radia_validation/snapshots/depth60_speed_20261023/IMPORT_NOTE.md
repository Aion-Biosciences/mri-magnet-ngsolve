# 凍結コピーの扱い

Study ID: `radia_3d`。原本: `C:\Users\shiro\Documents\Codex\2026-10-23\task\radia_3d_depth60_speed_20261023`。
今回コピーしたコード・条件・結果・図の原本バイトを保持しています。元の結果・失敗ログは削除しません。
このディレクトリで求解・後処理・作図・report生成を実行しないでください。
リポジトリrootの `tools/prepare_session_20261023.py --study radia_3d --output <新規作業フォルダ>` で別コピーを用意できます。
メッシュ・解・NPZ/NPYはGit対象外です。必要なら `--data inputs` または `--data all` とバックアップrootを指定し、manifestのSHAを照合して復元します。Git単独は生データのバックアップになりません。
再実行の具体コマンド、依存関係、制限はrootの `docs/REPRODUCE_20261023.md` と本snapshotの既存手順を参照してください。準備ツールは実行せず、過去のauthorizationフラグも次の計算の許可にはなりません。
失敗した試行や旧報告も残します。元reportの絶対パス・Library保存状態・未push記述は当時の履歴であり、現在の移植性や公開状態の保証ではありません。

1 mmはメッシュ/FES規模確認のみで、相互作用行列構築・求解・精度評価は未実行です。20/10 mmの粗い結果は未収束メッシュであり、FEMと同精度の速度比較ではありません。
