# 日々のGit操作

保存先は非公開の **Aion-Biosciences/mri-magnet-ngsolve**、作業場所は `C:\dev\ngsolve-magnet-design` です。
`main` に検査した小さな変更を順番に記録する運用から始めます。複数人や大きな変更では作業ブランチとPull Requestに切り替えます。

## 1. 作業を始める前

```powershell
Set-Location C:\dev\ngsolve-magnet-design
git status --short
git pull --ff-only
```

`status` が空なら追跡対象の変更はありません。変更がある、またはpullでエラーになった場合は、削除・reset・forceで解決せず内容を確認します。Gitが無視する大きな結果はstatusに表示されません。

## 2. 1つの目的に絞って変更

- コード、設定、材料の出典、README、小さな検証結果を一組として扱います。
- 計算条件を変えるときは新しいrun名を付け、既存の結果を上書きしません。
- 軸対称の `models/axisymmetric/experiments/` と平面2Dの `snapshots/`・`reports/` は保存済みの履歴です。
- 長い計算は明示的に開始する作業です。Gitの保存や確認だけで求解を起動する必要はありません。
- 新しい結果のコピー前後でSHA-256を確認し、索引に条件・停止理由・原本の場所を残します。

## 3. 確認したファイルだけを記録

```powershell
git diff --stat
git diff -- docs/GIT_WORKFLOW.md
# 例: 実際に変更したファイルだけを列挙します
git add -- docs/GIT_WORKFLOW.md
git diff --cached --stat
git diff --cached
git commit -m "docs: update daily Git workflow"
git push origin main
git status --short
```

`commit` はこのPCの履歴への記録、`push` はGitHubへの送信です。上記のファイル名・メッセージは例なので、その日の変更に置き換えます。`git add .` や `git add -f` で結果を一括追加しません。

誤ってステージしただけなら `git restore --staged -- 対象ファイル` で選択を外せます。この操作は作業ファイルを消しません。公開済みの修正は新しいcommitで直し、履歴を書き換えるforce pushは使いません。

## Gitに入れるもの／ローカルで保管するもの

| Gitに保存 | Git外で保管 |
|---|---|
| コード、設定、材料表と出典、依存版 | `.venv`、キャッシュ、Library補助ツール |
| README、結果要約、角度・強度CSV、検証記録 | メッシュ `.vol`、保存解 `.sol`、密な `.npz/.npy` |
| 選択した軽量PNG/PDF、原本への索引・SHA-256 | 生データ一式、大きな図・ZIP、秘密鍵・token・認証receipt |

平面2Dは `GIT_README.md`、`catalog/`、`snapshots/`、`reports/` の選択した内容だけを追跡します。既存の直下データと `runs/` は保管したまま無視します。`.gitattributes` の `* -text` は履歴のバイト列保全に必要なので、全体の改行正規化を行いません。

## 保存の確認とバックアップ

```powershell
python -B tools\verify_planar_snapshot.py
git log -3 --oneline
git remote -v
git rev-parse HEAD
git ls-remote origin refs/heads/main
```

最後の2つのcommit IDが同じなら、その時点でmainのpush先とローカルHEADは一致しています。
GitHubは完全な計算データのバックアップではありません。`catalog/runs.json` の原本場所と `models/axisymmetric/experiments/` の無視対象も含め、別ディスク等にフォルダ全体を保存してください。今回、別媒体への全データバックアップは作っていません。

認証が切れた場合は既存のGitHubアカウントでログインし直す必要があります。tokenをREADME・設定ファイル・チャットへ貼り付けないでください。
