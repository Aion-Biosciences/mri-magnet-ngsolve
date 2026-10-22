# 現在の保存状況（2026-10-22 JST）

第二段階と高さ・横位置最適化までを保存しました。[今日の5ケース・再現範囲](PLANAR_20261022.md)を先に参照してください。下記は初回移行時の記録で、そこでの「最新」「第2段階未実行」は当時の状態です。

---

# 平面2Dの再現範囲と次の実行

## 今回Gitへ保存した範囲

最新のコード21ファイル、条件、材料の出典、小さい検証・進捗記録、PNG6枚、6ページPDFを、
`projects/planar_pair_yoke/snapshots/a60_inner_return_roi10_20261021/` にバイト同一コピーしました。
原本は `C:\Users\shiro\Documents\Codex\2026-10-20\task-3\A60_four_inner3_outer2_inner_original_ROI10x2_strength300_opt30_20261021` です。
19件の過去runは [索引](../projects/planar_pair_yoke/catalog/README.md) と選択した条件・軽量要約を保存しています。
過去全ケースのコード共通化・全画像取り込み・汎用runジェネレーターは未実施です。

コピーしたコードには、正確な座標・ROI・検証閾値をケース専用に固定した箇所があります。JSONだけを変更して別寸法の計算ができるとは扱いません。
`execution.*_authorized` などの値は、その保存runの履歴です。新しい計算の無条件な実行許可ではありません。

## 依存関係

数値計算の保存環境はPython 3.11.9、NGSolve/Netgen 6.2.2608、NumPy 2.4.6、SciPy 1.17.1、matplotlib 3.11.2です。
固定版一覧は [environment/requirements-lock.txt](../environment/requirements-lock.txt)、当時の版記録は最新snapshotの `reference/prior_software_versions.json` にあります。
既存の数値環境は `C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe` を読み取り利用しました。今回、パッケージの新規導入やGPU/WSL変更は行っていません。
PDF結合・実表示検査の補助コードはPyMuPDFとPillowを使用します。別のレポート環境の版は `environment/planar-reporting.json` に記録しています。

新PCに環境を用意する際は [軸対称を含む環境準備](REPRODUCTION.md) を参照してください。固定版の取得可否と新規環境での完全再計算は今回検証していません。
重い求解は1プロセス、NGSolve/OMP/BLAS環境設定1スレッド、Windows BELOW_NORMALを維持します。保存検証ではBLAS実スレッド数の直接測定は未実施です。

## 安全な読み取り確認

```powershell
Set-Location C:\dev\ngsolve-magnet-design
python -B tools\verify_planar_snapshot.py
# 同じPCでコピー元も再照合するとき（読み取りのみ）
python -B tools\verify_planar_snapshot.py --originals
```

これはSHA-256・JSON・Python構文の確認だけで、NGSolveをimportせず、メッシュ生成や求解を実行しません。
保存済みのcold start、メッシュ、境界、ROI積分、勾配照合を新しく実行したことにはなりません。

## 将来、同じ条件を再計算するとき

**snapshotや元のtask-3で実行しないでください。** 一意な `projects/planar_pair_yoke/runs/<new-run-id>/` を用意し、次の準備を行います。

1. 最新snapshotの `code/`、`config/`、`reference/` をコピーします。`results/`、`results/base_mesh/`、`logs/`、`checkpoints/`、`control/` を新しく作り、元の結果はコピーして上書き実行しません。
2. `config/optimization.json` の `source_run`、`mesh_file`、`initial_solution`、`objective_reference_ROI` を新runへ更新します。物理条件、初期角度と強度、次数、求解許容、ROI点・重み、目的関数はそのまま維持します。初期化処理は `objective_reference_J` を再記録します。
3. `previous_run` は前配置の完全な原本バックアップを指す必要があります。今回の元参照は `A60_four_inner3_outward2_ROI10x2_strength300_opt50_20261021` です。初期化で前メッシュのSHA-256を比較し、報告スクリプトは前runのmanifest全体を読みます。Gitの軽量レポートだけでは足りません。
4. `reference/provenance.json` の絶対パスと `write_report8.py` が検証する原本参照を確認します。別PCに移す場合は、元のハッシュが一致するバックアップを復元したうえで、新runの参照パスだけ付け替えます。元の履歴ファイルは書き換えません。
5. コード中の寸法assert、資料中のパス、出力ディレクトリ、既存プロセスを確認してから明示的に実行します。

準備完了後の保存済み手順は以下です。**本移行では実行していません。**

```text
initialize_geometry.py
validate_new_geometry.py
run8.py                 最大30反復、反復数と評価数は別
validate_final8.py
make_figures8.py
plot_Bnorm_ROI10.py
review_artifacts.py
write_report8.py
finalize_artifacts.py   実際の図・PDFを目視確認した後だけvisual-confirmedを指定
package_results.py
```

数値コードは数値環境、`review_artifacts.py` とPDF結合を含む仕上げは必要なPyMuPDF環境で実行します。
停止要求は新runの `control/stop_request.json` に `{"stop_requested": true, "reason": "理由"}` を保存します。現在の評価を終えてから止まるため即時停止ではありません。
新geometry・mesh・ROI・点順序・場表現が変われば位置探索キャッシュを無効化します。

## 保存結果の解釈

最新はRMS 2612.995353 ppm、平均52.664281929 mT、30反復上限で停止し、勾配収束基準は未達です。
ROIは固定楕円10×2 mm、平均基準、一次傾斜を差し引きません。Br倍率は仮想モデルで、3倍が実物N40として製造できるとは主張しません。
鋼は公開45#鋼表のPCHIPと既存延長則であり、購入ロットの実測同定ではありません。
材料表外点数は三角形内部標本に基づき、面積割合や角の厳密最大値ではありません。
本体回転の第2段階、3D、完全自動微分による汎用最適化は未実行です。

メッシュ・解・NPZ・ZIPはローカル原本に残ります。GitHubだけからの完全再実行は未検証であり、生データの別媒体バックアップが必要です。
