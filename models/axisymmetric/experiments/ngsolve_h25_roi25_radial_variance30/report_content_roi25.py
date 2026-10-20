"""UTF-8 Japanese prose for the saved D25 numerical report."""
import html,json

def build_report(summary,rows,fielddiff,timings,convergence,image_names,picture,table):
    opt=summary['optimization']
    style='body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1360px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:7px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:14px 0}.note{background:#fff1cf;padding:14px}pre{white-space:pre-wrap}'
    parts=['<!doctype html><html lang="ja"><meta charset="utf-8"><title>H25・ROI D25・固定λ 再最適化</title><style>'+style+'</style><h1>H25・ROI D25：固定λによる再最適化</h1>',
        f'<p class="note">ROI直径だけを20→25 mmへ変更しました。λ={summary["fixed_lambda"]:.17g}を引き継ぎ、30%への再較正はしていません。初期値は直前のD20 ROI最適化で選択した実行可能形状です。比較する旧形状・新形状は、どちらも同じD25/T3/H25 ROIで再評価しました。異なるROIのRMSを改善率として比較していません。</p>',
        '<p>J_total=(高さ線形傾向除去後RMS_ppm/100)² + λ Var_dr(t)/(1 mm)²。実形状49節点・48直線区間の肉厚をdr/Rで一様積分します。面積重み、平均肉厚、勾配の大きさ・曲率の罰則はありません。背面z=-8、外周前面z=0、磁石z=-18～-8 mm、磁石と磁極の直径100 mm、係数±4.5 mmを維持しました。</p>',picture(image_names[0]),
        '<h2>同じD25 ROIでの精密比較</h2>',table(rows),picture(image_names[1]),
        f'<p>主材の同一ROI残差RMS低減率は{summary["same_ROI_primary_RMS_reduction_percent"]:.6f}%、同一λでの総目的値低減率は{summary["same_ROI_total_objective_reduction_percent"]:.6f}%です。平均肉厚も記録していますが、平均値を抑制する目的項はありません。主材Sensors2024で最適化し、Ma2015は同じ形状の感度評価です。</p>',
        '<h2>磁場と高さ線形除去後の残差</h2><p>全形状・両材質で一つの保存基準メッシュ（h=.25、次数4）を読み込み、形状変形を含む静磁場方程式を解きました。ROI変位はゼロで、同じ192×192物理評価点と体積重みを使用します。各形状の中心磁場でppm正規化しています。差分図は各々の中心正規化後の残差の差です。</p>',picture(image_names[2]),picture(image_names[3]),table(fielddiff),
        '<h2>最適化履歴と時間</h2><p>SLSQP、総目的値のftol=1e-9、各実行の上限120反復です。初回は反復上限に達したため、履歴を保全して最良形状から追加実行しました。物理条件・λ・収束許容値は変更していません。100 ppm到達による早期停止はありません。全実行を通じて総目的値が最小の実行可能候補を選択します。ゼロ・丸め誤差程度のゼロ・負の肉厚はrun全体の失敗とし、クリップや罰則で継続しません。</p>',picture(image_names[4]),table(opt.get('optimization_stages',[])) if opt.get('optimization_stages') else '',table(timings),
        f'<p>停止理由：{html.escape(opt["stop_reason"])}。反復数：{opt["callback_iterations"]}。探索メッシュでの射影勾配の無限大ノルムは{opt["stationarity"]["projected_gradient_inf_per_mm"]:.8g}/mmです。初期形状に依存する局所制約付き解であり、大域最適性の保証はありません。</p>',
        '<p>初回設定、最初の前進解析、以後の前進解析時間を分けて記録しています。探索中の前進時間はh=1/次数3とウォームスタートの条件です。精密解析は下表に別記しました。既存NGSolve専用環境を再利用し、今回新しいインストールはしていません。精密メッシュでは選択形状の前進解析を検証しました。そのメッシュ上での再最適化や厳密な停留点証明は行っていません。</p>',
        '<h2>数値収束と全体磁場</h2>',picture(image_names[5]),picture(image_names[6]),
        '<p>独立した物理形状メッシュでh=1/次数3、h=.5/次数4、h=.25/次数4を照合し、非線形許容値1e-11→1e-13、空気領域L=4.8→9.6 m、ROI積分点数の収束を確認しました。中心磁場だけでなく残差RMSと残差分布の差を判定しています。有限空気領域をKelvin境界と無条件に同等とは扱いません。全体磁場図は独立した物理メッシュの解で描いています。</p>',table(convergence),'<pre>'+html.escape(json.dumps(summary['checks'],indent=2))+'</pre>',
        '<p>鋼材の二つの公開入力は、実際の材料ロットや熱処理の保証値・不確かさの上下限ではありません。元のD20プロジェクト、FEMM、ClassE、CADは変更していません。条件・試験・元データ保全の監査はverification/final_checks.jsonに保存しました。</p></html>']
    return ''.join(parts)
