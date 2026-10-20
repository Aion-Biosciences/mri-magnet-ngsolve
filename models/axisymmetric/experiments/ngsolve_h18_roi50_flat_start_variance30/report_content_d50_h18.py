import html,json

def build_report(s,rows,fielddiff,timings,convergence,images,picture,table):
    o=s['optimization'];im=s['improvement'];p=s['final_comparison_order'];L=s['final_air_L_m']
    sens={v['case']:v for v in rows if v['material']=='ma2015'};sensitivity_delta=sens['optimized']['rms_ppm']-sens['previous_D45']['rms_ppm']
    jobs={v['tag']:v for v in s['independent_jobs']};steel_rows=[]
    for key,tag in s['final_physical_field_tags'].items():
        job=jobs[tag];b=job['result']['steel_B_statistics'];steel_rows.append({'case':job['case'],'material':job['material'],'max_sampled_B_T':b['max_sampled_B_T'],'percentile_95_T':b['percentiles_T']['95'],'percentile_99_T':b['percentiles_T']['99'],'table_endpoint_B_T':b['table_endpoint_B_T'],'fraction_samples_above_table_endpoint':b['fraction_samples_above_table_endpoint'],'samples':b['samples']})
    compact=[{k:v[k] for k in ['case','material','rms_ppm','center_T','gradient_T_m','J_B','J_regularization','J_total','min_thickness_mm','thickness_std_mm','active_bound_count']} for v in rows]
    style='body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1500px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:7px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:18px 0}pre{white-space:pre-wrap;background:#f4f7fa;padding:12px;font-size:12px}'
    j=lambda x:'<pre>'+html.escape(json.dumps(x,ensure_ascii=False,indent=2))+'</pre>'
    parts=['<!doctype html><html lang="ja"><meta charset="utf-8"><title>D50/H18 平坦開始最適化</title><style>',style,'</style><body><h1>D50/T3/H18：平坦8 mmからの最適化</h1>',
      '<p>D100磁石・磁極、磁石厚10 mm（z=-18..-8 mm）、磁極背面z=-8 mm、外周前面z=0固定。ROIは初期前面を基準としたH18 mm、D50/T3 mmの固定回転楕円体です。主材料はSensors2024の45#、Ma2015は材料感度の確認です。</p>',
      '<p>係数10個すべてゼロの平坦8 mmから開始しました。前回D45/H20最適形状は比較専用で、初期値には使っていません。係数範囲±4.5 mm、λ=.003692780068052225は固定です。J=(高さ線形傾向除去後RMS ppm/100)²+λ×実際の区分直線厚さの分散/(1 mm)²。分散は一様dr/R積分で、面積重み・平均厚さ・勾配の大きさへの罰則はありません。勾配≤1e-10 T/m、中心磁場下限なし、非正または丸め誤差程度のゼロ厚さはrun全体を停止します。</p>',picture(images[0]),
      '<p>N40は既存入力から読み取った反跳比透磁率1.05、保磁力969969 A/m、等価Br=1.279843943536132 T、+z磁化を維持しました。計算はSI単位です。鋼材は公表点を変更しない単調PCHIP H(B)と一貫した接線を使います。軸r=0は正則な定式化でBr=0とし、近軸点も確認しました。</p>',
      '<h2>同じD50/T3/H18 ROIでの比較</h2>',table(compact),
      f'<p>主材料のRMS低減率は平坦から{im["RMS_reduction_from_flat_percent"]:.6f}%、前回D45形状をD50/H18で再評価した値から{im["RMS_reduction_from_previous_D45_on_D50_percent"]:.6f}%です。総目的値の低減率はそれぞれ{im["total_objective_reduction_from_flat_percent"]:.6f}%、{im["total_objective_reduction_from_previous_D45_on_D50_percent"]:.6f}%です。以前のD45/H20 ROIのRMSを新条件の改善基準にはしていません。</p>',picture(images[1]),
      f'<p>材料感度：Ma2015では今回形状が{sens["optimized"]["rms_ppm"]:.6f} ppm、前回D45形状が{sens["previous_D45"]["rms_ppm"]:.6f} ppmで、差は{sensitivity_delta:+.6f} ppmです。主材料だけで最適化した形状であり、別のB-H曲線に対する改善や頑健性を保証しません。この材料差は数値離散化の誤差と分けて扱います。</p>',
      '<h2>形状・境界・全指標</h2>',table(rows),'<p>係数番号は0始まりです。active_bound_countは係数上下限への到達数。外周厚8 mmと背面は固定し、実際の48区分直線形状全体で肉厚を確認しています。</p>',
      '<h2>B-H表の適用範囲</h2>',table(steel_rows),'<p>鋼材三角形の各7内点での統計です。角部の最大サンプル値はメッシュ依存で、厳密な最大値ではありません。上端超過率はサンプル個数の割合で、体積率ではありません。表の上端を超える局所領域は、元から使っているC1連続の真空接線への外挿則で扱い、表の点は変更していません。ROI残差の収束とは別の診断値です。公表曲線は<a href="https://www.mdpi.com/1424-8220/24/11/3689">Sensors2024・表2</a>と<a href="https://www.extrica.com/article/16015/pdf">Ma2015・表3</a>を保持しています。</p>',
      '<h2>磁場成分・残差・差分</h2>',
      f'<p>3形状×2材料を同じ参照メッシュh=.25、次数{p}、有限空気領域L={L:g} m、192×192点の物理評価点と体積重みで比較しました。ROI内のメッシュ変位は厳密にゼロです。各候補自身のH18の中心磁場で残差をppm正規化します。Br/Bz/|B|と符号付き残差の差は新D50形状−前回D45形状です。</p>',picture(images[2]),picture(images[3]),picture(images[4]),table(fielddiff),
      '<h2>最適化の停止理由と時間</h2>',picture(images[5]),
      f'<p>停止理由：{html.escape(o["stop_reason"])}。合計{o["callback_iterations"]}反復。SLSQP ftol=1e-9、1段階120反復の上限に達した場合だけ同一条件・全段階の最良実行可能点から継続します。100 ppmでの早期停止はありません。探索メッシュ上の射影勾配無限大ノルムは{o["stationarity"]["projected_gradient_inf_per_mm"]:.9g}/mmです。制約付き局所解であり、大域最適や細密メッシュ上の停留性を保証しません。</p>',table(o['optimization_stages']),table(timings),
      '<p>Python 3.11.9 / NGSolve 6.2.2608の専用仮想環境を再利用しました。初回設定、初回前進解析、定常解析中央値、勾配確認、独立検証を分けて記録しています。初期準備時間は入力生成・複写・保全ハッシュ作成のみで、調査・記述時間は含みません。旧解析の元計算時間と今回の再サンプリング時間を区別しました。シム電源レビューを優先し、重い解析は逐次・1プロセス、NGSolve/BLAS各1スレッド、Windows低優先度で実行しています。他プロセスの設定は変更していません。</p>',
      '<h2>精度検証と保存場の再評価</h2>',
      '<p>平坦と前回D45形状は、保全ハッシュと物理形状・材料の一致を確認した独立物理メッシュ上の保存場を再利用しました。H20からH18への移動では中心正規化と軸プローブも再計算し、ROIの点・重み、線形回帰、RMSをすべて評価し直しています。変形参照場を旧ROIの外へ外挿していません。保存メッシュの元の細分化ROI寸法とHを記録し、新D50/H18細分化を持つ共通メッシュと照合しました。基準未達なら新しい独立メッシュで再解析し、空気領域倍増も再確認します。</p>',
      '<p>初期平坦形状の積分確認：</p>',table(s['initial_quadrature']['rows']),'<p>前回D45形状を新D50/H18で評価：</p>',table(s['initial_quadrature']['previous_D45_rows']),'<p>最終形状の探索メッシュ上の積分確認：</p>',table(next(v['rows'] for v in s['checks'] if v['kind']=='final_optimization_quadrature_vs_384')),picture(images[6]),table(convergence),
      '<p>h=.5→.25、次数4→5と必要な高次、非線形許容値1e-11→1e-13、ROI積分192→384を調べました。許容値の確認はMa2015も含む全3形状×2材料で、同一物理メッシュ上の比較です。旧物理メッシュは平坦L4.8 m、前回D45形状L9.6 m、新形状の初期精度試験はL9.6 mです。最終比較は全6ケースで同じメッシュ・次数・領域を使用します。判定はh/次数・領域倍増でRMS差0.01 ppm未満かつ残差分布差の体積重みRMS 0.02 ppm未満、共通対独立メッシュで0.02 ppm・0.05 ppm未満、非線形許容値でRMS差0.001 ppm未満、積分で0.01 ppm未満。中心磁場だけでは合格にしていません。下位次数での未達結果も保存しています。</p>',
      f'<p>最終有限空気領域L={L:g}→{2*L:g} mの倍増を3形状・両材料で確認しました。Kelvin境界との無条件な同等性は主張しません。探索中の領域L4.8 mは途中で変更していません。</p>',
      picture(images[8]),
      '<h3>採用した検証判定</h3>',j(s['checks']),'<h3>途中の未達を含む精度履歴</h3>',j(s['lower_order_checks_retained']),
      '<h2>随伴勾配と次段階</h2>',
      '<p>収束済み非線形残差の一貫した接線を用いる随伴法です。固定ROIの高さ線形傾向除去と候補自身の中心正規化も微分に含みます。初期平坦形状は中心差分、最終形状は自由係数方向の中心差分と境界から内側に向かう2次片側差分で検証しました。刻み0.002～0.0000625 mm、最小刻みの絶対誤差2e-7+1e-3×|微分値|未満、かつ誤差減少または1e-8未満の判定を維持しています。</p>',j(s['final_gradient_validation']),picture(images[7]),
      '<p>次段階は採用した細密メッシュでの随伴勾配と形状方向微分の検証です。非線形接線、メッシュ変形、固定ROI、中心正規化、実際の厚さ分散を保ち、滑らかな変形の微分と再メッシュのノイズを分けます。今回の細密解析は前進検証であり細密メッシュでの再最適化ではありません。Ma2015は別の公表曲線による感度例で、実材ロットの誤差範囲ではありません。</p>',
      '<p>82件の単体試験を通過。初回試験のSI変換に関する完全一致判定は、解析と同じH×0.001の式に揃えて修正しました。Windows優先度確認は64ビットAPIの型を明示し、解析開始前に低優先度16384を確認しました。両初回ログを保持しています。物理カーネル7ファイル、旧6プロジェクト、既存FEMM・ClassE・CADは変更していません。</p>',
      '<p>条件、全評価点CSV、Br/Bz/|B|、残差、形状、履歴、精度、時間、ソース、再現手順、メッシュ・解を保存しています。完全な二度目の実行は今回未実施で、再現コードは構文・保護条件を確認しました。Library登録は全図の実画素確認後に行い、確認済みIDを別の台帳に保存します。</p></body></html>']
    return ''.join(parts)
