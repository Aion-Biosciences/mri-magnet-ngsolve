import html,json

def build_report(s,rows,fielddiff,timings,convergence,images,picture,table):
    o=s['optimization'];im=s['improvement'];p=s['final_comparison_order'];L=s['final_air_L_m']
    compact=[{k:v[k] for k in ['case','material','rms_ppm','center_T','gradient_T_m','J_B','J_regularization','J_total','min_thickness_mm','thickness_std_mm','active_bound_count']} for v in rows]
    style='body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1500px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:7px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:18px 0}pre{white-space:pre-wrap;background:#f4f7fa;padding:12px;font-size:12px}'
    j=lambda x:'<pre>'+html.escape(json.dumps(x,ensure_ascii=False,indent=2))+'</pre>'
    parts=['<!doctype html><html lang="ja"><meta charset="utf-8"><title>D45/H20 平坦開始最適化</title><style>',style,'</style><body><h1>D45/T3/H20：平坦開始からの再最適化</h1>',
      '<p>D100磁石・磁極、磁石厚10 mm、外周磁極厚8 mm、背面z=−8 mm、磁石z=−18〜−8 mm。ROIは初期外周前面z=0を基準にH20 mmで固定し、直径だけをD35からD45 mmに拡大しました。主材料はSensors2024の45#、Ma2015は材料感度の確認です。</p>',
      '<p>開始形状は係数10個が厳密にゼロの平坦8 mmです。以前のD35最適形状は比較専用で、初期値に使っていません。係数範囲±4.5 mm、λ=.003692780068052225を固定しました。J=(高さ線形傾向除去後RMS ppm/100)²+λ×実際の区分線形肉厚の分散/(1 mm)²。分散は一様dr/Rで評価し、面積重み、平均肉厚、勾配の大きさ、曲率への追加罰則はありません。勾配≤1e−10 T/m、中心磁場下限なし、非正または丸め誤差程度のゼロ肉厚はrun全体を失敗にする規則を維持しています。</p>',picture(images[0]),
      '<h2>同じD45 ROI・共通細密メッシュでの比較</h2>',table(compact),
      f'<p>主材料のRMS低減率は平坦から{im["RMS_reduction_from_flat_percent"]:.6f}%、直前D35形状をD45で再評価した値から{im["RMS_reduction_from_previous_D35_on_D45_percent"]:.6f}%です。総目的値の低減率はそれぞれ{im["total_objective_reduction_from_flat_percent"]:.6f}%、{im["total_objective_reduction_from_previous_D35_on_D45_percent"]:.6f}%です。D35 ROIで以前報告したRMS値をD45の改善基準にはしていません。</p>',picture(images[1]),
      '<h2>厚さ・境界拘束・全指標</h2>',table(rows),'<p>係数番号は0始まりです。active_bound_countは係数範囲の上下限への到達数です。外周厚8 mmと背面は固定。厚さの最小値は実際の区分線形形状全体で確認しています。</p>',
      '<h2>磁場成分と残差の分布</h2>',
      f'<p>3形状×2材料の6ケースを、同じ保存済み参照メッシュh=.25・次数{p}・空気領域L={L:g} mと192×192の物理評価点・体積重みで比較しました。ROI内のメッシュ変位はゼロです。Br/Bz/|B|と符号付き残差ppmを保存し、各形状自身の中心磁場で正規化しています。差分図は新D45形状−直前D35形状です。</p>',picture(images[2]),picture(images[3]),picture(images[4]),table(fielddiff),
      '<h2>最適化の停止と計算時間</h2>',picture(images[5]),
      f'<p>停止理由：{html.escape(o["stop_reason"])}。合計{o["callback_iterations"]}反復。SLSQP ftol=1e−9、1段階120反復の上限に達した場合だけ同条件・全段階の最良実行可能点から継続しました。100 ppmでの早期停止は行っていません。探索メッシュ上の射影勾配∞ノルムは{o["stationarity"]["projected_gradient_inf_per_mm"]:.9g}/mmです。制約下の局所解であり、大域最適性や細密メッシュ上の停留性の証明ではありません。</p>',table(o['optimization_stages']),table(timings),
      '<p>計算時間には初回モデル設定、初回前進解析、定常解析中央値、随伴勾配確認、独立検証を分けて記録しました。既存Python 3.11.9 / NGSolve 6.2.2608の専用環境を再利用しています。initial_project_preparationは入力生成・ファイル複写・保全ハッシュ作成の実測値のみで、手作業を含む総設定時間ではありません。旧形状の再評価と共通メッシュ解析は最適化と重なるため、表の時間は単純加算しません。実行開始から検証完了までの実経過時間を別に示します。並行実行によるCPU競合を含む観測時間であり、単独実行の性能値ではありません。</p>',
      '<h2>数値精度と保存済み解の再利用</h2>',
      '<p>平坦・直前D35形状の物理形状と材料が同じため、保全ハッシュで同一性を確認した旧研究の独立物理メッシュ・解を再利用しました。共通変形メッシュの旧解を外挿していません。新しいD45の点・重みで磁場を評価し、直線フィット、候補中心正規化、RMSをすべて取り直しました。旧メッシュのROI細分範囲がD35だった点は記録し、新D45細分領域を持つ共通細密メッシュと照合しています。基準未達の場合はD45用の独立メッシュで再解析し、空気領域倍増も再確認します。</p>',
      '<p>初期の平坦形状：</p>',table(s['initial_quadrature']['rows']),'<p>初期の比較用D35形状をD45で評価：</p>',table(s['initial_quadrature']['previous_D35_rows']),'<p>最終形状の探索メッシュ：</p>',table(next(v['rows'] for v in s['checks'] if v['kind']=='final_optimization_quadrature_vs_384')),picture(images[6]),table(convergence),
      '<p>h=.5→.25、次数4→5と必要な高次、非線形許容値1e−11→1e−13、ROI積分192→384を確認しました。平坦・旧D35形状のh/次数試験は保存済みL4.8 m、新形状の試験はL9.6 mです。最終比較は全ケースのL・次数・参照メッシュをそろえています。h/次数と空気領域倍増はRMS差0.01 ppm未満かつ残差分布差の体積重みRMS 0.02 ppm未満、共通対独立メッシュは0.02 ppm・0.05 ppm未満、非線形許容値はRMS差0.001 ppm未満、積分はRMS差0.01 ppm未満を判定基準にしています。中心磁場だけでは合格にしていません。</p>',
      f'<p>最終空気領域L={L:g} mから{2*L:g} mへの倍増を、3形状・両材料で確認しました。有限空気領域をKelvin境界と無条件に同等とはみなしていません。探索領域L4.8 mは途中変更していません。</p>',
      '<p>次数6の追加検証で、収束後の保存処理に必要な補助メタデータが欠けた試行が1件ありました。有限空気領域の物理計算には使わない項目で、元の固定メッシュ記録から補い、同一条件で再実行しました。未保存の試行ログと概算所要時間を保持し、物理式・B-H・許容値・判定基準は変更していません。</p>','<h3>採用した検証</h3>',j(s['checks']),'<h3>途中の未達を含む全精度判定</h3>',j(s['lower_order_checks_retained']),
      '<h2>随伴勾配と次段階</h2>',
      '<p>収束した非線形方程式の一貫した接線を使う随伴法です。固定ROIでの高さ線形傾向除去と候補自身の中心磁場正規化を微分に含めています。初期平坦形状の勾配を有限差分で確認し、最終形状は自由係数方向の中心差分と上下限から内側へ向かう2次片側差分を比較しました。0.002〜0.0000625 mmの刻み列、最小刻みで絶対誤差2e−7+1e−3×|随伴値|未満かつ誤差減少（または1e−8未満）の基準を維持しました。</p>',j(s['final_gradient_validation']),picture(images[7]),
      '<p>次段階は今回の細密メッシュでの随伴勾配照合・形状方向ごとの勾配収束確認です。メッシュ変形、非線形B-Hの接線、固定ROI、中心正規化を同じ定義に保ち、再メッシュに伴う評価ノイズと滑らかな変形の微分を分けて確認します。細密メッシュでの再最適化、実材料ロットのB-H同定、製造制約の追加は今回実行していません。Ma2015は材料感度の別モデルで、実ロットの誤差上限を表すものではありません。</p>',
      '<p>82件の単体試験と保全監査を保存しました。過去のD35/H40/H25成果、既存FEMM・ClassEとCADは変更していません。全評価点CSV、条件、解析コード、再現手順、メッシュ・解、図と検証記録を本プロジェクトに保存しています。全複製再実行は行っておらず、再現スクリプトは構文検査と保護先判定を確認しています。</p></body></html>']
    return ''.join(parts)
