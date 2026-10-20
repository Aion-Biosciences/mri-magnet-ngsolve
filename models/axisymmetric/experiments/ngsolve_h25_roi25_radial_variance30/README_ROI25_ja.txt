H25 / ROI D25 / 前回からの固定λによる再最適化

実行フォルダ: C:\dev\ngsolve_h25_roi25_radial_variance30
専用環境: C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe
Python 3.11.9 / NGSolve 6.2.2608。依存関係はrequirements-lock.txt。
元データ: C:\dev\ngsolve_h25_roi20_radial_variance30
前回D20の結果、FEMM、ClassE、CADは変更しない。

変更した物理条件はROI直径20→25 mmだけ。
ROI厚さ3 mm、中心H25 mm、磁石・磁極D100、初期肉厚基準8 mm、磁石厚10 mm。
背面z=-8 mm、外周前面z=0、磁石z=-18～-8 mm。ROIは形状と一緒に動かない。
10係数の範囲±4.5 mm、勾配<=1e-10 T/m、中心磁場下限なし。
肉厚が0、丸め誤差程度の0、負になる場合はrun全体を失敗とする。

初期値は直前のD20最適化で総目的が最小の実行可能形状。
λ=0.003692780068052225を完全精度で引き継ぎ、D25で再較正しない。
「30%」は元の較正条件の名称であり、新ROIでも項の比率を30%に維持する意味ではない。
J_total=(高さ線形傾向除去後RMS_ppm/100)^2 + λ Var_dr(t)/(1 mm)^2。
実形状49節点・48直線区間の肉厚をdr/Rで一様積分する。面積重みは使わない。
平均肉厚、勾配の大きさ、曲率の罰則なし。RMSは各候補の中心磁場で正規化する。

体積積分はGauss t∈[-1,1], q∈[0,1]のテンソル積。
r=12.5sqrt((1-t^2)q), z=25+1.5t [mm]
w=π*156.25*1.5*(1-t^2)*wt*wq [mm^3]、総体積312.5π mm^3。
入力femm_N.csvは互換ファイル名であり、座標と重みだけを使用する。
Br/Bzの0は仮置きで、FEMM解析結果ではない。

主材Sensors2024、感度材Ma2015の45#鋼B-Hを継承。
単調PCHIP H(B)、その一貫接線、vacuum_c1外挿を変更しない。
N40の反跳透磁率とHcは保存材料ファイルを継承し、磁化は+z方向。
内部SI単位、軸対称A_phi=r*uによりr=0の正則性を維持。
メッシュ設定もD20から維持。細分化円柱半径13 mm、z=21～29 mmにD25全域が収まる。
形状変形の支持域はz<12 mm、ROI最下端z=23.5 mmなのでROI変位は厳密に0。

最適化: SLSQP、h=1/次数3/n24、L=4.8 m、非線形許容値1e-11。
総目的ftol=1e-9、各実行の上限120反復。RMS<100 ppmで早期終了しない。
初回は反復上限に達したため、全履歴をstudy/optimization_stage1に保全し、
最良形状から同一条件で追加実行した。study/optimization_stage2が追加履歴。
study/optimizationは全実行の統合履歴。合計反復数と各実行の停止理由を報告する。
旧D20形状と新形状は同じD25/T3/H25 ROI・同じ固定λで比較する。
初期値に依存する局所制約付き解であり、大域最適性は保証しない。
精密メッシュでは選択形状の前進解析を検証し、そのメッシュ上の再最適化や
厳密な停留点証明は行わない。射影勾配は探索メッシュでの診断値。

精密比較: 全形状・両材質で同じ保存基準メッシュh=.25/次数4/n192。
独立した物理形状メッシュh=1/次数3、h=.5/次数4、h=.25/次数4と照合する。
非線形許容値1e-13、空気領域L=9.6 m、積分n96→192も検証する。
有限空気領域をKelvin境界と無条件に同等とは扱わない。
common_*のsolution.solは変形基準座標の解。ROI外ではModel.Bpと逆変形が必要。
全体磁場図には独立した物理形状メッシュの解を使用する。
継承したSHAPE_GRADIENT_NEXT_STAGE.jsonの説明に過去の寸法が残っているが、
使用するのは検証済みのノットと節点だけ。実条件はstudy/conditions.jsonとreference.json。

成果物:
deliverables/ROI25_fixed_lambda30_report.html : 画像埋め込み比較報告書
deliverables/comparison_same_D25_ROI.csv : 主材・感度材の磁場、肉厚、目的値
deliverables/profiles_same_D25_ROI.csv : 旧・新形状の実座標と肉厚
deliverables/optimization_history.csv : 総目的を含む反復履歴
study/optimization_summary.json : 停止理由、初回と定常の時間、射影勾配
study/final_summary.json : 全数値検証と同一ROI改善率
verification/final_checks.json : 試験、固定λ、元データ不変の監査

既存環境を使って新規フォルダへ再現:
  C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe reproduce_roi25.py --destination C:\dev\roi25_reproduction
条件図の確認済みバイトを継承し、試験→随伴勾配検証→最適化→精密検証→図表生成を実行。
最適化はoptimize_with_continuation.pyを使用し、上限到達だけを条件に最大1回追加実行する。
肉厚失敗や他の計算エラーを追加実行で隠さない。
既存runは上書きしない。再生成した結果図は納品前に実画素確認が必要。
保存結果から図だけ再生成:
  C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe report_roi25.py

探索中の前進解析時間はh=1/次数3の条件とウォームスタート時の値。
精密メッシュのゼロ初期値解析時間は各results/*/result.jsonに記録する。
肉厚分散は細かな振動や曲率を直接罰しない。
二つの鋼材入力は実材料ロットの保証値や不確かさの上下限ではない。
