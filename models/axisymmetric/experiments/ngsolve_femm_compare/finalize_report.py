"""Assemble the Japanese report and a portable source/data bundle."""
from pathlib import Path
import base64,csv,hashlib,html,json,platform,subprocess,sys,time,zipfile,statistics
from datetime import datetime,timezone
from axisym import BASE
OUT=BASE/'deliverables'
study=json.loads((BASE/'study_summary.json').read_text());runs={x['tag']:x for x in study['runs'] if 'error' not in x}
comp=json.loads((OUT/'comparison.json').read_text());conv=json.loads((OUT/'convergence.json').read_text())
def table(rows,cols):
    return '<table><thead><tr>'+''.join('<th>'+html.escape(label)+'</th>' for key,label in cols)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[key]:.8g}' if isinstance(r[key],float) else str(r[key]))+'</td>' for key,label in cols)+'</tr>' for r in rows)+'</tbody></table>'
def image(name):return '<img src="data:image/png;base64,'+base64.b64encode((OUT/name).read_bytes()).decode()+'" alt="'+name+'">'
setup=float((BASE/'venv_setup_seconds.txt').read_text(encoding='utf-8-sig'))
pip_est=(BASE/'.venv/Lib/site-packages/matplotlib-3.11.2.dist-info/INSTALLER').stat().st_mtime-(BASE/'venv_setup_seconds.txt').stat().st_mtime
imports=[]
for _ in range(3):
    t=time.perf_counter();subprocess.run([sys.executable,'-c','import ngsolve,numpy,scipy'],check=True);imports.append(time.perf_counter()-t)
audit=json.loads((BASE/'inputs/audit.json').read_text());checks=[]
for entry in audit:
    source=Path(entry['source']);same=hashlib.sha256(source.read_bytes()).hexdigest()==entry['sha256'];item={'source':str(source),'matches_snapshot':same}
    if source.name=='final_validation.json' and 'D80_H40' in str(source):
        original=json.loads((BASE/'inputs'/entry['snapshot']).read_text());current=json.loads(source.read_text());item['used_initial_section_matches']=original['initial']==current['initial'];assert item['used_initial_section_matches']
    checks.append(item)
(OUT/'source_integrity.json').write_text(json.dumps(checks,indent=2))
meta={'generated_utc':datetime.now(timezone.utc).isoformat(),'host':platform.node(),'python':sys.version,'platform':platform.platform(),'venv_creation_measured_s':setup,'pip_install_estimated_from_file_timestamps_s':pip_est,'fresh_process_import_s':imports,'study_wall_s':study['wall_seconds'],'tests':(BASE/'test_results.txt').read_text(),'source_snapshot_integrity':checks}
(OUT/'environment_and_timing.json').write_text(json.dumps(meta,indent=2))
boundary=[];meshdelta=[]
for case in ['D80_H40_flat','D50_H25_best']:
    k=runs[f'{case}_kelvin_h0.25_p4']['metrics']['192'];f=runs[f'{case}_finite_L3.84_h0.25']['metrics']['192'];p=runs[f'{case}_finite_L3.84']['metrics']['192'];q=runs[f'{case}_finite_L7.68']['metrics']['192'];m=runs[f'{case}_kelvin_h0.5_p4']['metrics']['192']
    boundary.append({'case':case,'matched_center_mT':k['center_T']*1000,'finite_center_mT':f['center_T']*1000,'center_change_pct':(f['center_T']/k['center_T']-1)*100,'matched_ppm':k['rms_ppm'],'finite_ppm':f['rms_ppm'],'last_domain_ppm_change':q['rms_ppm']-p['rms_ppm'],'last_domain_center_ppm_change':(q['center_T']/p['center_T']-1)*1e6})
    meshdelta.append({'case':case,'matched_last_mesh_ppm_change':k['rms_ppm']-m['rms_ppm'],'matched_last_mesh_center_ppm_change':(k['center_T']/m['center_T']-1)*1e6,'finite_last_mesh_ppm_change':f['rms_ppm']-p['rms_ppm']})
