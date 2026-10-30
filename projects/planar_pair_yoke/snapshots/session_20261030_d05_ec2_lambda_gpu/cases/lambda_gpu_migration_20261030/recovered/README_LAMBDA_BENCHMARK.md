# D05 GPU Lambda 移行・3反復ベンチマーク

対象は D05、主磁石20×20 mm、内側18個、奥行60 mm、中央断面ROI 15×3 mm・z35 mm、平均場下限28 mT、λ=0.4。初期値は元プロジェクトの z40 採用設計であり、GPU最適化済み終点ではない。

## 保存場所

- 元コード（変更禁止）：`C:\dev\NGsolve_fast`
- 今回のDeer記録：このフォルダ。
- Lambda：`/home/ubuntu/ngsolve-benchmarks/d05_gpu_lambda_20261030T0353Z`
- 復元済み結果：`recovered/`。全ファイルの照合結果は `recovery_verification.json`。
- 要約：`benchmark_summary.json`、`timing.csv`、`metrics.csv`。
- 数値結果本体：`recovered/project/runs/lambda_gpu_3iter/`。

## 実装と変更範囲

FP64 CGおよびBDDC適用はNGSolve CUDA。メッシュ、接線組立、BDDC構築、形状感度の組立はCPU。設計勾配は目的関数と平均場の2本の随伴解と局所ALE形状微分であり、元の10角度有限差分ではない。

元プロジェクトは変更しない。Lambdaコピーの `acceleration/linux_python.sh` からWSL専用参照と空のライブラリ検索パスを除去した。Windows専用計時の代わりに、`run_lambda_benchmark.py` がLinuxのmonotonic時間とUTCイベントを記録する。既存の数値コード、物理条件、メッシュ設定、収束許容値は維持した。新しい実行設定では最大反復数だけ3に限定し、継続フェーズは起動しない。

Python 3.11.15と固定依存は独立した `env/` に導入。Python本体、uv、キャッシュもベンチマークフォルダ内にある。uvが最初に作成したユーザー用Pythonリンクは、この専用フォルダへ移動した（`python_isolation_note.json`）。システムPython、シェルPATH、GPUドライバを変更しない。

## 検証

`paired_worker.py` は同一の保存初期メッシュ、ゼロ初期ポテンシャル、同一精度を用いてCPUとGPUを順次実行する。両方に同じ随伴実装を適用し、磁場・目的・平均場・10角度勾配・真の線形残差を照合する。GPU側では同じ接線系でCPU随伴解との直接比較も行う。

受入条件と根拠は `CPU_GPU_acceptance.json` に記録。GPU側随伴の事前照合時間にはCPUによる追加検証が含まれるため、その全時間をGPU単独の速度として扱わない。

小規模CUDA/FP64テストと上記照合に合格してから、新規メッシュの初期場を一度求め、GPU最適化の先頭3反復を測定する。通常の冷開始、p4、scale1.3、外境界480 mm、8 NGSolveスレッド、BLAS1を維持する。GPU評価プロセスは1つ、並行FEMなし。

## 時間・メモリの扱い

導入、CUDA確認、CPU/GPU照合、初期場、3反復は別計測。求解単独時間には組立・転送・CG・残差確認が含まれ、メッシュ生成や後処理とは区別する。2秒ごとのRSS/VRAMは標本最大値であり、瞬間最大値を保証しない。

RTX5090比較は `RTX5090_reference.json` を使用。過去WSLではmonotonic時計のずれが記録されたため、中間反復はUTCログ時刻を参照する。専用のWindowsホスト計時境界ではないので参考比較に限る。CPU・OS・メッシュの丸め差もあり、GPU単体の性能比ではない。m8aの有限差分版との比較には、さらに勾配アルゴリズムの違いが含まれる。

## 再実行

既存出力を上書きせず、Lambda上の新しい空フォルダに `source_bundle.tar.gz`、`setup_remote.sh`、`paired_worker.py`、`run_lambda_benchmark.py` を配置する。必要な計算承認を得たうえで次を実行する。

```bash
bash setup_remote.sh
env/bin/python -u -B run_lambda_benchmark.py > pipeline.log 2>&1
```

`pipeline_status.json` は工程、`pipeline_heartbeat.json` は生存、`project/runs/lambda_gpu_3iter/status.json` と各評価のstatusは数値進展を示す。heartbeatだけで収束や進展を判断しない。既存run名があれば再実行は失敗する設計。

これは最大3反復の移植・速度検証であり、最終最適解や厳密KKTの証明ではない。3反復候補に対する最終cold/p5/外境界検証は今回の範囲外。電源操作、Git公開、新規認証設定は実施しない。
