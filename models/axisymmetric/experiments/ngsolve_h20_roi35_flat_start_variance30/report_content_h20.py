import html,json
def build_report(summary,rows,fielddiff,timings,convergence,images,picture,table):
    o=summary['optimization'];c=summary['conditions'];im=summary['improvement']
    style='body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1400px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:7px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:14px 0}.note{background:#fff1cf;padding:14px}pre{white-space:pre-wrap}'
    compact=[{k:r[k] for k in ['case','material','rms_ppm','center_T','gradient_T_m','J_B','J_regularization','J_total']} for r in rows]
    parts=['<!doctype html><html lang="ja"><meta charset="utf-8"><title>D35・H20 平坦開始最適化</title><style>'+style+'</style><h1>D35・H20：平坦開始の形状最適化</h1>',
      f'<p class="note">ROI D35/T3 mm、中心H20 mmを初期平坦前面z=0から測ります。全10係数ゼロ・厚さ8 mmから開始し、既存の正則化係数λ={summary["fixed_lambda"]:.17g}を固定しました。平坦形状の分散ゼロから再較正していません。</p>',
      '<p>磁石・磁極D100 mm、磁石厚10 mm（z=-18〜-8）、固定背面z=-8、外周前面z=0、係数範囲±4.5 mmを維持しました。主材料はSensors2024の45# steel、Ma2015は同じ形状の材料感度です。「正則化30%」は既存較正に由来する固定λの条件名で、各候補の正則化比率を30%に調整する意味ではありません。</p>',
      '<p>総目的値は J=(RMS_ppm/100)²+λ Var_dr(t)/(1 mm)²。|B|の高さ線形成分を除去し、候補自身の中心磁場でppm正規化します。厚さ分散は実形状49節点・48直線区間を半径方向dr/Rで積分し、面積重み・平均厚さ・傾きの大きさ・曲率の罰則は加えていません。減少方向の勾配制約、中心磁場下限なし、ゼロ・丸め誤差相当のゼロ・負厚さでrun全体を失敗とする規則を維持しました。</p>',picture(images[0]),
      '<h2>同一D35/T3/H20 ROI・共通細密メッシュでの結果</h2>',table(compact),
      f'<p>主材料のRMS低減率は{im["RMS_reduction_percent"]:.6f}%、総目的値低減率は{im["total_objective_reduction_percent"]:.6f}%です。以前のH25/H40結果とはROIが異なるため、H25のRMSを改善率の基準にしていません。</p>',picture(images[1]),
      '<h2>厚さ統計・制約・全指標</h2>',table(rows),'<p>係数番号は0始まりです。外周厚さ8 mmと背面位置は固定条件です。active_bound_countと上下限indicesは係数の制約、gradient_constraint_activeとthickness_constraint_activeは物理制約の張り付きを示します。</p>',
      '<h2>磁場と線形除去残差</h2><p>2形状・2材料で完全に同じ保存済み参照メッシュ（h=.25・次数5）と192×192の物理評価点・体積重みを使いました。ROIのメッシュ変位はゼロです。全体比較と最適形状の残差詳細を分けて示します。</p>',picture(images[2]),picture(images[3]),picture(images[4]),table(fielddiff),
      '<h2>最適化履歴と時間</h2>',picture(images[5]),f'<p>停止理由：{html.escape(o["stop_reason"])}。合計{o["callback_iterations"]}反復。SLSQP、総目的値ftol=1e-9、1段階最大120反復。反復上限時のみ同条件で継続し、全段階を保存しました。100 ppm到達のみで早期停止していません。探索メッシュ上の射影勾配∞ノルムは{o["stationarity"]["projected_gradient_inf_per_mm"]:.9g}/mmです。</p>',
      table(o['optimization_stages']),table(timings),'<p>各解析の壁時計時間には、並行した独立検証とのCPU競合が含まれます。専有実行の性能測定ではなく、今回観測した実行時間です。</p>','<p>時間表は総時間・その内訳・代表値が混在するため加算しません。平坦形状の独立検証を最適化と並行した場合は、その重複を明記しています。実行開始から検証完了までの実経過時間も別に記録します。前進解析の初回・定常中央値は探索用h=1・次数3の値です。既存Python 3.11.9 / NGSolve 6.2.2608の専用環境を再利用しています。initial_project_preparation_measuredは計測した初回の入力生成・ファイル複製・保全記録処理のみで、手作業での準備や検討時間を含む総設定時間ではありません。検証の各解析時間は以下に示します。</p>',
      '<h2>拡大ROIの求積と数値収束</h2>','<p>初期平坦形状の求積確認:</p>',table(summary['initial_quadrature']['rows']),'<p>最終形状・探索メッシュの求積確認:</p>',table(summary['checks'][-1]['rows']) if summary['checks'][-1].get('kind')=='final_optimization_quadrature_vs_384' else '',picture(images[6]),table(convergence),
      '<p>独立した物理メッシュの粗・中間・細密解、非線形許容値1e-11→1e-13、空気領域L=4.8→9.6 m、ROI求積24・48・96・192・384を比較し、最終共通解と独立解で192→384のRMS差0.01 ppm未満を確認します。探索も96以上を使い、最終形状で探索点数と384の差を再確認します。中間→細密のRMS差0.01 ppm未満、残差分布差0.02 ppm未満を基本基準とします。未達がある場合は元の判定を保持し、同一空間メッシュで次数を追加し、必要ならさらに上の次数を現在の比較次数と直前の次数の両方に照合します。全2形状・2材料で必要となった共通次数に統一し、元の未達値も保持します。境界または非線形許容値の中間メッシュ検証が未達の場合は、最終の細密条件でも照合します。共通メッシュと独立細密解の基準はRMS差0.02 ppm未満・残差分布差0.05 ppm未満です。</p>',
      f'<p>最終の共通比較空気領域は L={summary["final_air_L_m"]:g} m です。両形状・両材料それぞれで、この領域から2倍への拡大に対してRMS差0.01 ppm未満・残差分布差0.02 ppm未満を確認しています。次数とメッシュの走査はL=4.8 mで行い、最終領域で共通メッシュと独立メッシュを照合しています。最適化の探索条件L=4.8 mは変更していません。</p>',
      '<pre>'+html.escape(json.dumps(summary['checks'],indent=2))+'</pre>','<h3>保持した下位次数の判定</h3><pre>'+html.escape(json.dumps(summary.get('lower_order_checks_retained',[]),indent=2))+'</pre>',
      '<p>初期平坦形状で随伴勾配と中心差分を照合しました。最終形状では自由係数の中心差分と、係数範囲の内側へ向かう2次片側差分を使い、刻み0.002・0.001・0.0005・0.00025・0.000125・0.0000625 mmを比較します。最小刻みで絶対誤差2e-7+1e-3×|随伴値|未満、かつ粗い刻みから誤差が減少すること（または1e-8未満）を判定します。粗い刻みの未達は打切り誤差の証拠として保持し、随伴式・非線形許容値・判定閾値は変更していません。</p>',
      '<p>今回の最終形状では中心差分の刻み0.00025 mmが判定値をわずかに超えたため、その実測結果を保持し、0.000125・0.0000625 mmを追加しました。刻み半減による約4倍の誤差低減を追跡し、判定許容値は変更していません。</p>',
      '<pre>'+html.escape(json.dumps(summary['final_gradient_validation'],indent=2))+'</pre>',picture(images[7]),
      '<p>有限空気領域をKelvin境界と無条件に同等とは扱いません。細密メッシュは前進結果の検証であり、細密メッシュ上の再最適化や厳密な停留点・大域最適性の証明は実施していません。Ma2015は材料感度で、実材料ロットの保証値や不確かさの上下限ではありません。全体磁場図には独立物理メッシュ上の解を使用しました。</p>',
      '<p>既存H25/H40結果、FEMM、ClassE、CADは変更していません。解析コード、入力、条件、CSV、単体試験・検証記録、再現スクリプトを独立フォルダに保存しています。</p></html>']
    return ''.join(parts).replace('h=.25・次数5',f"h=.25・次数{summary['final_comparison_order']}")
