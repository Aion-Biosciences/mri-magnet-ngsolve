# 2026-10-23 保存研究の確認・復元

まず [日別索引](../catalog/session_20261023/README.md) と各studyのIMPORT_NOTEを読み、2D/3D、μr=1/1.05、cold/warm、ROI断面/体積を区別してください。凍結snapshot内で計算・作図・report更新を実行しません。

## 求解しない確認

```powershell
python -B tools/verify_session_20261023.py
# 同じDeer、または復元したバックアップrootから原本もSHA照合
python -B tools/verify_session_20261023.py --originals
# 任意: 一時的な別フォルダで復元・拒否動作を試す（ソルバーは起動しない）
python -B tools/test_session_workspace.py
```

これらは標準ライブラリだけで検査し、NGSolve/Radiaをimportしません。メッシュ/解を再計算せず、既存の数値精度保証を増やしません。

## 新しい作業コピー

```powershell
python -B tools/prepare_session_20261023.py --study angle4 --output C:/scratch/angle4_check --data inputs
# 別PCで元taskのバックアップを移した場合
python -B tools/prepare_session_20261023.py --study angle4 --output D:/work/angle4_check --data all --task3-root D:/backup/task-3 --radia-task-root D:/backup/radia-task --ngsolve-python D:/envs/ngsolve/python.exe --cuda-bin 'C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA/v13.2/bin/x64'
```

`--output`は存在しない新規フォルダに限ります。原本・snapshot・reports・experimentsへの書込みを拒否します。`--data none`（既定）は追跡したファイルだけ、`inputs`は入力用生データ、`all`は検証/比較再現用の全mesh/sol/npz/npyをローカルから復元。全コピー前にhashを確認し、不足/不一致なら準備を停止。ZIP・環境・配布バイナリ・個人/認証情報は復元しません。
作業コピーだけで、Python文字列/設定JSONにある原本root・repo・Python実行ファイルをCLI指定へ置換します。元snapshotのバイトは保持し、変更前後hashをWORKSPACE_PREPARATION.jsonに記録。2D性能試験の古いaccepted_029/030への参照は`--task3-root`配下の元12変数runへ明示的に設定します。元12変数runのraw backupは今回の8件とは別に必要です。
作業コピーは過去結果を含むため、再試験はNEW tagを使います。旧結果を削除して同名再実行しません。`--data all`で復元した過去結果は比較入力として保持。snapshotの過去authorizationフラグは新しい計算の許可ではありません。

## 実行経路（別途計算を行う場合）

| study | コマンド・必要な入力 |
|---|---|
| cpu2d | `scripts/benchmark_cpu.py --tag NEW --scale production --threads 8 --task-manager --repeats 1`。旧12変数runのaccepted_029/030、参照mesh/stateが必要。 |
| depth3d | `code/evaluate3d.py --tag NEW --scale 1.5 --order 4 --extent 480 --linear bddc --tolerance 1e-12 --max-dof 600000`。同じ寸法/configを確認。 |
| accel3d | 元READMEのcold/assemblyモード。保存p4 mesh/solutionをinputsへ復元する。 |
| angle4 | `code/angle_shape.py --tag NEW --model depth60_boundary480_p4 --threads 8 --mode production --cold`。GPU単体は`code/gpu_fem_trial.py --tag NEW --model depth60_boundary480_p4 --threads 8`。 |
| webgl | 既存 `viewer/geometry_depthbuffer.html` をローカルブラウザで開く。回転表示にsolver不要。再capture時だけChrome場所をCLIで設定。 |
| radia_basic | 元REPRODUCE.mdの各guarded小規模試験。専用Radia Pythonで起動。 |
| radia_2d | `scripts/launch_refinement.py fem`または`radia`。`--radia-python`で設定内environment_pythonを指定、`--data all`で入力メッシュと比較データを復元。保存後集約は完了runが単一か確認。 |
| radia_3d | `code/launch.py solve 10 20 forward-newton`。元Br/recoilを保つ粗い1回評価。`preflight 1 3`は規模確認だけで、1 mm solveへの変更を推奨しない。 |

依存は [版とwheel SHA](../environment/session_20261023.json)、[Radiaの可搬固定リスト](../environment/radia-5.3.3-windows-py312-lock.txt) を参照。旧lockのローカルfile URLは履歴として保持。Windows cp312 wheelのSHAと、NGSolve/Netgen6.2.2608依存を確認してから別環境を用意します。この保存作業はインストールしません。
NGSolve3DはPython3.11.9、Radiaは独立Python3.12.13で、既存環境を更新して統一しません。GPU試験はWindows CUDA Driver/NVRTC13.2の既存DLLを使う独自FP64作用素。Linux/A100移植やNGSolve CUDA buildの再現は未検証、WSL読取りはE_ACCESSDENIEDでした。PDF補助/Chrome/フォントは端末依存です。
各スクリプトに元の性能試験条件（NGSolve8、BLAS1、BELOW_NORMAL）があります。新しい重い計算の既定はrepo AGENTSの1thread/逐次で、8thread比較を再実行する際はその明示範囲を確認してください。準備ツールは計算や環境変更を行いません。
