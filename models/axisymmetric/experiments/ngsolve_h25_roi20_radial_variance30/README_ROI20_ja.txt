H25 / ROI D20 / 前回30%固定λの再最適化

実行フォルダ: C:\dev\ngsolve_h25_roi20_radial_variance30
独立環境: C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe
Python 3.11.9 / NGSolve 6.2.2608。依存関係はrequirements-lock.txt。
前回D10結果、FEMM、ClassE、製造CADは変更しない。

変更した物理条件はROI直径10→20 mmのみ。
ROI厚3 mm、中心H25 mm、磁石・磁極D100、初期厚基準8 mm、磁石厚10 mm。
背面z=-8 mm、外周前面z=0、磁石z=-18～-8 mm。固定ROIは形状と一緒に動かない。
10係数の範囲±4.5 mm、勾配<=1e-10 T/m、磁場下限なし。
肉厚0/丸め曖昧0/負値に到達すればrun全体を失敗とし、クリップや罰則で継続しない。

初期値は前回D10 ROIでの30%最良実行可能形状。
λ=0.003692780068052225を保存済みCSVから完全精度で引き継ぐ。D20で再校正しない。
J_total=(高さ線形除去後RMS_ppm/100)^2 + λ Var_dr(t)/(1 mm)^2。
実形状49節点・48直線の厚みをdr/Rで一様に積分する。面積重みなし。
平均厚み、傾斜、曲率の罰則なし。RMSは各候補自身の中心磁場で正規化。
体積積分点はGauss t∈[-1,1], q∈[0,1]のテンソル積で生成。
r=10sqrt((1-t^2)q), z=25+1.5t [mm]。
w=π*100*1.5*(1-t^2)*wt*wq [mm^3]、総体積200π mm^3。
inputs/*/femm_N.csvは互換ファイル名であり、座標・重みだけを使用する。
Br/Bz列の0は仮置きで、FEMM解析結果ではない。

主材Sensors2024、感度材Ma2015の45#鋼B-Hを継承。
単調PCHIP H(B)、一貫した接線、vacuum_c1外挿を変更しない。
N40の反跳透磁率とHcは保存済み材料ファイルを継承し、+z磁化とする。
内部はSI単位、軸対称A_phi=r*uで軸正則性を維持。
ROI拡大に合わせて細分化用空気円筒の半径のみ8→13 mmへ拡張。
形状変形の支持域はz<12 mm、ROI最低z=23.5 mmなのでROI変位は厳密に0。

最適化: SLSQP、h=1/次数3/n24、L=4.8 m、非線形許容値1e-11。
総目的ftol=1e-9、最大120反復。RMS<100 ppmによる早期終了はない。
新旧形状は必ず同じD20/T3/H25 ROI、同じ固定λで比較する。
初期形状に依存する局所制約付き解で、大域最適性を保証しない。
細密段階は選択形状の前進解析を検証する。細密メッシュ上での再最適化や
厳密な停留点証明は行わず、探索メッシュの射影勾配を診断値として記録する。

精密評価: 全形状・両材質で同じ保存基準メッシュh=.25/次数4/n192。
独立物理再メッシュh=1/次数3、h=.5/次数4、h=.25/次数4と照合。
非線形許容値1e-13、空気領域L=9.6 m、積分n96→192も確認する。
有限空気領域をKelvin境界と無条件に同等とは扱わない。
common_*のsolution.solは変形基準座標の解。ROI外はModel.Bpと逆変形が必要。
全体磁場図には独立した物理形状メッシュの解を使う。
旧SHAPE_GRADIENT_NEXT_STAGE.jsonの説明文には過去寸法が残るが、使用するのは
検証済みノット・節点のみ。現条件はstudy/conditions.jsonとinputsのreference.jsonが正。

成果物:
deliverables/ROI20_fixed_lambda30_report.html : 画像埋め込み比較レポート
deliverables/comparison_same_D20_ROI.csv : 共通精密メッシュの磁場・厚み・目的値
deliverables/profiles_same_D20_ROI.csv : 旧・新形状の実座標と厚み
deliverables/optimization_history.csv : 総目的を含む反復履歴
study/optimization_summary.json : 停止理由、初回/定常解析時間、射影勾配
  定常前進時間はh=1/次数3の探索内ウォームスタート中央値。
  細密メッシュのゼロ初期値からの解析時間は各results/*/result.jsonに別記。
study/final_summary.json : 全数値検証と時間、同一ROI改善率
verification/final_checks.json : 試験・固定λ・旧結果不変の監査

新規フォルダへ再現:
  python reproduce_roi20.py --destination C:\dev\roi20_reproduction
同一条件図の確認済みバイト列を継承し、試験→勾配検証→最適化→精密検証→図表を実行。
既存runは上書きしない。新しく生成された結果画像は納品前に実画素確認が必要。
保存済み結果から図だけ再生成:
  python report_roi20.py

平均厚みは罰則に含まれず、分散低下とともに増減し得る。
厚み分散は傾斜・曲率正則化とは異なり、細かな振動を直接罰しない。
二つの鋼材入力は実ロット・熱処理の保証値や不確かさの上下限ではない。
