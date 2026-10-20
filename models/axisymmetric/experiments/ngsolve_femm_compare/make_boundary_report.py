"""Boundary audit and independent-solver diagnostics. Figures use actual field arrays."""
from pathlib import Path
import json,hashlib,re,csv,base64,html,zipfile
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
import axisym as a
B=a.BASE;D=B/'diagnosis';O=B/'deliverables'
plt.rcParams.update({'font.size':10,'axes.grid':True,'grid.alpha':.22,'figure.facecolor':'white'})
rows=[]
for p in sorted(D.glob('*/result.json')):
    v=json.loads(p.read_text());v['folder']=p.parent.name;rows.append(v)
by={r['folder']:r for r in rows}
def field(tag):return dict(np.load(D/tag/'field.npz'))
ngtag='D80_H40_flat_finite_L3.84_h0.25';ng=json.loads((B/'results'/ngtag/'result.json').read_text());nf=dict(np.load(B/'results'/ngtag/'field_192.npz'))
w=nf['weight_mm3'];w=w/w.sum();summaries=[]
for r in rows:
    if 'metrics' not in r:continue
    f=field(r['folder']);m=r['metrics'];row={'tag':r['folder'],'center_mT':m['center_T']*1000,'gradient_T_m':m['gradient_T_m'],'rms_ppm':m['rms_ppm'],'wall_s':r.get('wall_s',0)}
    if r.get('mode')=='steel' and r.get('H_mm')==40:
        ref=nf;rm=ng['metrics']['192']
    elif r.get('mode')=='disk' or r['folder'].startswith('ng_disk'):
        ref=field('analytic_disk');rm=by['analytic_disk']['metrics']
    else:summaries.append(row);continue
    row['reference']='NGSolve nonlinear finite L3.84 h.25 p4' if r.get('mode')=='steel' else 'analytic cylinder'
    row['center_error_ppm']=(m['center_T']/rm['center_T']-1)*1e6
    row['rms_difference_ppm']=m['rms_ppm']-rm['rms_ppm']
    row['residual_difference_rms_ppm']=float(np.sqrt(w@((f['residual_ppm']-ref['residual_ppm'])**2)))
    for k in ['Br_T','Bz_T']:
        delta=f[k]-ref[k];row[k+'_rms_uT']=float(np.sqrt(w@delta**2)*1e6);row[k+'_max_uT']=float(np.max(abs(delta))*1e6)
    delta=np.hypot(f['Br_T'],f['Bz_T'])-np.hypot(ref['Br_T'],ref['Bz_T']);row['Bmag_rms_uT']=float(np.sqrt(w@delta**2)*1e6)
    summaries.append(row)
(O/'boundary_diagnosis_summary.json').write_text(json.dumps(summaries,indent=2))
keys=list(dict.fromkeys(k for row in summaries for k in row))
with (O/'boundary_diagnosis_summary.csv').open('w',newline='') as f:wr=csv.DictWriter(f,keys);wr.writeheader();wr.writerows(summaries)
# Precisely audit the retained native model and installed implementation.
path=B/'inputs/D80_H40_flat/initial_model.fem';txt=path.read_text();ext={k:float(re.search(r'\['+k+r'\]\s*=\s*(\S+)',txt)[1]) for k in ['extRi','extRo','extZo']}
audit={'native_model':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'external_parameters_mm':ext,'outer_bc':'A_zero; BdryType=0; all prescribed coefficients zero','inner_arc':'shared continuous interface, no boundary property','boundary_property_count':int(re.search(r'\[BdryProps\]\s*=\s*(\d+)',txt)[1]),'periodic_bc_present':False,'block_labels':txt.split('[NumBlockLabels]')[1].strip(),'mu_relative_at_inner_radius':ext['extRo']**3/ext['extRi']**3,'mu_relative_at_outer_radius':ext['extRo']/ext['extRi'],'ngsolve_replica':'nu=(r^2+z^2)*Ri/(mu0*Ro^3); exact pointwise coefficient; FEMM evaluates element centroid','manual_evidence_pages':[33,34,158,159],'manual_sha256':hashlib.sha256(Path(r'C:\femm42\bin\manual.pdf').read_bytes()).hexdigest(),'installed_init_lua_sha256':hashlib.sha256(Path(r'C:\femm42\bin\init.lua').read_bytes()).hexdigest(),'installed_femm_exe_sha256':hashlib.sha256(Path(r'C:\femm42\bin\femm.exe').read_bytes()).hexdigest()}
(O/'external_boundary_audit.json').write_text(json.dumps(audit,indent=2));
fig,axs=plt.subplots(2,2,figsize=(15,10),layout='constrained')
ax=axs[0,0];theta=np.linspace(-np.pi/2,np.pi/2,181)
ax.fill_betweenx(np.linspace(-192,192,400),0,0,alpha=0)
for radius,color in [(192,'#e5ab45'),(96,'#cbdde7')]:
    xx=radius*np.cos(theta);zz=radius*np.sin(theta);ax.fill(np.r_[0,xx,0],np.r_[-radius,zz,radius],color=color,alpha=.6)
