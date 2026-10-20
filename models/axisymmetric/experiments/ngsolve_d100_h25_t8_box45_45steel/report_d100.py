"""Report, native field plots, and validation evidence for D100/H25/T8."""
from pathlib import Path
import json,base64,html,csv,hashlib,shutil,xml.etree.ElementTree as ET
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Ellipse,Rectangle
import ngsolve as ng
import axisym as a
from shape_adjoint import face_map
from study_d100 import ROOT,R,H,T,BOX

OUT=a.BASE/'deliverables';load=lambda p:json.loads(Path(p).read_text());selected=load(ROOT/'selected_candidate.json');p=np.array(selected['p_mm']);u,M=face_map();validation=load(ROOT/'independent_validation.json');jobs=validation['jobs'];grad=load(ROOT/'gradient_validation.json');conditions=load(ROOT/'conditions.json')
fine={mat:next(j for j in jobs if j['material']==mat and j['shape']=='candidate' and j['result']['h_factor']==.25) for mat in ['sensors2024','ma2015']}
flat={mat:next(j for j in jobs if j['material']==mat and j['shape']=='flat') for mat in fine};comparisons=[];field_convergence=[]
for mat in fine:
    old=flat[mat]['result']['metrics']['192'];new=fine[mat]['result']['metrics']['192'];comparisons.append({'material':mat,'flat_rms_ppm':old['rms_ppm'],'candidate_rms_ppm':new['rms_ppm'],'improvement_percent':100*(1-new['rms_ppm']/old['rms_ppm']),'flat_center_T':old['center_T'],'candidate_center_T':new['center_T'],'flat_gradient_T_m':old['gradient_T_m'],'candidate_gradient_T_m':new['gradient_T_m'],'candidate_max_residual_ppm':new['max_ppm'],'steel_max_sampled_B_T':fine[mat]['result']['steel_B_statistics']['max_sampled_B_T']})
    d=np.load(a.BASE/'results'/fine[mat]['tag']/'field_192.npz');w=d['weight_mm3']/d['weight_mm3'].sum();ref=next(j for j in jobs if j['material']==mat and j['shape']=='candidate' and j['result']['h_factor']==.5 and j['result']['L_m']==4.8 and j['result']['tol']==1e-11 and j['tail']=='vacuum_c1' and j['transition_T']==.05);c=np.load(a.BASE/'results'/ref['tag']/'field_192.npz')
    for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(d[key],c[key])
    field_convergence.append({'material':mat,'rms_change_ppm':ref['result']['metrics']['192']['rms_ppm']-new['rms_ppm'],'weighted_field_difference_RMS':{key:float(np.sqrt(w@((c[key]-d[key])**2))) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']}})

runs=sorted(ROOT.glob('opt_*/result.json'),key=lambda p:p.stat().st_mtime);timing=[]
for path in runs:
    d=load(path);timing.append({'run':path.parent.name,'iterations':len(d['history']),'success':d['optimizer_success'],'stop_reason':d['message'],'wall_s':d['wall_s'],'setup_s':d['setup_s'],'first_forward_s':d['calls'][0]['solve_s'],'subsequent_forward_median_s':float(np.median([c['solve_s'] for c in d['calls'][1:]])),'adjoint_total_median_s':float(np.median([c['time_s'] for c in d['gradient_calls']]))})
from final_stationarity import evaluate_final
final_state=evaluate_final(p)
last=load(runs[-1]);gradient=np.array(final_state['gradient']['J']);projected=gradient.copy();upper=p>BOX-1e-9;lower=p<-BOX+1e-9;projected[upper]=np.maximum(gradient[upper],0);projected[lower]=np.minimum(gradient[lower],0)
box_stationarity={'active_bound_count':int(np.sum(upper|lower)),'projected_gradient_inf_per_mm':float(np.max(abs(projected))),'gradient':gradient.tolist(),'note':'First-order check for recorded box, inactive g and thickness constraints; not a global optimum certificate.'}
fig,axs=plt.subplots(1,2,figsize=(12,4.7),layout='constrained');axs[0].plot(R*u,np.zeros(49),'--',color='.5',label=f'Flat {T:g} mm start');axs[0].plot(R*u,M@p,'o-',ms=2,label='Candidate');axs[0].axhline(-T,color='.3',ls=':',label=f'Fixed back z={-T:g}');axs[0].set(xlabel='Radius r (mm)',ylabel='Front z (mm)',title='D100/H25/T8: 49 vertices, 48 straight segments');axs[0].legend(fontsize=9)
offset=0
for i,path in enumerate(runs):
    d=load(path);hist=d['history'];axs[1].plot(offset+np.arange(1,len(hist)+1),[x['rms_ppm'] for x in hist],'.-',label=f'Run {i+1}');offset+=len(hist)
axs[1].axhline(grad['base']['rms_ppm'],color='.5',ls=':',label='Flat start');axs[1].set(xlabel='SLSQP callback iteration',ylabel='Detrended RMS (ppm)',title='2024 input: candidate-center normalization');axs[1].legend()
for ax in axs:ax.grid(alpha=.2)
last_history=load(runs[-1])['history'];tail_count=min(30,len(last_history));total_count=sum(len(load(q)['history']) for q in runs)
zoom=axs[1].inset_axes([.39,.37,.57,.50]);zoom.plot(np.arange(total_count-tail_count+1,total_count+1),[item['rms_ppm'] for item in last_history[-tail_count:]],'.-',ms=2);zoom.set_title(f'Last {tail_count} iterations',fontsize=8);zoom.set_xlabel('Iteration',fontsize=8);zoom.set_ylabel('RMS (ppm)',fontsize=8);zoom.tick_params(labelsize=7);zoom.grid(alpha=.2);axs[1].legend(loc='upper left',fontsize=8)
fig.savefig(OUT/'history_and_profile_D100_H25_T8.png',dpi=180);plt.close(fig)

arrays={mat:{shape:np.load(a.BASE/'results'/group[mat]['tag']/'field_192.npz') for shape,group in [('flat',flat),('candidate',fine)]} for mat in fine}
fig,axs=plt.subplots(2,3,figsize=(14,7.5),layout='constrained')
for i,mat in enumerate(fine):
    d=arrays[mat]['candidate']
    for j,key in enumerate(['Br_T','Bz_T','Bmag_T']):
        c=axs[i,j].tricontourf(d['r_mm'],d['z_mm']-H,d[key]*1000,levels=30,cmap='viridis');axs[i,j].set(xlim=(0,5),ylim=(-1.5,1.5),xlabel='r (mm)',ylabel='z - H (mm)',title=f'{mat}: '+{'Br_T':'Br','Bz_T':'Bz','Bmag_T':'|B|'}[key]);fig.colorbar(c,ax=axs[i,j],label='mT')
fig.savefig(OUT/'ROI_fields_D100_H25_T8.png',dpi=180);plt.close(fig)
fig,axs=plt.subplots(2,2,figsize=(11.5,7.5),layout='constrained');limit=max(abs(d['residual_ppm']).max() for v in arrays.values() for d in v.values());levels=np.linspace(-limit,limit,31)
for i,mat in enumerate(fine):
    for j,shape in enumerate(['flat','candidate']):
        d=arrays[mat][shape];met=(flat if shape=='flat' else fine)[mat]['result']['metrics']['192'];c=axs[i,j].tricontourf(d['r_mm'],d['z_mm']-H,d['residual_ppm'],levels=levels,cmap='RdBu_r');axs[i,j].set(xlim=(0,5),ylim=(-1.5,1.5),xlabel='r (mm)',ylabel='z - H (mm)',title=f'{mat} / {shape}: {met["rms_ppm"]:.3f} ppm')
fig.colorbar(c,ax=axs,label='Signed residual after height-linear fit (ppm of own center)');fig.savefig(OUT/'residual_ppm_D100_H25_T8.png',dpi=180);plt.close(fig)

primary=arrays['sensors2024']['candidate'];secondary=arrays['ma2015']['candidate']
for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(primary[key],secondary[key])
fig,axs=plt.subplots(2,2,figsize=(11.5,7.5),layout='constrained')
for ax,key in zip(axs.ravel(),['Br_T','Bz_T','Bmag_T','residual_ppm']):
    scale=1 if key=='residual_ppm' else 1e6;diff=(secondary[key]-primary[key])*scale;limit=float(abs(diff).max());c=ax.tricontourf(primary['r_mm'],primary['z_mm']-H,diff,levels=np.linspace(-limit,limit,31),cmap='RdBu_r');ax.set(xlabel='r (mm)',ylabel='z - H (mm)',title=key.replace('_T','').replace('_',' ')+' difference',xlim=(0,5),ylim=(-1.5,1.5));fig.colorbar(c,ax=ax,label='ppm of each center' if scale==1 else 'microtesla')
fig.suptitle('Material sensitivity: Ma2015 minus Sensors2024, same candidate shape');fig.savefig(OUT/'material_difference_D100_H25_T8.png',dpi=180);plt.close(fig)

folder=a.BASE/'results'/fine['sensors2024']['tag'];mesh=ng.Mesh(str(folder/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(folder/'solution.sol'));xx=np.linspace(-75,75,401);zz=np.linspace(-28,68,321);X,Z=np.meshgrid(xx,zz);pts=mesh(abs(X).ravel()*.001,Z.ravel()*.001);bf=np.asarray(a.B(g)(pts));bx=bf[:,0].reshape(X.shape)*np.sign(X);bz=bf[:,1].reshape(X.shape);mag=np.hypot(bx,bz)
fig,ax=plt.subplots(figsize=(10,7.2),layout='constrained');c=ax.pcolormesh(X,Z,mag,shading='auto',norm=LogNorm(vmin=.003,vmax=3),cmap='viridis');fig.colorbar(c,ax=ax,label='|B| (T), logarithmic scale');ax.streamplot(xx,zz,bx,bz,color='white',linewidth=.45,density=1.3,arrowsize=.6)
front=M@p;rr=np.r_[-R*u[::-1],R*u[1:]];ff=np.r_[front[::-1],front[1:]];ax.plot(rr,ff,color='#f5aa35',lw=2,label='Pole front');ax.plot([-R,R],[-T,-T],color='#f5aa35',lw=1.5);ax.plot([-R,-R],[-T,front[-1]],color='#f5aa35');ax.plot([R,R],[-T,front[-1]],color='#f5aa35');ax.add_patch(Rectangle((-R,-T-10),2*R,10,fill=False,ec='#ff8f8f',lw=1.6));ax.add_patch(Ellipse((0,H),10,3,fill=False,ec='#ffdb50',lw=2));ax.text(7,H,'ROI',color='white');ax.set(xlabel='Signed radial section coordinate (mm)',ylabel='z (mm)',title='D100/H25/T8 candidate / Sensors2024 / meridional field');ax.set_aspect('equal');ax.legend(loc='upper right');fig.savefig(OUT/'field_overview_D100_H25_T8.png',dpi=180);plt.close(fig)

fig,axs=plt.subplots(1,2,figsize=(12,4.8),layout='constrained');x=np.arange(2);axs[0].bar(x-.18,[c['flat_rms_ppm'] for c in comparisons],.36,label=f'Flat {T:g} mm');axs[0].bar(x+.18,[c['candidate_rms_ppm'] for c in comparisons],.36,label='Same optimized shape');axs[0].set(xticks=x,xticklabels=['Sensors2024','Ma2015'],ylabel='Detrended RMS (ppm)',title='Published material inputs (not uncertainty bounds)');axs[0].legend();axs[0].set_ylim(0,max(c['flat_rms_ppm'] for c in comparisons)*1.3)
for mat in fine:
    seq=[j for j in jobs if j['material']==mat and j['shape']=='candidate' and j['result']['L_m']==4.8 and j['result']['tol']==1e-11 and j['tail']=='vacuum_c1' and j['transition_T']==.05];seq=sorted(seq,key=lambda j:j['result']['h_factor']);axs[1].plot([j['result']['h_factor'] for j in seq],[j['result']['metrics']['192']['rms_ppm']-fine[mat]['result']['metrics']['192']['rms_ppm'] for j in seq],'.-',label=mat)
axs[1].set(xlabel='Mesh factor h (smaller is finer)',ylabel='RMS minus finest mesh (ppm)',title='Independent remesh: difference from h=0.25/p4');axs[1].axhline(0,color='.4',lw=.7);axs[1].ticklabel_format(axis='y',style='sci',scilimits=(0,0));axs[1].legend()
for ax in axs:ax.grid(alpha=.2)
fig.savefig(OUT/'material_and_mesh_D100_H25_T8.png',dpi=180);plt.close(fig)

convergence=[{'index':j['index'],'material':j['material'],'shape':j['shape'],'h':j['result']['h_factor'],'order':j['result']['order'],'L_m':j['result']['L_m'],'tol':j['result']['tol'],'tail':j['tail'],'transition_T':j['transition_T'],'rms_ppm':j['result']['metrics']['192']['rms_ppm'],'center_T':j['result']['metrics']['192']['center_T'],'gradient_T_m':j['result']['metrics']['192']['gradient_T_m'],'steel_max_sampled_B_T':j['result']['steel_B_statistics']['max_sampled_B_T'],'wall_s':j['result']['times_s']['wall']} for j in jobs]
suite=ET.parse(a.BASE/'verification/tests.xml').getroot().find('testsuite');summary={'conditions':conditions,'selected_candidate':selected,'comparison':comparisons,'convergence':convergence,'field_convergence':field_convergence,'min_thickness_mm':float((T+M@p).min()),'max_thickness_mm':float((T+M@p).max()),'optimization_runs':timing,'optimization_wall_s':sum(t['wall_s'] for t in timing),'independent_validation_s':validation['elapsed_s'],'gradient_validation_s':grad['wall_s'],'gradient_max_relative_error':max(r['J']['relative_error'] for r in grad['rows']),'unit_tests':suite.attrib,'limitations':['Local solution within ten-coefficient +/-4.5mm box; not global shape optimum','Heat treatment and actual-lot BH unknown; two published inputs are not guaranteed bounds','Sharp-corner maximum B remains mesh dependent; stored maximum is interior-sample maximum','No new FEMM solve or manufacturing CAD update'],'quadrature_changes':[{'material':mat,'n24_minus_n192_ppm':j['result']['metrics']['24']['rms_ppm']-j['result']['metrics']['192']['rms_ppm'],'n96_minus_n192_ppm':j['result']['metrics']['96']['rms_ppm']-j['result']['metrics']['192']['rms_ppm']} for mat,j in fine.items()]}
summary['box_stationarity']=box_stationarity
summary['final_stationarity_check']=final_state
tail_effects=[]
for mat in fine:
    ref=next(j for j in jobs if j['material']==mat and j['shape']=='candidate' and j['result']['h_factor']==.5 and j['result']['L_m']==4.8 and j['result']['tol']==1e-11 and j['tail']=='vacuum_c1' and j['transition_T']==.05)['result']['metrics']['192']
    for j in jobs:
        if j['material']==mat and j['shape']=='candidate' and (j['tail']=='endpoint_linear' or j['transition_T']==.1):
            met=j['result']['metrics']['192'];tail_effects.append({'material':mat,'tail':j['tail'],'delta_T':j['transition_T'],'change_rms_ppm':met['rms_ppm']-ref['rms_ppm'],'change_center_T':met['center_T']-ref['center_T'],'change_gradient_T_m':met['gradient_T_m']-ref['gradient_T_m']})
summary['high_field_tail_effects']=tail_effects
(ROOT/'summary.json').write_text(json.dumps(summary,indent=2));np.savetxt(OUT/'profile_D100_H25_T8.csv',np.c_[R*u,M@p,T+M@p],delimiter=',',header='r_mm,front_z_mm,thickness_mm',comments='',fmt='%.17g')
for name,rows in [('comparison_D100_H25_T8.csv',comparisons),('convergence_D100_H25_T8.csv',convergence)]:
    with (OUT/name).open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)

def table(rows):
    keys=list(rows[0]);return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.9g}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in keys)+'</tr>' for r in rows)+'</table>'