(OUT/'boundary_summary.json').write_text(json.dumps(boundary,indent=2))
(OUT/'mesh_summary.json').write_text(json.dumps(meshdelta,indent=2))
parts=['<!doctype html><html lang="ja"><meta charset="utf-8"><title>NGSolve / FEMM 前進解析比較</title><style>body{font-family:Meiryo,Arial,sans-serif;max-width:1250px;margin:40px auto;padding:0 25px;color:#182b3a;line-height:1.75}h1,h2{color:#113e5d}table{border-collapse:collapse;font-size:13px;width:100%;margin:18px 0}td,th{border:1px solid #c6d2dc;padding:8px;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#e7eff5}img{width:100%;margin:15px 0}code,pre{background:#edf2f6;padding:4px;white-space:pre-wrap}.notice{border-left:5px solid #b36b1b;padding:14px;background:#fff6e7}a{color:#166181}</style><body>',
 '<h1>NGSolve / FEMM 前進解析比較</h1><p>'+html.escape(meta['generated_utc'])+' · Deer · NGSolve 6.2.2608</p>',
 '<p class="notice">導入、軸対称非線形前進解析、2形状の保存済み FEMM 解との比較を実施。中心磁場だけで合格とは判定しない。現行 FEMM と同一の外部領域モデルでは中心磁場は近いが、ppm 残差には差が残る。広い通常空気領域と現行の Kelvin 配置は同じ解に収束しない。本格的な最適化は開始していない。</p>',
 '<h2>1. 比較条件と由来</h2><p>D80/H40 は直径80 mm・磁石厚10 mm・平坦磁極厚5 mm、ROI 中心 z=40 mm。D50/H25 は保存済み H25 最適形状と直径50 mmを一組として維持した。両者とも磁極背面 z=-5 mm、磁石 z=-15〜-5 mm、ROI D10/T3 の回転楕円体。H25 の49点の直線区分をそのまま再現し、滑らかな別形状への置換はしていない。</p>',
 '<p>元データ: C:\\Users\\shiro\\Documents\\Codex\\2026-10-12\\task\\FemmOpt_one_sided。24ファイルの読み取りスナップショットを SHA-256 付きで保存。D80 は初期解析の保存済み解・評価CSV、H25 は verification_mesh_x0.25 の保存済み評価CSVを使用。FEMM の COM 接続、新規解析、既存プロセス操作は行っていない。ClassE にも変更を加えていない。指定範囲の AGENTS.md / .agents/skills とローカル Codex メモリーを調べ、該当する追加指示はなかった（グローバル AGENTS.md は空）。</p>',
 '<p>終了時の再ハッシュでは23/24ファイルが一致。別タスク側の D80 final_validation.json は作業中に更新されたが、この比較で使う initial 部分は同一で、初期 FEMM モデル・評価CSVと実装コードは一致した。比較計算は最初に固定したスナップショットだけで実施している。詳細は source_integrity.json。</p>',
 image('geometry_and_material.png'),
 '<h2>2. 物理・評価モデル</h2><p>SI 単位。Aφ=r u と置き、Br=-r ∂u/∂z、Bz=2u+r ∂u/∂r。軸上 Br=0、Bz=2u の正則な極限を直接評価する。H1 高次要素で、2πr H(B)·δB の弱形式を解く。実装内では全体を μ0/(2π) 倍して数値スケールを調整しており、定常解は変わらない。</p>',
 '<p>N40: μr=1.05、Hc=969969 A/m、磁化方向 +z（FEMM の90°）、Br=μ0 μr Hc=1.279843943536132 T。鋼は保存 FEMM ファイルの29点 H(B)、自然端条件の3次補間と終端接線による線形外挿。FEMM 公開ソースの傾き方程式・単調性検査と照合し、この表では追加平滑化が不要であることを試験した。Newton 接線は同じ非線形式の自動微分。|B| の材料評価には 10^-12 T の正則化を使うが、目的関数分母に磁場下限や epsilon を追加しない。</p>',
 '<p>評価点は FEMM のCSVと同じ物理座標。t と q の Gauss–Legendre 積分で r=5√((1-t²)q) mm、z=H+1.5t mm、w=π·5²·1.5·(1-t²)wt wq mm³。重みの和は50π mm³。24×24が元の最適化評価、96×96と192×192も比較した。|B| の重み付き一次回帰 b+g(z-H) を引き、P=10^6 RMS/C、C=|B(0,H)|。元の最適化目的 J=(P/100)^2、λ=0、g≤0（符号判定の数値許容 10^-10 T/m）、肉厚下限0、磁場下限なし。前進比較で制約や罰則を追加していない。</p>',
 '<h2>3. 同一境界モデルでの比較</h2><p>以下は192×192点。差分は NGSolve−FEMM。FEMM の平滑化付き場と、NGSolve の要素内高次場を同じ座標で評価した。残差分布は各解の中心場でそれぞれ正規化した後の差である。</p>',
 '<p class="notice">残差 RMS のスカラー値の差（D80:約14.9 ppm、H25:約4.69 ppm）よりも、残差分布そのものの差の RMS（D80:132.8 ppm、H25:47.7 ppm）が大きい。保存 FEMM 場に見える細かな空間変動も差に含まれる。中心磁場や一つのRMS値だけの一致を、ppm単位の場の一致と解釈しない。</p>',
 table(comp,[('case','条件'),('femm_mesh_factor','FEMM mesh factor'),('femm_center_mT','FEMM C (mT)'),('ng_center_mT','NG C (mT)'),('center_delta_ppm','ΔC/C (ppm)'),('femm_gradient_T_m','FEMM g (T/m)'),('ng_gradient_T_m','NG g (T/m)'),('femm_rms_ppm','FEMM P (ppm)'),('ng_rms_ppm','NG P (ppm)')]),
 table(comp,[('case','条件'),('Br_T_delta_rms_uT','RMS ΔBr (μT)'),('Bz_T_delta_rms_uT','RMS ΔBz (μT)'),('Bmag_T_delta_rms_uT','RMS Δ|B| (μT)'),('residual_delta_rms_ppm','RMS Δ残差 (ppm)')]),
 image('D80_H40_flat_differences.png'),image('D50_H25_best_differences.png'),
 '<p>H25 の FEMM 保存値は mesh factor 1.0→0.5→0.25 で296.385→259.651→244.040 ppm。FEMM基準自体の収束は十分に確定していない。D80 平坦形状は既存の baseline 評価のみなので、同形状の FEMM メッシュ細分化が残課題。新規FEMMセッションは起動していない。NGSolveとの差をどちらか一方の誤差と断定しない。</p>',
 '<h2>4. 境界と収束</h2><p>比較用境界は現行 FEMM の同心半円配置を直接再現した。D80: Ri=96 mm, Ro=192 mm、H25: Ri=60 mm, Ro=120 mm。外部領域の reluctivity は ((r²+z²)Ri/Ro³)/μ0、外側 Aφ=0。これは FEMM の公開ソースの変換係数と保存ファイルの配置に合わせたモデルであり、独立な理想開放境界の証明ではない。</p>',
 '<p>別系列では通常空気 μr=1 の矩形領域 r∈[0,L], z∈[-L,L]、外側 u=0 を使い、L=0.24,0.48,0.96,1.92,3.84,7.68 mへ拡大した。有限境界誤差が減る一方、現行 Kelvin 配置との約8〜9%の中心場差は残る。これは今回の独立計算から得た境界依存性であり、FEMM 一般の Kelvin 法が誤っているという主張ではない。</p>',
 table(boundary,[('case','条件'),('matched_center_mT','同一境界 C(mT)'),('finite_center_mT','有限L3.84 C(mT)'),('center_change_pct','C変化 (%)'),('matched_ppm','同一境界 P'),('finite_ppm','有限L3.84 P'),('last_domain_ppm_change','L3.84→7.68 ΔP'),('last_domain_center_ppm_change','同 ΔC/C(ppm)')]),
 table(meshdelta,[('case','条件'),('matched_last_mesh_ppm_change','同一境界 h0.5→0.25 ΔP'),('matched_last_mesh_center_ppm_change','同 ΔC/C(ppm)'),('finite_last_mesh_ppm_change','有限領域 h0.5→0.25 ΔP')]),
 image('convergence_and_boundary.png'),
 '<p>次数2/3/4、メッシュ倍率1/0.5/0.25、相対非線形残差許容値10^-5/10^-7/10^-10/10^-12を比較。ROI積分点数も24/96/192で比較した。詳細は convergence.csv。最細NGSolve解の次の一段の変化は収束の観測値であり、厳密な誤差上界ではない。境界の選択とFEMM基準の細分化を解決するまで、ppm精度のソルバ互換性を承認しない。</p>',
 '<h2>5. 試験と所要時間</h2><pre>'+html.escape(meta['tests'])+'</pre><p>5試験: 保存点・重み・目的関数の再計算と磁場スケール不変性、FEMM B–H傾き方程式と接線、軸正則性と形状体積、組立非線形ヤコビアンの差分、μr=1 円柱磁石の解析解。解析解比較は初回 L1.92 mで最大60 ppmの境界誤差が見えたため、L3.84 mへ拡大して40 ppm以内を確認した。物理モデルをこの試験用の線形モデルに置換したわけではない。</p>',
 f'<p>仮想環境作成: {setup:.2f} s（計測）。初回依存導入: 約{pip_est:.1f} s（開始直前ファイルと最終インストールメタデータ時刻の差による推定、厳密なストップウォッチ計測ではない）。別プロセス起動と import: {statistics.median(imports):.2f} s 中央値。解析系列総時間: {study["wall_seconds"]:.1f} s。以下の定常解析時間は import を除き、メッシュ・非線形解・評価を含む。各内訳は result.json に保存。</p>',
 table([r for r in conv if '_kelvin_h' in r['tag']],[('case','条件'),('h_factor','h倍率'),('order','次数'),('dofs','自由度'),('iterations','Newton反復'),('nonlinear_s','非線形解(s)'),('wall_s','解析合計(s)')]),
 '<p>NGSolve は1プロセス・1スレッド・Windows Below Normal 優先度で実行。FEMM H25 の既存最細解は約1224 sだが、メッシュ・次数・誤差水準が異なるため速度倍率の比較とはしない。初回の調査・実装・デバッグの人間向け作業時間は上の解析時間に含めない。</p>',
 '<h2>6. 再現</h2><pre>cd C:\\dev\\ngsolve_femm_compare\npy -3.11 -m venv .venv\n.\\.venv\\Scripts\\python.exe -m pip install --index-url https://pypi.org/simple -r requirements-lock.txt\n.\\.venv\\Scripts\\python.exe -m pytest test_axisym.py -q\n.\\.venv\\Scripts\\python.exe axisym.py --case D80_H40_flat --boundary femm_kelvin --h 0.5 --order 4 --tol 1e-10\n.\\.venv\\Scripts\\python.exe run_study.py\n.\\.venv\\Scripts\\python.exe extend_domain.py\n.\\.venv\\Scripts\\python.exe make_report.py</pre><p>run_study.py は同名 result.json があれば再使用する。再解析したい場合は既存結果を別名で保存し、axisym.py の --tag に新しい名前を指定する。材料・形状・参照CSVは inputs 以下に同梱済みで、元FEMM環境への接続は不要。finalize_report.py の元ファイル再ハッシュは Deer での監査用であり、別機では元パスが存在しない場合に実行しない。</p>',
 '<h2>7. 残課題と次段階</h2><ol><li>現行の外部領域配置と開放境界の差を設計上どう扱うか決める。今回は勝手に変更していない。</li><li>D80平坦形状のFEMM細分化、H25の追加細分化または別の独立基準で、場の分布とppmの誤差を確定する。</li><li>収束した非線形接線の随伴、固定ROI、中心正規化の微分、メッシュ変形のTaylor試験を実施する。具体計画は ADJOINT_PLAN.md。本格最適化はその後。</li></ol>',
 '<p>作業終盤に届いた D80/H40 更新: FEMM探索は時間上限で終了し、最良 eval_000153 は baseline 588.0808 ppm、ROI・材料×0.25／内側空気×0.4 の検証解は587.1320 ppm、中心35.17555 mT、勾配−0.9998778 T/m。100 ppm達成や探索収束とは扱わない。この新しい最良形状について今回NGSolveを追加計算してはいない。H25の比較を維持し、D80最良形状は次回比較の候補とする。確認した数値と出典ハッシュは latest_D80_status.json。</p>',
 '<h2>参照資料</h2><ul><li><a href="https://ngsolve.org/installation.html">NGSolve 公式導入文書</a></li><li><a href="https://docu.ngsolve.org/latest/i-tutorials/unit-2.4-Maxwell/Maxwell.html">NGSolve Maxwell 公式チュートリアル</a></li><li><a href="https://docu.ngsolve.org/latest/i-tutorials/unit-7-optimization/03b_Shape_Derivative_Laplace_FullyAuto.html">NGSolve 自動形状微分の公式例</a></li><li><a href="https://raw.githubusercontent.com/cenit/FEMM/master/fkn/matprop.cpp">FEMM 公開ソースミラー: matprop.cpp</a>、<a href="https://raw.githubusercontent.com/cenit/FEMM/master/fkn/prob3big.cpp">prob3big.cpp</a>（インストール済み実行バイナリとソースの同一ビルド証明までは未実施。保存材料・実計算の一致で照合。）</li></ul></body></html>'
]
(OUT/'NGSolve_FEMM_report.html').write_text('\n'.join(parts),encoding='utf-8')
bundle=OUT/'NGSolve_FEMM_reproducible_bundle.zip'
selected=['axisym.py','run_study.py','extend_domain.py','snapshot_inputs.py','make_report.py','finalize_report.py','test_axisym.py','requirements.txt','requirements-lock.txt','ADJOINT_PLAN.md','study_summary.json','test_results.txt','venv_setup_seconds.txt']
with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
    for name in selected:z.write(BASE/name,name)
    for directory in ['inputs','source_reference']:
        for p in (BASE/directory).rglob('*'):
            if p.is_file():z.write(p,p.relative_to(BASE))
    for tag in runs:
        for p in (BASE/'results'/tag).glob('*'):
            if p.name in ['result.json','field_24.npz','field_96.npz','field_192.npz']:z.write(p,p.relative_to(BASE))
    for p in OUT.iterdir():
        if p.is_file() and p!=bundle:z.write(p,p.relative_to(BASE))
print(json.dumps({'report':str(OUT/'NGSolve_FEMM_report.html'),'bundle':str(bundle),'bundle_bytes':bundle.stat().st_size,'boundary':boundary,'mesh':meshdelta,'source_hash_matches':sum(x['matches_snapshot'] for x in checks),'source_count':len(checks)},indent=2))