ax.add_patch(plt.Rectangle((0,-15),40,10,color='#bd3c4b'));ax.add_patch(plt.Rectangle((0,-5),40,5,color='#425a68'))
ax.annotate('Steel + N40',xy=(20,-7),xytext=(8,55),arrowprops={'arrowstyle':'->'},fontsize=9);ax.text(100,-65,'Graded annulus\nmu_r: 8 -> 2\nShared interface',fontsize=9);ax.text(8,130,'A = 0 at outer arc',fontsize=9);ax.set(xlabel='r (mm)',ylabel='z (mm)',title='Existing geometry is NOT a valid Kelvin exterior',xlim=(-5,240),ylim=(-210,210));ax.set_aspect('equal')
ax=axs[0,1]
tags=['femm_disk_annulus_L192_h0.25_n7_H40','ng_disk_femm_kelvin_L0.192','femm_disk_graded_L3840_h0.25_n7_H40','femm_disk_iabc_L192_h0.25_n7_H40','ng_disk_finite_L7.68']
labs=['FEMM old annulus','NG old annulus','FEMM graded finite','FEMM IABC R192','NG large finite']
vals=[next(s['center_error_ppm']/1e4 for s in summaries if s['tag']==t) for t in tags]
ax.barh(labs,vals,color=['#bb4d44','#dd9e74','#468786','#468786','#468786']);ax.axvline(0,c='black',lw=.7);ax.set(xlabel='Center-field error against analytic cylinder (%)',title='No steel, mu_r = 1: isolates boundary error');ax.invert_yaxis()
for i,v in enumerate(vals):ax.text(v+.08,i,f'{v:+.5f}%',va='center',fontsize=9)
ax.set_xlim(-.2,8)
ax=axs[1,0]
for b,label in [('finite','FEMM coarse far air'),('graded','FEMM graded far air')]:
    rs=[r for r in rows if r.get('mode')=='steel' and r.get('boundary')==b and r['h']==.25]
    rs.sort(key=lambda r:r['L_mm']);ax.plot([r['L_mm']/1000 for r in rs],[r['metrics']['center_T']*1000 for r in rs],'o-',label=label)
ax.axhline(ng['metrics']['192']['center_T']*1000,color='black',ls='--',label='NG h=.25 p=4');ax.set(xscale='log',xlabel='Outer half-height L (m)',ylabel='Center B (mT)',title='D80/H40 steel: far-air mesh must also converge');ax.legend(fontsize=8)
ax=axs[1,1]
for b,label,L in [('finite','Coarse far air',3840),('graded','Graded far air',3840),('iabc','Official IABC R192',192)]:
    rs=[r for r in rows if r.get('mode')=='steel' and r.get('boundary')==b and r['L_mm']==L and r.get('H_mm')==40 and r.get('layers')==7];rs.sort(key=lambda r:r['h'],reverse=True)
    ax.plot([r['h'] for r in rs],[r['metrics']['rms_ppm'] for r in rs],'o-',label=label)
ax.axhline(ng['metrics']['192']['rms_ppm'],color='black',ls='--',label='NG converged');ax.set(xlabel='FEMM local mesh multiplier h',ylabel='Residual RMS (ppm)',title='Center normalization + linear-height removal');ax.invert_xaxis();ax.legend(fontsize=8)
fig.savefig(O/'boundary_diagnosis.png',dpi=170);plt.close(fig)
# Use finest completed IABC H40 result; same 192x192 physical points.
candidates=[r for r in rows if r.get('mode')=='steel' and ((r.get('boundary')=='iabc' and r['L_mm']==192) or (r.get('boundary')=='graded' and r['L_mm']==3840)) and r.get('H_mm')==40 and r.get('layers')==7]
chosen=min(candidates,key=lambda r:(r['h'],r['boundary']!='iabc'));cf=field(chosen['folder']);cstat=next(s for s in summaries if s['tag']==chosen['folder'])
fig,axs=plt.subplots(2,2,figsize=(15,9),layout='constrained')
diffs=[(cf['Br_T']-nf['Br_T'])*1e6,(cf['Bz_T']-nf['Bz_T'])*1e6,(np.hypot(cf['Br_T'],cf['Bz_T'])-nf['Bmag_T'])*1e6,cf['residual_ppm']-nf['residual_ppm']]
for ax,v,label in zip(axs.ravel(),diffs,['Br difference (uT)','Bz difference (uT)','|B| difference (uT)','Detrended, normalized residual difference (ppm)']):
    vmax=max(abs(v).max(),1e-8);sc=ax.scatter(nf['r_mm'],nf['z_mm'],c=v,s=1.8,cmap='RdBu_r',vmin=-vmax,vmax=vmax,rasterized=True);fig.colorbar(sc,ax=ax,shrink=.85);ax.set(xlabel='r (mm)',ylabel='z (mm)',title=label);ax.set_aspect('equal')
