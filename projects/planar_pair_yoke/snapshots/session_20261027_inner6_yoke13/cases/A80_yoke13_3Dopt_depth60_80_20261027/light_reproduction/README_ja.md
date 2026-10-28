# 中央厚13 mm・60/80 mm独立3D局所改善

両奥行きとも同一の13 mmヨーク2D確定解から開始し、内側3対と外側対称角の4変数をそれぞれ最適化した。
全磁石強度1。主磁石20×10 mm、中央厚13 mm、外角7～30度、外端残厚3 mm以上、全幅90 mm以下、意図的接触以外の隙間0.5 mm以上。
主磁石外側下角x±40、内側下角z0を保ち、ヨーク切削面・磁化を角度に追従させる。内側中心位置は固定。
目的 J=(面積加重一次平面除去残差分散+0.4×一次傾斜分散)/実際の平均|B|²。
ROIは中央断面y=0上、全幅15×全高3 mm楕円、中心z35 mm。体積ROIではない。
ユーザー指示に従い3Dには50 mT下限制約を課していない。元の2Dは50 mT制約付きのため、設計差は有限奥行きと制約差の両方を含む。
比較はoutput/comparison.csv。平均磁場と絶対RMSも保持し、均一度改善による磁場低下を隠さない。各depth*/results/optimization_result.jsonにPareto候補を保存した。

## 終了・精度
- 奥行き60 mm: {'reason': 'Practical stagnation <0.1% objective improvement over five accepted steps; not strictKKT', 'strict_KKT_certified': False}; 9反復、101個の固有FEM評価、最適化経過2472.6秒。
- 奥行き80 mm: {'reason': 'CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH', 'optimizer_success': True, 'strict_KKT_certified': False}; 6反復、74個の固有FEM評価、最適化経過2176.6秒。
実用終了・局所候補であり、厳密KKT達成や大域最適の証明ではない。
選択候補は全完了評価の最良値で、最適化の差分ステンシル点を含む。生の反復終点はhistory/checkpointに別保存。サブppmの差を離散化に依存しない改善とは解釈しない。
同じ選択候補をゼロ初期場から独立評価し、p3/p4および外部境界480/960 mmを比較。採用場はp4。
3D残差目標1e-12。材料の既存B-H/C1外挿は変更なし。1.91 Tは表の最終点であり物理的硬い飽和上限ではない。
中心軸x=y=0の局所 d|B|/dz とROI全体の一次フィットgzは異なる量。差分h=.1 mm採用、.025/.05/.2 mm比較を保存。
ROI高さ20～50 mm、1 mm間隔で平均と一次平面を再計算し、残差/全RMSをppmとmTで保存。最適化した高さは35 mmだけ。

## 計算・速度
NGSolve6.2.2608、Python3.11.17。4プロセス×8スレッドを奥行きごとに実行し、最大8プロセス/64スレッド、BLAS1。
初回1度差分と0.5度確認で改善方向を解像できることを確認。独立最適化なので両奥行きの最終設計は異なる。
速度試験は最適化・検証後、同一80 mm最終設計・同一p4メッシュ・ゼロ初期場で8/16スレッドとBDDC更新間隔2/3を3回比較。
最良の数値一致確認済み設定=coldfast_period3、単発評価倍率=1.4709。
これは実測単発求解時間の比であり、最適化全体の高速化倍率や異なるP×Tでのバッチ性能を測定したものではない。
接線行列は毎Newtonで更新し、BDDCの再利用と区別。実残差・ROIベクトル・目的一致を検証している。
各ジョブ時間の合計は並列実行の実経過時間ではない。results/completed_profile.jsonと各optimization_result.jsonを参照。

## 再現・保存
新しい空フォルダへcode/config/inputs_2dとguardをコピーして再実行する。既存結果内で再実行しない。
code/run_depth.py <60|80> diagnose、続いてoptimize。全評価の設定は重い保存側、最終設定はdepth*/final_checks/config/case3d.json。
code/final_checks.pyは独立検証、code/speed_trials.pyは完了後の速度比較。
完全な場・mesh・全評価ログ保存先Deer: C:\Users\shiro\Documents\Codex\2026-10-26\task-2\A80_yoke13_3Dopt_depth60_80_20261027\remote_snapshot
EBS: /mnt/ngsolve/experiments/A80_yoke13_3Dopt_depth60_80_20261027
ファイル一覧・SHA256はheavy_and_all_files_sha256.json。軽量ZIPは全FEM場の代替ではない。
旧結果は変更せず入力SHA256も照合済み。認証情報やLibrary転送補助は含めない。Git操作は別途承認待ち。

## 交差比較と計時の解釈
各奥行きで両設計を評価した目的RMS差は60 mmで0.824 ppm、80 mmで0.300 ppm。
p3/p4差1.124/1.352 ppmより小さく、奥行き別の異なる最適設計の存在を数値精度以上の確度では認定できない。
共通2D設計からの3D目的改善は約4.46/4.15%、平均場低下は約7.92/7.80%。両方のトレードオフを評価する必要がある。
実測の主費用は接線行列組立とBDDC更新の合計、およびCG求解。前者を純粋な因数分解時間と解釈してはいけない。
同一メッシュの単発cold求解は8スレッド75.365秒、16スレッド52.730秒、16スレッドでBDDC更新間隔3は51.238秒。
最後の約2.8%の差は各1回の測定であり反復測定の確証はない。全最適化の1.47倍高速化を実測したという意味ではない。
他メッシュへのwarm start、随伴形状感度、16スレッドでの全バッチスループットは未測定。
