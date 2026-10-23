# 再実行

作業ディレクトリをこの検証フォルダにする。既存 NGSolve プロジェクト内では実行しない。

既存の専用環境では以下を順番に実行する。各コマンドはソルバー並列数1を設定する。旧結果を上書きしない再試験では、フォルダを複製し、出力先をレビューする。

```powershell
& .\.venv\Scripts\python.exe -B scripts\probe.py
& .\.venv\Scripts\python.exe -B scripts\analytic_test.py
& .\.venv\Scripts\python.exe -B scripts\run_guarded.py planar_test.py 90
& .\.venv\Scripts\python.exe -B scripts\run_guarded.py compression_test.py 60
& .\.venv\Scripts\python.exe -B scripts\run_guarded.py compression_far_test.py 60
& .\.venv\Scripts\python.exe -B scripts\run_guarded.py objective_demo.py 60
& .\.venv\Scripts\python.exe -B scripts\run_guarded.py material_adapter_test.py 60
& .\.venv\Scripts\python.exe -B scripts\run_guarded.py recoil_api_test.py 60
& .\.venv\Scripts\python.exe -B scripts\make_report.py
```

`common.py` が BELOW_NORMAL、NGSolve/BLAS/OpenMP 1スレッド、作図設定の専用保存先を設定する。ガードは子孫を含むプロセスRSSの上限1 GiBと壁時計60/90秒を監視する。結果の `status` を必ず確認する（Pythonが0終了でも試験の例外はJSONに記録する設計）。最初の `planar_test-process.json` だけは監視改修前なので launcher RSSではなく `planar.json` の `memory.peak_wset` を使う。

新環境はPython 3.12 x64と `uv` を使用する。既存環境を更新しない。依存固定には `metadata/requirements-lock.txt` を使うが、Radia wheelのfile URLは元検証フォルダの絶対位置を含むので複製先に合わせて変更する。元wheelのSHA256を先に照合する。

今回使用したインストール手順:

```powershell
& 'C:\Users\shiro\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe' -m venv .venv
# ensurepip失敗時もvenvのpython本体が作られていることを確認してからuvを使用。
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'uv-cache'
uv pip install --python .venv\Scripts\python.exe --only-binary :all: --index-url https://pypi.org/simple downloads\radia-5.3.3-cp312-cp312-win_amd64.whl matplotlib psutil
uv pip check --python .venv\Scripts\python.exe
```

上の初回導入コマンドは浮動依存なので完全再現用には固定リストを用いる。すべての依存の実導入版は `results/probe.json` にも保存。配布の元ソースは `source/wheel/`、公開コミットのソースは `source/_vim2d_pinned.py`。改行を正規化すると一致する。

`material_adapter_test.py` は `inputs/existing_reference/material_law.py` のコピーだけを読み込む。`make_report.py` の終了時ハッシュ確認のみ、元ファイルを読み取る。元ホストにない場合はその確認部分を省き、再検証不能と記録する。