fig.suptitle(f"FEMM {chosen['boundary']} L={chosen['L_mm']:g}mm h={chosen['h']} minus NGSolve finite L3.84 h=.25 p4\nSame 36,864 physical ROI points; no fitted offsets applied",fontsize=13)
fig.savefig(O/'corrected_boundary_differences.png',dpi=170);plt.close(fig)
np.savetxt(O/'corrected_boundary_same_points.csv',np.c_[nf['r_mm'],nf['z_mm'],nf['weight_mm3'],cf['Br_T'],cf['Bz_T'],nf['Br_T'],nf['Bz_T'],cf['residual_ppm'],nf['residual_ppm']],delimiter=',',header='r_mm,z_mm,weight_mm3,FEMM_Br_T,FEMM_Bz_T,NG_Br_T,NG_Bz_T,FEMM_residual_ppm,NG_residual_ppm',comments='')
def table(rr,cols):
    return '<table><tr>'+''.join('<th>'+html.escape(label)+'</th>' for k,label in cols)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r.get(k,0):.9g}' if isinstance(r.get(k,0),(int,float)) else str(r.get(k,'')))+'</td>' for k,label in cols)+'</tr>' for r in rr)+'</table>'
def img(name):return '<img alt="'+name+'" src="data:image/png;base64,'+base64.b64encode((O/name).read_bytes()).decode()+'">'
study=json.loads((B/'study_summary.json').read_text());timing=[]
for case in ['D80_H40_flat','D50_H25_best']:
    rs=[r for r in study['runs'] if r['case']==case];timing.append({'case':case,'count':len(rs),'mesh_s':sum(r['times_s']['mesh'] for r in rs),'nonlinear_s':sum(r['times_s']['nonlinear'] for r in rs),'sampling_s':sum(r['times_s']['sampling'] for r in rs),'total_s':sum(r['times_s']['wall'] for r in rs)})
