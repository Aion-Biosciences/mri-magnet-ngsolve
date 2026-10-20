"""Japanese text for the D20 flat-start comparison report."""
import html,json
def build_report(summary,rows,fielddiff,timings,convergence,images,picture,table):
    opt=summary['optimization'];dep=summary['initial_dependence']
    style='body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1400px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:7px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:14px 0}.note{background:#fff1cf;padding:14px}pre{white-space:pre-wrap}'
    parts=['<!doctype html><html lang="ja"><meta charset="utf-8"><title>D20・固定λ・平坦開始と初期値依存</title><style>'+style+'</style><h1>D20・固定λ：平坦開始と初期値依存の検証</h1>',
        f'<p class="note">全10係数が厳密にゼロ、前面z=0、肉厚8 mmの平坦形状から再最適化しました。λ={summary["fixed_lambda"]:.17g}を固定し、初期肉厚分散ゼロからの再較正はしていません。平坦初期形状、以前のD20結果（D10最適解から開始）、今回の平坦開始結果を、同じD20/T3/H25 ROIで比較します。</p>',
        '<p>磁石・磁極D100、背面z=-8、外周前面z=0、磁石z=-18～-8 mm、係数±4.5 mmを継承しました。目的はJ_total=(高さ線形傾向除去後RMS_ppm/100)² + λ Var_dr(t)/(1 mm)²です。実形状49節点・48直線区間の肉厚をdr/Rで一様積分し、面積重みは使いません。平均肉厚、勾配の大きさ、曲率への罰則はありません。</p>',picture(images[0]),
        '<h2>同じD20 ROI・共通精密メッシュでの比較</h2>',table(rows),picture(images[1]),
        f'<p>平坦初期形状に対する主材RMS低減率は{dep["flat_to_new_RMS_reduction_percent"]:.6f}%、総目的値低減率は{dep["flat_to_new_total_reduction_percent"]:.6f}%です。以前のD20結果に対する今回のRMS変化は{dep["previous_to_new_RMS_change_ppm"]:+.9f} ppm、総目的値変化は{dep["previous_to_new_total_objective_change"]:+.12g}です。正の変化は増加、負の変化は低下を意味します。RMSだけで最適解を選択していません。</p>',
        f'<p>以前のD20結果との実形状前面の最大差は{dep["actual_profile_max_abs_difference_mm"]:.9g} mm、半径方向一様重みの形状差RMSは{dep["actual_profile_uniform_radial_RMS_difference_mm"]:.9g} mmです。係数差の最大値は{dep["coefficient_delta_inf_mm"]:.9g} mmです。二つの初期値からの局所探索の比較であり、大域最適性の証明ではありません。</p>',
        '<p>係数上下限への張り付きはactive_bound_count、lower_bound_indices、upper_bound_indicesに記録しました。係数番号は0始まりです。外周肉厚8 mmと背面位置は設計上の固定条件です。勾配・最小肉厚制約の活性も別に記録しています。</p>',
        '<h2>磁場と残差分布</h2><p>全形状・両材質で同一の保存基準メッシュh=.25/次数4を使用し、192×192の同一物理評価点と体積重みで評価します。ROI変位はゼロで、各形状の中心磁場でppm正規化しています。まず平坦形状を含む共通色範囲を示し、その後に最適化結果同士を拡大比較します。</p>',picture(images[2]),picture(images[3]),picture(images[4]),table(fielddiff),
        '<h2>最適化履歴・停止理由・時間</h2><p>SLSQP、総目的値のftol=1e-9、各実行の上限120反復です。反復上限だけが原因で収束しなかった場合は、その履歴を保全し、最良形状から同一条件で追加実行します。100 ppm到達では早期停止しません。ゼロ・丸め誤差程度のゼロ・負の肉厚を評価した場合はrun全体を失敗とし、クリップや罰則で継続しません。</p>',picture(images[5]),
        f'<p>最終停止理由：{html.escape(opt["stop_reason"])}。合計反復数：{opt["callback_iterations"]}。探索メッシュでの射影勾配の無限大ノルムは{opt["stationarity"]["projected_gradient_inf_per_mm"]:.9g}/mmです。</p>',
        table(opt['optimization_stages']) if opt.get('optimization_stages') else '',table(timings),
        '<p>探索中の前進解析時間はh=1/次数3とウォームスタートの条件です。精密解析の時間は下表に別記しました。旧D20から再利用した解のoriginal_solve_wall_sは過去の計算時間であり、今回の計算時間に加算していません。既存NGSolve専用環境を再利用しました。</p>',
        '<h2>数値検証と全体磁場</h2>',picture(images[6]),picture(images[7]),
        '<p>平坦形状と今回の結果について、独立した物理メッシュで主材h=1/次数3・h=.5/次数4・h=.25/次数4、感度材h=.5/次数4・h=.25/次数4、非線形許容値1e-11→1e-13、空気領域L=4.8→9.6 mを確認しました。旧D20解は元の検証済み解をバイト同一で複製し、条件・係数・評価点・共通メッシュ署名の一致を検証して再利用しました。共通メッシュでの旧D20二材質の解も同様です。</p>',
        '<p>中心磁場だけでなく残差RMSと残差分布の差で判定しています。有限空気領域をKelvin境界と無条件に同等とは扱いません。全体磁場図は独立した物理形状メッシュの解で描いています。</p>',table(convergence),'<pre>'+html.escape(json.dumps(summary['checks'],indent=2))+'</pre>',
        '<p>精密メッシュでは前進解析を検証しました。そのメッシュ上での再最適化や厳密な停留点証明は行っていません。主材Sensors2024で最適化し、Ma2015は同じ形状の材料感度です。二つの公開鋼材入力は実材料ロットの保証値や不確かさの上下限ではありません。旧D20・D25の結果、FEMM、ClassE、CADは変更していません。</p></html>']
    note = '<p>「正則化30%」は既存の較正から引き継いだ固定係数の条件名です。今回の各形状で正則化項の割合を30%へ合わせ直すものではありません。時間表には総時間・内訳・代表値が含まれるため、各行を加算しないでください。</p>'
    additional = ''
    if summary.get('additional_order_checks'):
        additional = '<h2>平坦形状の追加次数検証</h2><p>平坦形状の中間→細密メッシュの変化が当初の判定基準を超えたため、その未達記録を保存し、細密メッシュの空間分割を完全に維持して次数4→5の解析を追加しました。RMS差0.01 ppm未満・残差分布の重み付きRMS差0.02 ppm未満という基準は変更していません。共通比較は全形状とも次数4の同一メッシュ解です。</p>'+table(summary['additional_order_checks'])
    resolution = dep.get('objective_comparison_resolution')
    if resolution:
        conclusion = f'<p class="note">以前のD20解と今回の解の総目的値差の絶対値は{resolution["absolute_total_objective_gap"]:.9g}です。両形状の中間→細密メッシュで観測した目的値変化の絶対値の和は{resolution["sum_observed_mesh_J_B_changes"]:.9g}です。'
        if resolution['gap_below_observed_mesh_changes']:
            conclusion += '目的値差はこの観測幅より小さく、試した数値解像度では両解の優劣を断定できません。平坦開始でも実用上ほぼ同等の目的値へ到達しましたが、形状は完全一致ではありません。'
        conclusion += 'この比較幅は厳密な誤差上限や大域最適性の証明ではありません。</p>'
        note += conclusion
    return ''.join(parts).replace('</h1>', '</h1>'+note, 1).replace('</html>', additional+'</html>')
