D25/T3・H40：完全平坦形状からの固定λ最適化

プロジェクト: C:\dev\ngsolve_h40_roi25_flat_start_variance30
環境: C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe
Python 3.11.9 / NGSolve 6.2.2608。既存専用環境を再利用。依存版はrequirements-lock.txt。

条件:
磁石・磁極D100 mm。磁石厚10 mm、z=-18〜-8 mm。
磁極初期厚8 mm、背面z=-8、初期平坦前面・固定外周前面z=0。
ROIは回転楕円体D25/T3 mm、中心z=40 mm。形状と一緒に動かない。
形状は10係数・49節点・48直線区間、全初期係数ゼロ、係数範囲±4.5 mm。
λ=.003692780068052225を固定。ゼロ分散から再較正しない。
J=(高さ線形成分除去後のRMS_ppm/100)^2 + λ×実厚さの半径方向分散/(1 mm)^2。
厚さ分散はdr/Rで一様積分。面積重み、平均、傾き大きさ、曲率の罰則なし。
磁場勾配<=1e-10 T/m、中心磁場下限なし。非正または丸め誤差相当のゼロ厚さはrun全体を失敗にする。
主材Sensors2024 45#、感度材Ma2015。材料値、PCHIP H(B)、整合接線、vacuum_c1外挿は継承。
N40の反跳透磁率・保磁力はinitial_model.femを材料ソースとして読む。磁化は+z。
このFEMファイルの形状は使用しない。femm_*.csvのBr/Bzゼロ列は形式維持のダミーで、FEMM解析結果ではない。
ROI求積: Gauss t∈[-1,1], q∈[0,1]、r=12.5sqrt((1-t²)q), z=40+1.5t。
体積重み=π×156.25×1.5×(1-t²)wtwq。体積312.5π mm³。

実行順:
conditions_h40.pyで条件図を保存・実画素確認後、verification/conditions_visual_qa.jsonに確認記録。
run_h40.pyは実モデルの初期随伴照合を行い、SLSQP ftol=1e-9、各120反復で実行。
反復上限の場合だけ同条件で継続し、最大4段階を保存。その他の失敗を隠して続行しない。
100 ppm到達は停止条件ではない。最良の制約適合総目的値で選ぶ。
validate_h40.pyは最終形状の範囲内差分照合、独立メッシュ、共通メッシュ、求積、許容値、空気領域の検証。
中間→細密の基準を超えた場合は元の失敗判定を残し、同じ空間メッシュで次数4→5を追加。平坦形状では0.01 ppm基準を超えたため refine_h40_order.py で5→6まで検証。最終比較は2形状・2材料とも同じ参照メッシュの次数5に統一。下位次数の未達結果は study/validation_before_order_refinement.json に保持。Ma2015平坦の次数5→6が未達なら次数7を5と6の両方に照合し、同じ基準を要求。元の未達値は最終要約にも保持。
基準を満たさない場合は失敗として結果を残す。勝手に基準を緩めない。
finalize_h40.pyで目的値、形状積分、固定λ、保存済みH25全ファイルの保全等を確認。
report_h40.pyで8図、CSV、自己完結HTMLを作成。画像実画素の確認後にaudit_h40_delivery.pyを実行。
Library保存は画像確認後の別工程。

新しいフォルダでの再現 (PowerShell):
& 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe' 'C:\dev\ngsolve_h40_roi25_flat_start_variance30\reproduce_h40.py' --destination 'C:\dev\ngsolve_h40_roi25_reproduction'
既存フォルダ、現在のプロジェクト、保護対象H25フォルダへの上書きを拒否する。
同一の保存済みH40参照メッシュを継承し、新しい解析を実行する。
adjoint/の旧検証ファイルは既存単体試験の参照用。H40本番の証拠はverification/combined_gradient_validation.jsonとfinal_gradient_validation.json。
完全な重複再現実行は通常の納品時には行わず、実際の本計算・試験・検証を記録する。

結果:
study/conditions.json、optimization_summary.json、final_summary.json
study/stage*/ に各段階の履歴・失敗情報・最良候補。
study/optimization/result.json に全段階を連結した履歴。
deliverables/D25_H40_flat_start_comparison.html、PNG、比較・形状・係数・収束・時間CSV。
verification/final_checks.json、visual_qa.json、tests.xml。
deliverables/library_delivery_status.json に保存が確認されたLibrary ID。

制限:
局所最適解であり、大域最適性は証明しない。細密解は前進検証で、細密メッシュ再最適化ではない。
有限空気領域L=4.8 mをL=9.6 mへ拡大して確認し、Kelvin境界と無条件に同一とはしない。
Ma2015は材料感度であり、製造ロットの保証値や不確かさの上下限ではない。
H25結果との直接のRMS改善率比較はしない。既存H25、FEMM、ClassE、CADを変更しない。
