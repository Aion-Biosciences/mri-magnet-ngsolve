# 再現と新規実験

## 実行環境

保存済み解析は Python 3.11.9、NGSolve 6.2.2608 で実行されています。固定依存版は `environment/requirements-lock.txt` と各実験の同名ファイルにあります。

今回の短い確認には既存の `C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe` を読み取り利用しました。この環境のパッケージは変更していません。移動した仮想環境はWindows上の絶対パスを含むため、仮想環境を単純コピーして実行環境とする方法は採用していません。

必要な場合は次でリポジトリ専用の `.venv` を新規構築します。今回はこの新環境のインストールと完全再解析は行っていません。

```powershell
Set-Location C:\dev\ngsolve-magnet-design
.\tools\setup_env.ps1
$py = (Resolve-Path .venv\Scripts\python.exe).Path
```

`setup_env.ps1` は新規 `.venv` に限り作成し、PyPIと固定版要件を使用します。既存 `.venv` は上書きしません。既存環境を使う場合は次のパスを指定します。

```powershell
$py = 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe'
```

## D50/H18を同じ条件で再現

```powershell
& $py -B tools\create_experiment.py --name d50_h18_reproduction
& $py -B tools\run_experiment.py --name d50_h18_reproduction --phase smoke
# 以下は長時間の解析を明示的に開始するコマンド
& $py -B tools\run_experiment.py --name d50_h18_reproduction --phase full
```

full は元の再現スクリプトと同じ順で、初期積分点確認、82件の試験、最適化、独立メッシュと共通メッシュの検証、追加材料の許容誤差検証、最終検査、レポート生成を実行します。1プロセス、NGSolve/BLAS各1スレッド、Windowsの低優先度を維持します。

`tools/create_experiment.py` の変更は配置に限定します。

- 解析カーネルと検証コードをそのままコピーし、SHA-256をrunに記録。
- D45比較解の参照と保全対象を `models/axisymmetric/experiments/` 内へ変更。
- 移行で除外したキャッシュを含めず、コピー実物の保全ハッシュ一覧を作成。
- 入力形状、B-H、正則化係数、サンプリング、次数、収束閾値は変更しない。
- 元の絶対パスに書く準備・パイプライン・旧再現オーケストレーターの3ファイルは新runへコピーせず、リポジトリの準備・実行ツールで置換。

現在のD50再現はこのPCでは元の `C:\dev\ngsolve_h20_...` を必要とせず、リポジトリのコピーから保存解を読みます。Python実行環境の絶対パスだけは上記のように指定します。

full後の画像は実画素で確認し、必要ならLibraryへ新規登録します。既存のLibrary IDを新しい計算のIDとして流用しません。自動アップロードはありません。

## 履歴を扱う際の注意

`models/axisymmetric/experiments/` は移行時点の履歴です。JSONや旧スクリプトには由来を示す旧絶対パスが残っています。履歴を直接実行すると結果の再保存や元フォルダへの書き込みを行うスクリプトもあるため、再計算には `models/axisymmetric/runs/` に新runを作ります。単に旧スクリプトをまとめて実行しないでください。

今回の配置用ツールはD50/H18に対応します。他の13実験は元の再現手順も保管していますが、リポジトリだけでの完全再実行は検証していません。再実行する際はそれぞれの寸法・材料・比較形状を一組として保持し、絶対パスを個別確認します。

## 今回行った確認

移行時の全ファイルSHA-256照合、元フォルダの再ハッシュ、リポジトリに用意した新runでの82件の単体試験、保存済みの37数値検証の読み取り確認を実施します。実際の結果と時間は `catalog/repository_checks.json` に記録します。フルの約63分検証や約20分最適化の再実行を意味しません。
