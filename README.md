# NGSolve 磁極設計リポジトリ
## 2026-11-09 Magnet Studio GUI

[GUI・機能仕様・18ケースの閲覧用データと再現手順](projects/magnet_3d/snapshots/session_20261109_magnet_gui/README.md)。条件編集・3D表示・CAD干渉診断までの第1〜2段階を保存しました。FEM/最適化の起動は未接続で、既存の計算結果は変更していません。

## 2026-10-26〜27 JST の追加成果

[2D最適化・3D性能・図表の一覧](docs/SESSION_20261026_27.md)／[原本・除外物の台帳](catalog/session_20261026_27/README.md)／[再現時の注意](docs/REPRODUCE_20261026_27.md)。最終6ケースとユーザー打切り例を区別し、14条件カタログ・左初期値比較・C12軸上図を追加しました。大容量生データはGit外に保持しています。

## 2026-10-24 停留点高さの研究系列

[11試行の比較・最新5層結果](docs/STATIONARY_HEIGHT_20261024.md)／[原本・除外物の台帳](projects/planar_pair_yoke/catalog/stationary_height_20261024/README.md)／[新規コピーと再現準備](docs/STATIONARY_HEIGHT_REPRODUCE_20261024.md)。最新は2D第一段階の5層30磁石、停留高さ65.312765 mm。29反復の時間ガード停止で未収束です。過去の3D/性能研究も保持しています。

## 2026-10-23 セッションの追加保存

[全研究の索引・結論](docs/SESSION_20261023.md)／[原本・除外データmanifest](catalog/session_20261023/README.md)／[新しい作業コピーと復元](docs/REPRODUCE_20261023.md)。有限奥行3Dは [projects/magnet_3d](projects/magnet_3d/README.md)、Radia検証は [projects/radia_validation](projects/radia_validation/README.md) に独立保存しています。以下の初回整理・過去の「3D未実装」は当時の記録です。

NGSolveによる磁石・磁極設計のコード、条件、材料曲線、軽量レポートと検証記録を管理します。ローカルは `C:\dev\ngsolve-magnet-design`、GitHubの非公開リポジトリは [Aion-Biosciences/mri-magnet-ngsolve](https://github.com/Aion-Biosciences/mri-magnet-ngsolve) です。

- [日々のGit操作（初心者向け）](docs/GIT_WORKFLOW.md)
- [平面2Dの最新コード・図・結果索引](projects/planar_pair_yoke/GIT_README.md)
- [今回のGit移行範囲と検査](docs/GIT_PUBLICATION_20261021.md)

軸対称と平面2Dは別モデルとして保管し、既存履歴を維持します。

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
    planar_pair_yoke/ 平面2D。snapshots/reports/catalogを追跡、元の生データはローカル保持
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

**Gitだけをコピーしても大きい結果データは復元されません。** バックアップ時は `models/axisymmetric/experiments/` の無視対象も含むフォルダ全体を保存してください。GitHubにはコード・条件・選択した軽量レポートを保存します。Git LFSと生データのクラウド保管は設定していません。

```powershell
& $py -B tools\verify_repository.py
# 元の14フォルダも再照合する場合
& $py -B tools\verify_repository.py --originals
git status --short
```

元のコード・物理条件・結果の変更はありません。FEMM、ClassE、CAD、KiCadの別プロジェクトにも書き込みません。

`projects/planar_pair_yoke` は別定式化の平面2Dモデルです。2026-10-21の明示承認に基づき、原本を維持して最新コード・条件・軽量レポートと索引を追加しました。過去のREADMEや移行記録の「未公開」は当時の状態です。今回の移行では再計算していません。
