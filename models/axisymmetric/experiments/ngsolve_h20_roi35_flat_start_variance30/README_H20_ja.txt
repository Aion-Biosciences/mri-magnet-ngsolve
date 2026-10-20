D35/T3・H20：完全平坦形状からの固定λ最適化

プロジェクト: C:\dev\ngsolve_h20_roi35_flat_start_variance30
環境: C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe
Python 3.11.9 / NGSolve 6.2.2608。既存専用環境を再利用。依存版は requirements-lock.txt。

磁石・磁極D100 mm、磁石厚10 mm（z=-18〜-8）、初期磁極厚8 mm、固定背面z=-8、外周前面z=0。
ROIは回転楕円体D35/T3 mm、中心z=20 mm。初期平坦前面z=0基準で固定し、形状とともに移動しない。
全10初期係数ゼロ。係数範囲±4.5 mm、実形状49節点・48直線区間。
λ=.003692780068052225を固定し、初期の分散ゼロから再較正しない。
J=(|B|の高さ線形成分除去後RMS_ppm/100)^2 + λ×半径方向の実肉厚分散/(1 mm)^2。
分散はdr/Rの一様積分。面積重み、平均厚さ、傾き、曲率の罰則なし。
高さ方向勾配<=1e-10 T/m、中心磁場下限なし。ゼロ・丸め誤差相当のゼロ・負厚さはrun全体を即失敗。
主材Sensors2024 45#、感度Ma2015。PCHIP H(B)、整合接線、vacuum_c1外挿を継承。
N40の反跳透磁率・保磁力は initial_model.fem の材料表を読む。磁化方向+z。
FEMファイルの旧形状は使わない。femm_*.csvのBr/Bzゼロ列は形式上のプレースホルダーで、FEMM解析結果ではない。

ROI求積: Gauss t∈[-1,1], q∈[0,1]; r=17.5sqrt((1-t^2)q), z=20+1.5t。
体積重み=π×306.25×1.5×(1-t^2)wtwq。体積612.5π mm^3。
24/48/96/192/384で照合。探索は96以上を採用し、初期・最終とも384とのRMS差0.01 ppm未満を要求。
最終比較は同じ参照メッシュ、同じ次数、同じ192×192物理点。192→384の求積収束も確認する。
ROI空気メッシュ範囲は半径18 mm、高さ16〜24 mm。ROIで形状メッシュ変位はゼロ。

実行順:
conditions_h20.pyで条件図を保存・実画素確認し、verification/conditions_visual_qa.jsonへ記録。
preflight_h20.pyで初期求積点数を選択。単体試験後、run_h20.pyを実行。
SLSQP、総目的値ftol=1e-9、最大120反復。反復上限時のみ同条件で継続して各段階を保存する。
100 ppmは停止条件にしない。最良の制約適合総目的値で最終形状を選ぶ。
validate_h20.pyで独立メッシュ、適応次数、共通精密比較、材料感度、非線形許容値、空気領域、拡大ROI求積、最終随伴勾配を照合。
数値基準を緩めず、未達の下位次数も保存。再試行は完了済み解を再利用し、実行時間を試行別に記録。
finalize_h20.pyで物理制約・目的項・固定λ・初期値・旧4プロジェクト全ファイルの保全を監査。
report_h20.pyで8図、CSV、自己完結HTMLを生成。実画素確認後に audit_h20_delivery.py を実行する。
Library登録は実画素確認後の別工程。

新しいフォルダへの再現 (PowerShell):
& 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe' 'C:\dev\ngsolve_h20_roi35_flat_start_variance30\reproduce_h20.py' --destination 'C:\dev\ngsolve_h20_roi35_reproduction'
既存・現在・保護対象フォルダへの上書きを拒否する。H20の共通参照メッシュだけを継承し、場の解は新規に計算する。
adjoint/の旧検証ファイルは既存単体試験の参照用。今回の実計算証拠はverification/配下。
完全な重複再現計算は納品時には行わず、実際の本計算・試験・検証を記録する。

成果物:
study/conditions.json、numerical_settings.json、optimization_summary.json、final_summary.json
study/stage*/に各段階の全履歴・失敗情報・最良解、study/optimization/に集約。
deliverables/D35_H20_flat_start_comparison.html と PNG、比較・形状・係数・全物理評価点・収束・履歴・時間CSV。
verification/final_checks.json、visual_qa.json、tests.xml、勾配と求積の照合記録。
deliverables/library_delivery_status.json に確認済みLibrary ID。

制限:
局所解であり、大域最適性の証明ではない。細密解析は前進検証であり、細密メッシュ再最適化ではない。
有限空気領域はL=4.8 mから倍増して収束を確認する。最終比較は両形状・両材料とも同じLに統一し、そのLと2Lを照合する。最適化のL=4.8 mは変更しない。Kelvin境界と無条件に同等とはしない。
Ma2015は材料感度であり、購入ロットの保証値や不確かさの上下限ではない。
以前のH25/H40とはROIが異なるため、そのRMSを今回の改善率の基準にしない。
既存H25/H40結果、FEMM、ClassE、CADを変更しない。