def image(name):return '<img alt="'+name+'" src="data:image/png;base64,'+base64.b64encode((OUT/name).read_bytes()).decode()+'">'
from compare_h25_previous import build_comparison
previous=build_comparison(summary,p)
summary['previous_H30_comparison']=previous
summary['center_thickness_mm']=previous['center_thickness_mm'];summary['outer_thickness_mm']=previous['outer_thickness_mm']
(ROOT/'summary.json').write_text(json.dumps(summary,indent=2))
body='''<!doctype html><html lang="ja"><meta charset="utf-8"><title>D100/H25/T8 45鋼 最適化と独立検証</title><style>body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1320px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:8px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:14px 0}pre{white-space:pre-wrap;background:#f2f5f7;padding:15px}.note{background:#fff0ce;padding:15px}</style><h1>D100/H25/T8：45鋼暫定モデルの最適化</h1><p class="note">前回から変更した指定条件は固定ROI中心H=30→25 mmだけです。初期平坦磁極厚8 mm、磁石・磁極直径100 mm、10係数±4.5 mmを継承し、全係数ゼロの平坦面から再最適化しました。H30結果は保持しています。公開材料曲線は熱処理・実ロットが未確認で、保証上下限ではありません。</p>'''
body+='<h2>条件と最終結果</h2>'+image('conditions_D100_H25_T8.png')+table(comparisons)
body+='<p>前面基準z=0、磁極背面z=−8 mm、磁石z=−18～−8 mm、ROIはD10/T3 mmの回転楕円体です。Hは固定基準z=0から測り、形状変形に追従しません。目的は|B|の体積重み付き高さ線形傾向除去後RMSを各候補自身の中心|B|でppm正規化した値です。勾配大きさ罰則と中心磁場下限はなく、勾配g≤0（数値許容1e−10 T/m）を維持します。平坦はh=0.5/p4、最終形状はh=0.25/p4の独立再メッシュ値です。</p>'
body+=image('history_and_profile_D100_H25_T8.png')+image('field_overview_D100_H25_T8.png')+image('ROI_fields_D100_H25_T8.png')+image('residual_ppm_D100_H25_T8.png')
body+='<h2>H30との比較</h2>'+image(previous['figure'])+table(previous['rows'])
body+='<p>H30最適形状をH30で評価した値と、H25最適形状をH25で評価した値は評価位置が異なります。下段では旧H30形状を保持し、H25の同一物理評価点で前進解析し、H25再最適化の効果を分離しました。磁極・磁石自体は移動しません。</p>'+table(previous['same_H25_reoptimization_comparison'])+image(previous['difference_figure'])
body+='<pre>'+html.escape(json.dumps(previous['same_physical_points_comparison'],indent=2))+'</pre>'
body+='<h2>メッシュ・空気領域・非線形許容値の収束</h2>'+image('material_and_mesh_D100_H25_T8.png')+table(convergence)
body+='<p>メッシュh=1/p3、0.5/p4、0.25/p4、空気領域L=4.8→9.6 m、非線形許容値1e−11→1e−13、ROI積分24/96/192を確認しています。領域拡大時にはメッシュも再生成するため、差を純粋な境界誤差と断定せず、Kelvin境界との無条件な同等性も主張しません。中心磁場だけでなく残差RMSとBr/Bz/|B|/残差の分布差も比較しています。</p><pre>'+html.escape(json.dumps(field_convergence,indent=2))+'</pre>'
body+='<h2>材料感度</h2>'+image('material_difference_D100_H25_T8.png')+'<p>主材料は <a href="https://www.mdpi.com/1424-8220/24/11/3689">Sensors 2024 Table 2</a> の45鋼17点、感度材料は <a href="https://www.extrica.com/article/16015/pdf">Ma 2015 Table 3</a> の45#鋼8点です。旧条件と同じ単調PCHIP H(B)と一貫した接線を使用します。実ロットや熱処理との対応、S45C等との無条件な同一性は仮定していません。N40は反跳比透磁率1.05、Hc=969969 A/m、磁化方向+zを維持します。</p>'
body+='<p>高磁場側は最終点の値と接線を連続に保ち、dH/dBが1/μ0へ漸近するC1外挿です。H=Hend+s_end*x+(1/μ0−s_end)[x−δ(1−exp(−x/δ))]、x=B−Bend≥0、δ=0.05 T。δ=0.1 Tおよび端点接線による線形外挿を感度確認しています。Bは切り詰めていません。鋼内の最大Bは要素内部サンプルの最大で、鋭い角の認証済み最大値ではありません。</p>'+table(tail_effects)
body+='<h2>停止理由・肉厚・係数境界・時間</h2>'+table(timing)+'<pre>'+html.escape(json.dumps({key:summary[key] for key in ['min_thickness_mm','max_thickness_mm','center_thickness_mm','outer_thickness_mm','box_stationarity','gradient_validation_s','gradient_max_relative_error','independent_validation_s','quadrature_changes','unit_tests']},indent=2))+'</pre>'
body+='<p>ゼロ・丸め誤差でゼロと区別できない厚さ・負厚の候補は、目的関数、微分、制約、callbackのどこでもrun全体を失敗停止します。クリップや罰則継続はしません。物理的肉厚下限は0 mmのままです。係数±4.5 mmと初期厚8 mmにより探索範囲内の肉厚は3.5 mm以上となりますが、物理制約を3.5 mmへ変更したわけではありません。結果は範囲内の局所解であり、全域最適解の証明ではありません。</p>'
body+='<p>NGSolve 6.2.2608 / Python 3.11の既存独立環境を再利用し、インストール時間は今回の測定に含めません。最適化時間はモデル設定を含み、勾配検証・独立前進解析・図の作成は別計測です。最初の解析と以後の解析中央値を分離して記録しています。H30原本、FEMM、ClassE、CAD・製造操作には変更を加えていません。</p>'
body+='<h2>再現資料と残課題</h2><p>コード、材料表、全評価点と重み、最適化履歴、係数、失敗停止規則、独立メッシュ・保存解・点ごとの磁場、単体試験、比較図を再現ZIPに含めています。README_D100_H25_T8.mdに新しいディレクトリへの再現手順があります。入力中のfemm_*.csvの磁場ゼロ列は座標用プレースホルダーで、FEMM比較解ではありません。実材料のB–H測定、角丸形状や探索範囲の検討は今後の課題です。</p></html>'
(OUT/'D100_H25_T8_45steel_report.html').write_text(body,encoding='utf-8')
print(json.dumps({'comparison':comparisons,'cross_at_H25':previous['same_H25_reoptimization_comparison'],'optimization_runs':timing,'tests':summary['unit_tests'],'images':len(list(OUT.glob('*.png')))},indent=2))
