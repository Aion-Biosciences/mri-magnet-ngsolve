# NGSolve 磁極設計リポジトリ

軸対称の永久磁石・磁極設計に関するコード、条件、材料曲線、計算結果と検証記録を集約した **Deer 上のローカル Git リポジトリ**です。作成先は `C:\dev\ngsolve-magnet-design`。リモートは設定していません。

既存のモデルの表示名は、指定どおり **「NGsolve軸対象磁極最適化プロジェクト」** です。物理的な分類は軸対称（r-z）モデルで、`models/axisymmetric/` に独立させました。同じ定式化の寸法・ROI違いはその中の実験として保持し、新しい平面2D・3Dの定式化は別モデルとして追加できます。

既存の14フォルダは `models/axisymmetric/experiments/` へ内容を変更せずコピーしました。元の `C:\dev\ngsolve_*` は保持しています。仮想環境と生成キャッシュは移設せず、除外したファイルも元のハッシュ台帳に記録しています。

## 内容を見る

- [全14実験の索引](docs/EXPERIMENTS.md)
- [D50/T3/H18 の計算時間の内訳](docs/D50_TIMING.md)
- [移行・保管方針](docs/MIGRATION.md)
- [再現手順](docs/REPRODUCTION.md)
- [軸対称プロジェクト](models/axisymmetric/README.md)
- [D50/H18 の保存済み比較レポート](models/axisymmetric/experiments/ngsolve_h18_roi50_flat_start_variance30/deliverables/D50_H18_flat_start_comparison.html)
- [移行時の全ハッシュ照合結果](catalog/migration_verification.json)

```text
ngsolve-magnet-design/
  models/
    axisymmetric/    NGsolve軸対象磁極最適化プロジェクト
      experiments/   既存14実験。元の構成とバイト列を保存
        ngsolve_.../ *.py, inputs/, sources/, study/, results/, ...
      runs/          今後の軸対称実験。一意な名前で新規作成
    planar2d/        別定式化の案内。実装先は下記の別タスク領域
    3d/              将来の別定式化。説明のみ、未実装
  projects/
    planar_pair_yoke/ 別タスク専用の平面2Dモデル作業場所（今回の編集対象外）
  tools/             新規実験の準備・実行、ハッシュ確認、時間集計
  environment/       Python/NGSolve情報と固定依存版
  catalog/           実験索引、全ファイルSHA-256、共通コードの版別対応
  docs/              運用・時間内訳・移行記録
```

各実験の `inputs/` は寸法・形状・評価点・重み、`sources/` は材料出典、`study/` は条件・履歴、`results/` はメッシュ・解、`verification/` は検証、`deliverables/` は図表・レポートです。実験によって `diagnosis/`、`speed/`、`candidate_femm/`、`fixtures/`、`baseline/`、`calibration/` もあります。`catalog/shared_components.json` は軸対称モデル内の同一コードをハッシュで分類します。異なる版のカーネルを一括置換していません。

## 新規実験

現時点の準備ツールは、検証済み **D100磁石／D50 ROI／H18／T3／磁極初期厚8 mm** の条件をそのまま複製します。寸法を変更する汎用ジェネレーターではありません。変更時はコード中の固定寸法、サンプリング、図、検証条件も合わせて確認します。

```powershell
Set-Location C:\dev\ngsolve-magnet-design
$py = 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe'
& $py -B tools\create_experiment.py --name d50_h18_next
& $py -B tools\run_experiment.py --name d50_h18_next --phase smoke
```

これでコード・入力を `models\axisymmetric\runs\d50_h18_next` に準備し、82件の単体試験を実行します。本格解析は起動しません。過去の保存済み解への参照は、このリポジトリ内のコピーへ付け替えます。既存の同名runは拒否します。

フル再現は別途 [再現手順](docs/REPRODUCTION.md) の明示コマンドを実行します。今回の整理では長時間の最適化・検証は再実行していません。

## Gitとデータ

ソース、条件、材料表、小さい集計・ログをGitで管理します。大きいCSV、メッシュ、解、NPZ、画像、HTML、ZIP等は同じリポジトリフォルダ内に保管し、Gitには内容のSHA-256と場所を記録します。`catalog/tracking_policy.json` が初回分類規則、`.gitignore` が対象一覧です。

**Gitだけをコピーしても大きい結果データは復元されません。** バックアップ時は `models/axisymmetric/experiments/` の無視対象も含むフォルダ全体を保存してください。Git LFS、クラウド保管、リモート公開は今回設定していません。

```powershell
& $py -B tools\verify_repository.py
# 元の14フォルダも再照合する場合
& $py -B tools\verify_repository.py --originals
git status --short
```

元のコード・物理条件・結果の変更はありません。FEMM、ClassE、CAD、KiCadの別プロジェクトにも書き込みません。

`C:\dev\ngsolve-magnet-design\projects\planar_pair_yoke` は、新しい平面2Dモデルの単発解析を担当する別タスク専用です。この整理作業からは内部を作成・変更・コミットしません。軸対称の条件違いとは分離します。
