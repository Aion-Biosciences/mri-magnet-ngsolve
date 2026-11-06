# 奥行70 mm・外側固定・内側上中段3 mm角追加の最適化

今回の採用候補は **eval_0032、30反復上限で終了、最適化収束は未認定** です。
保存された最終場は独立cold・p5・外境界拡大・ROI積分検証に合格しています。
凍結アーカイブ内で計算を実行しないでください。既存結果を上書きしません。

- [図入りPDF報告書（13ページ）](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/pdf/fixed_outer_add3_middle_top_ROI36_report.pdf)
- [最終数値と検証](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/FINAL_SUMMARY.json)
- [3D配置](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/geometry_3d.png) ／ [磁化断面](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/magnetization_sections.png)
- [全体磁場・磁束線](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/full_field_flux.png) ／ [ROI均一度](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/ROI_uniformity_sections.png)
- [中心Z軸の磁場と局所勾配](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/center_axis_field_gradient.png) ／ [軸CSV](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/center_axis.csv)
- [最終角度](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/angles.csv) ／ [全磁石の磁化](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/magnetization.csv)
- [GPU使用状況](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/GPU_usage.png) ／ [ヨーク端部](NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1/output/yoke_arc_detail.png)

## 条件と結果

外側N35H磁石30×20×70 mmの左右2個は前回採用角13°で形状・位置・磁化を固定。
内側N40は5×5×12 mmを60個、3×3×12 mmを上段と中段に計20個、全82個です。
奥行5分割は12 mm×5、間隙2.5 mm×4で全長70 mm。
上段ほど外側へ13°傾斜相当で位置を固定し、全内側の初期磁化は左向き、強度1固定。
左右と前後の対称縮約で24角度（形状と磁化を同時回転）、各角度[-π,π]です。
中段3 mm角の中心はx=±3.8 mm。±4 mmでは全角度包絡の間隙が0.397744 mmになるため、
新設中段磁石のみ0.2 mm内側へ置いて0.597744 mmを確保しました。上段はx=±4 mm。
中央ヨーク厚10 mm、R30 mm端部、スリットなし。中央上面をz=0とします。

ROIは中心(0,0,36) mm、全径15×15×3 mmの楕円体体積。
目的Jは傾斜除去後の|B|分散/平均² + 4.562227340614752e-5×||g||²/(1 T/m)²。
1 T/mはsoft目標。平均28 mT以上、非接触間隙0.5 mm以上、鋼残厚3 mm以上を維持。
材料はμr=1.05、N40 Br=1.279843943536132 T、N35H Br=1.21 T、
非線形鋼はma2015のH(B)とvacuum_c1尾部。鋼材のロット実測・不可逆減磁・製造公差は未認証です。

|同一ROI・p4|初期|採用最終|
|---|---:|---:|
|平均磁場 mT|136.020708|74.808919|
|傾斜込みraw RMS ppm|25430.578|7084.508|
|傾斜除去後RMS ppm|19624.129|4221.089|
|体積一次fit傾斜norm T/m|3.279625|0.634507|
|J|8.7581683104e-4|3.6185072475e-5|

最小非接触間隙0.570163 mm（余裕0.070163 mm）、鋼残厚3.251468 mm（余裕0.251468 mm）。
独立p5ではraw RMS 7084.385 ppm、detrended RMS 4221.289 ppm、平均74.810009 mT。
軸上局所d|B|/dzとROI体積fitの3D傾斜は異なる量です。近傍2–30 mmのピークは次数・メッシュ依存に注意してください。

最適化UTC wall timeは3756.570365秒（1時間2分37秒）、準備から検証・図QA・ローカル納品まで4732.508374秒（1時間18分53秒）。
2026-11-06 UTCに実行、run名の20261107はJSTの日付です。内部Linuxタイマー3609.596218秒とは時計定義が異なり、比較にはUTC時刻差を使用します。
RTX5090、FP64 GPU組立・CG/cuDSS再利用、CPU4・BLAS1・単一ワーカー。
CPU並列化の比較記録は継承検証であり、今回新たな高速化測定をしたものではありません。

## 再現と原本保全

実行条件の正本はconfig/experiment.json、config/case3d.json、config/initial_angles.json。
モデルはcode/model24.py、運動写像はcode/motion24.py、入口はACTIVE_WORKFLOW.txtを参照。
旧名optimize_outer6.pyを使用していますが、このrunでは外側角度は固定で内側24変数です。
source/は固定外側形状と比較元・継承CPU試験の出典であり、過去runの指標を今回の結果と混同しないでください。
未使用の継承ヘルパーと古いD05用case/geometry_templateは収録せず、実際に必要なimport・起動スクリプト・GPUビルドソースを収録しました。

1. C:/dev/NGsolve_fast/tools/manage.pyのdry-runで一意な新runを用意し、code/config/source/inputs_2dをそこへコピーします。
2. 既存のNGSolve対応Python3.11/WSL・CUDA/cuDSS環境を使用します。linux_python.shのNGSOLVE_FAST_ENV、GPUビルドのNGSOLVE_FAST_DEPSは利用環境に明示設定してください。システムやドライバの自動変更はしません。
3. code/cache_bddc_build.py、gpu_coarse_build.py、gpu_assembly_build.py、gpu_resident_csr_build.pyで必要な4共有ライブラリを新runに構築します。BDDCの安定化ソースと相対1e-12対称性ガードを維持します。
4. prepare24.py、check_shared_kinematics.pyの軽量検証後、明示的に許可された新計算でのみpipeline24.pyを実行します。既存ログ・lock・完了状態はコピーせず新規に作成し、継承CPU比較の由来を明記してください。
5. postprocess24.pyは保存済み収束場から作図します。再描画にはGit外のNPZ/メッシュ/保存場が必要です。PDF生成ソースはreport24.py、report_pdf24.py、pdf_layout24.py。

Git保存時の新規チェックは構文、24変数の形状/磁化写像、設定・結果整合、全原本とコピーのSHA256、秘密情報・サイズ・リンク検査です。磁場求解や最適化は再実行していません。
既存の数値検証と13ページ・7画像の目視QA記録は原本のまま保存しています。

原本はDeerの C:/dev/NGsolve_fast/runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1 に保管。
repository catalog/session_20261107_fixedouter_add3mid_roi36/source_inventory_*.jsonに全原本の相対パス・容量・SHA256、payload_files.jsonにGit収録ファイルを記録。
メッシュ、保存場、NPZ、BREP、.so、キャッシュ、6004個の計時マーカー、重複HTML/PDFレンダリングはGitに収録しません。
既存manifestの除外ファイル参照・絶対パスは当時の由来を示し、Git内で存在するという意味ではありません。
Gitは完全な生データバックアップではなく、今回別媒体への複製は行っていません。
秘密鍵、認証情報、Library転送管理は収録していません。既存非公開リポジトリ以外への公開・共有は行いません。