(O/'32_condition_timing.json').write_text(json.dumps(timing,indent=2))
content=['<h1>外部境界の追加診断・修正比較</h1>',
'<p class="notice"><b>重大な既存設定不整合を確認。</b>元の円環外部領域は有効な Kelvin 変換境界ではない。旧円環モデルと通常開領域モデルの7.66〜8.98%差は、異なる境界条件を解いていたことによる。元結果を変更せず保存し、次の D80/H25 では公式 IABC 7層・内半径192 mmを推奨する。ppm 評価のメッシュ誤差は境界の妥当性とは別に管理する。</p>',
'<h2>1. 実ファイルと実装の監査</h2><p>D80 保存 FEM: extZo=0、extRi=96 mm、extRo=192 mm。半径96 mmの内側円弧は通常の連続接続、192 mmの外側円弧は A=0。境界定義は A_zero の1個だけで周期境界はない。円環のブロックラベルだけが external。FEMM 実装はその円環を μr=Ro³/[Ri(r²+z²)]、すなわち内側8・外側2の透磁率にする。NGSolve は同じ係数を点ごとに再現した。FEMM は要素重心で評価する。</p>',
'<p>FEMM manual.pdf p33–34 および p158–159 は、写像された別の外部領域と境界間の周期接続を説明する。通常空間の同心円環に external を付けるだけでは、この写像にならない。公式 IABC の同心円層は専用の層別透磁率と境界から構成され、今回の誤った円環とは異なる。監査値・ファイルSHA-256は external_boundary_audit.json。</p>',
img('boundary_diagnosis.png'),
'<h2>2. 材料・磁化・軸対称式の独立確認</h2><p>鉄を空気へ、磁石の反跳透磁率を1へ置換する試験だけを別に作成した。Hc=969969 A/m、+z磁化、R40 mm、z=-15〜-5 mm。解析解は円筒面電流を楕円積分の円形電流ループで高さ積分した。全ROI点で64点と128点の積分差は最大1.23×10⁻¹³ T。軸上の閉形式、軸への極限、div B=0も試験した。これはN40の本解析の材料値を変更したものではない。</p>',
table([s for s in summaries if s.get('reference')=='analytic cylinder'],[('tag','独立磁石検証'),('center_error_ppm','中心差ppm'),('rms_difference_ppm','RMS指標差ppm'),('residual_difference_rms_ppm','残差差のRMS ppm'),('wall_s','秒')]),
'<p>ROI外の z25/z60 にも軸上プローブを置いたが、FEMMではこの2点周辺をROIと同じ細かさにしていない。点磁場の大きな補間誤差が残るため、全点同精度の検証としては扱わない。中心H40と全ROIで比較し、NGSolveは3高さの軸閉形式にも照合した。</p>',
'<h2>3. 非線形D80/H40の同じ物理点での比較</h2><p>通常空気の有限矩形と公式IABCで追加解析した。FEMMは専用のLuaコマンドラインプロセス、専用のmodel.fem/model.ans、COM不使用。既存モデルとClassEは変更していない。遠方空気を粗いままLだけ増やすと誤差が残るため、90 mmから外側へ2倍ごとの矩形を追加し、空気メッシュを半径に比例させた。幾何学的な領域はNGSolveと同じで、内部空気分割線には物理境界条件を付けていない。</p>',
table([s for s in summaries if s.get('reference','').startswith('NGSolve nonlinear')],[('tag','FEMM条件'),('center_mT','中心mT'),('gradient_T_m','勾配T/m'),('rms_ppm','RMS ppm'),('center_error_ppm','対NG中心差ppm'),('residual_difference_rms_ppm','残差分布差ppm'),('wall_s','秒')]),
f'<p>NGSolve 参照: 中心 {ng["metrics"]["192"]["center_T"]*1000:.9f} mT、勾配 {ng["metrics"]["192"]["gradient_T_m"]:.10f} T/m、RMS {ng["metrics"]["192"]["rms_ppm"]:.8f} ppm。図のFEMMは {html.escape(chosen["folder"])}。Br/Bz/|B|を生の同一点値で比較し、オフセット補正はしていない。</p>',
img('corrected_boundary_differences.png'),
table([cstat],[('Br_T_rms_uT','Br差RMS μT'),('Bz_T_rms_uT','Bz差RMS μT'),('Bmag_rms_uT','|B|差RMS μT'),('rms_difference_ppm','指標差ppm'),('residual_difference_rms_ppm','残差分布差RMS ppm')]),
'<h2>4. 影響・次の最適化</h2><p>同じNGSolveの収束した解で、誤った円環→通常開領域とすると、D80/H40平坦の中心磁場は約7.66%低下、RMSは730.4368→777.7146 ppm。保存D50/H25形状では中心約8.98%低下、RMSは239.3461→296.9384 ppm。元の形状の優劣や最適性を正しい開領域へそのまま移すことはできない。元の結果は履歴として維持する。</p>',
'<p>差分を診断目的で軸対称4次多項式へ体積重み付き射影すると、細分化FEMMとの差約38.2 ppmのうち滑らかな成分は有限領域0.47 ppm／IABC0.65 ppm、残り約38.2 ppmは細かい空間変動。h=.25→.125で分布差は約74→38 ppmに低下した。FEMMの点磁場評価・メッシュ誤差が支配的という解釈を支持するが、誤差源を数学的に完全分離した証明ではない。射影は診断専用で、ネイティブの場・サンプリング・目的関数は一切置換していない。100 ppm程度の真の残差に独立な38 ppm誤差が乗る場合、RMSは約107 ppmになり得るため、100 ppm達成判定にこの差を無視しない。</p>',
'<p><b>D80/H25 推奨:</b>元モデルのコピーで旧円環・外部フラグ・旧外側境界を除いて、<code>mi_makeABC(7,192,0,0,0)</code>を使用する。作成された層材料とA=0をそのまま保持し、層へ<code>mi_attachouterspace()</code>を付けない。H25 ROIは外周前面z=0基準のまま、直径80・磁石厚10・初期平坦厚5を保持する。目的関数とサンプル重みは元コードのまま。初期形状のIABC半径／層数／メッシュ検証を保存し、最適候補はさらに細かい独立評価で順位を確認する。</p>',
'<h2>5. 32条件の時間と追加診断</h2>',table(timing,[('case','条件群'),('count','件数'),('mesh_s','メッシュ秒'),('nonlinear_s','非線形秒'),('sampling_s','評価秒'),('total_s','合計秒')]),
f'<p>前回32条件の実行全体は {study["wall_seconds"]:.3f} 秒。初回仮想環境約11.6秒、PyPI導入約56.1秒（後者はタイムスタンプ推定）を別記。追加FEMMは新規プロセス起動・メッシュ・求解・36,864点出力を含むwall時間、mesh_solve_sはメッシュ＋求解をマーカー時刻で計測。最大3つの独立FEMM条件が並走する区間があり、ソルバー速度倍率のベンチマークにはしない。</p>',
'<h2>6. 再現・残課題</h2><pre>cd C:\\dev\\ngsolve_femm_compare\n.\\.venv\\Scripts\\python.exe -m pytest test_axisym.py test_boundary_diagnosis.py -q\n.\\.venv\\Scripts\\python.exe analytic_disk.py\n.\\.venv\\Scripts\\python.exe linear_ng_diagnosis.py\n.\\.venv\\Scripts\\python.exe boundary_diagnosis.py --mode steel --boundary graded --L 3840 --h 0.125\n.\\.venv\\Scripts\\python.exe boundary_diagnosis.py --mode steel --boundary iabc --L 192 --h 0.125\n.\\.venv\\Scripts\\python.exe make_boundary_report.py</pre><p>同名の完了結果は再利用する。再計算する場合は元結果を退避して新しい作業ディレクトリで実行する。診断の単体試験は丸め誤差限度を明示。NGSolveの本格最適化は実行せず、収束非線形方程式の随伴法・固定ROI・中心正規化の形状微分計画は ADJOINT_PLAN.md を継続する。FEMMのppm評価ノイズは中心一致で合格判定せず、残差差分布と細分化を確認する。</p>',
'<p>公式資料: <a href="https://www.femm.info/wiki/OpenBoundaryExample">FEMM Open Boundary Example</a>、ローカル C:\\femm42\\bin\\manual.pdf。実行版のinit.luaと実行ファイルはハッシュで記録。</p>']
style='<style>body{font-family:Meiryo,Arial,sans-serif;max-width:1300px;margin:30px auto;padding:0 24px;color:#173344;line-height:1.7}table{border-collapse:collapse;font-size:12px;width:100%;margin:20px 0}th,td{border:1px solid #bccbd5;padding:6px;text-align:right}th:first-child,td:first-child{text-align:left;overflow-wrap:anywhere}img{width:100%}.notice{background:#fff1df;border-left:6px solid #bb6434;padding:20px}pre{background:#edf3f6;padding:18px;white-space:pre-wrap}h1,h2{color:#14516f}</style>'
hp=B/'results/D80_H25_flat_corrected_baseline_h0.25/result.json'
if hp.exists():
    hm=json.loads(hp.read_text())['metrics']['192'];hprev=json.loads((B/'results/D80_H25_flat_corrected_baseline_h0.5/result.json').read_text())['metrics']['192'];hf=by.get('femm_steel_iabc_L192_h0.25_n7_H25')
    hd={'NGSolve_fine':hm,'NGSolve_last_mesh_rms_change_ppm':hm['rms_ppm']-hprev['rms_ppm'],'FEMM_IABC':hf}
    (O/'D80_H25_corrected_forward_baseline.json').write_text(json.dumps(hd,indent=2))
    content += [f'<h2>D80/H25 前進解析基準（追加）</h2><p>直径80 mm・初期平坦厚5 mm・ROI中心25 mmの組を保った新規基準。NGSolve有限L3.84 m、h=.25、p4、中心 {hm["center_T"]*1000:.9f} mT、勾配 {hm["gradient_T_m"]:.10f} T/m、RMS {hm["rms_ppm"]:.8f} ppm。h=.5→.25のRMS変化 {hm["rms_ppm"]-hprev["rms_ppm"]:.8f} ppm。FEMM IABC R192 h=.25 は中心50.038635 mT、RMS253.359854 ppm。中心差586.74 ppm、RMS指標差7.313 ppm、残差分布差65.084 ppm。これは本格最適化ではなく初期形状の基準で、FEMM側のメッシュ収束がまだ必要。D80_H25_cross_solver_error.json に同一評価点の差と検証済み model.fem/run.lua の実パスを記録した。</p>']
doc='<!doctype html><html lang="ja"><meta charset="utf-8"><title>外部境界診断・NGSolve FEMM</title>'+style+'<body>'+''.join(content)+'</body></html>'
(O/'boundary_diagnosis_report.html').write_text(doc,encoding='utf-8')
(O/'corrected_comparison.json').write_text(json.dumps({'femm':chosen,'ngsolve':ng['metrics']['192'],'differences':cstat},indent=2))
print(json.dumps({'chosen':chosen['folder'],'comparison':cstat,'conditions':len(rows),'timing':timing},indent=2))
