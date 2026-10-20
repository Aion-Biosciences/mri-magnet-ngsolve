"""Same-D20-ROI comparisons, figures and a self-contained Japanese report."""
from pathlib import Path
import base64,csv,gc,html,json,time
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Rectangle,Ellipse
from matplotlib.tri import Triangulation
import axisym as a
from shape_adjoint import face_map
from run_roi20 import load
from optimization_run import write_json
from validate_roi20 import arrays,differences

ROOT=a.BASE;OUT=ROOT/'deliverables'
LABELS={'previous30':'Previous 30% shape at D20 ROI','optimized':'Re-optimized at D20 ROI'}
COLORS={'previous30':'#3267a8','optimized':'#d9781e'}
def csvout(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def save(fig,name):fig.savefig(OUT/name,dpi=180);plt.close(fig)
def table(rows):
    keys=list(rows[0]);return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.9g}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in keys)+'</tr>' for r in rows)+'</table>'
def picture(name):return '<img alt="'+name+'" src="data:image/png;base64,'+base64.b64encode((OUT/name).read_bytes()).decode()+'">'
def main():
    start=time.perf_counter();summary=load(ROOT/'study/final_summary.json');assert summary['validation_passed'];opt=summary['optimization']
    rows=summary['comparison_same_D20_ROI'];cases=list(LABELS);materials=['sensors2024','ma2015'];u,M=face_map();r=50*u
    params={'previous30':np.array(opt['initial_p_mm']),'optimized':np.array(opt['selected_p_mm'])}
    metrics={(row['case'],row['material']):row for row in rows}
    data={(c,m):arrays(f'common_{c}_{m}') for c in cases for m in materials}
    csvout('comparison_same_D20_ROI.csv',rows)
    convergence=[]
    for job in summary['independent_jobs']:
        v=job['result'];m=v['metrics']['192']
        convergence.append({'case':job['case'],'material':job['material'],'evaluation':job['name'],
                            'L_m':v['L_m'],'h_factor':v['h_factor'],'order':v['order'],'tol':v['tol'],'ndof':v['ndof'],
                            'rms_n24_ppm':v['metrics']['24']['rms_ppm'],'rms_n96_ppm':v['metrics']['96']['rms_ppm'],
                            'rms_n192_ppm':m['rms_ppm'],'center_T':m['center_T'],'gradient_T_m':m['gradient_T_m'],
                            'wall_s':v['times_s']['wall']})
    csvout('mesh_and_solver_convergence.csv',convergence)
    profiles=[{'case':c,'r_mm':float(x),'front_z_mm':float(z),'back_z_mm':-8.,'thickness_mm':float(z+8)} for c in cases for x,z in zip(r,M@params[c])]
    csvout('profiles_same_D20_ROI.csv',profiles)
    fielddiff=[]
    for mat in materials:
        d=differences(data['previous30',mat],data['optimized',mat]);fielddiff.append({'material':mat,**{k+'_weighted_RMS_difference':v for k,v in d.items()}})
    csvout('field_changes_same_D20_ROI.csv',fielddiff)
    history=load(ROOT/'study/optimization/result.json');sequence=[history['calls'][0]]+history['history']
    histrows=[{'iteration':i,**{k:v[k] for k in ['elapsed_s','J','J_B','J_t','J_regularization','rms_ppm','center_T','gradient_T_m','thickness_mean_mm','thickness_std_mm','min_thickness_mm','max_thickness_mm']}} for i,v in enumerate(sequence)]
    csvout('optimization_history.csv',histrows)
    plt.rcParams.update({'font.size':10,'axes.titlesize':12,'axes.labelsize':10,'figure.facecolor':'white','axes.spines.top':False,'axes.spines.right':False})
    fig,axs=plt.subplots(1,2,figsize=(13.4,4.7),layout='constrained')
    for c in cases:
        front=M@params[c];xx=np.r_[-r[::-1],r[1:]];zz=np.r_[front[::-1],front[1:]]
        axs[0].plot(xx,zz,lw=2,color=COLORS[c],label=LABELS[c]);axs[1].plot(r,front+8,lw=2,color=COLORS[c],label=f'{LABELS[c]}: SD {metrics[c,"sensors2024"]["thickness_std_mm"]:.3f} mm')
    axs[0].plot([-50,50],[-8,-8],color='.3');axs[0].add_patch(Rectangle((-50,-18),100,10,fc='#edb3ac',ec='#9c5e58',alpha=.7));axs[0].text(0,-13,'N40, +z magnetization',ha='center')
    for x in [-50,50]:axs[0].plot([x,x],[-8,0],color='.3')
    axs[0].add_patch(Ellipse((0,25),20,3,fill=False,ec='#ad8b20',lw=2));axs[0].text(13,25,'Fixed D20 / T3 ROI',va='center')
    axs[0].set(xlabel='Signed radius (mm)',ylabel='z (mm)',title='D100 / H25 / fixed back z = -8 mm',ylim=(-20,29));axs[0].set_aspect('equal');axs[0].legend(fontsize=8,loc='upper left')
    axs[1].axhline(8,color='.6',ls=':');axs[1].set(xlabel='Radius r (mm)',ylabel='Actual physical thickness (mm)',title='Uniform dr/R thickness variance',xlim=(0,50));axs[1].legend(fontsize=8)
    for ax in axs:ax.grid(alpha=.2)
    save(fig,'01_ROI20_shape_comparison.png')
    ref=data['previous30','sensors2024'];tri=Triangulation(ref['r_mm'],ref['z_mm']-25);theta=np.linspace(-np.pi/2,np.pi/2,400);ox=10*np.cos(theta);oz=1.5*np.sin(theta)
    fig,axs=plt.subplots(2,3,figsize=(13.8,7.1),layout='constrained')
    for j,key in enumerate(['Br_T','Bz_T','Bmag_T']):
        vals=np.concatenate([data[c,'sensors2024'][key]*1000 for c in cases]);levels=np.linspace(vals.min(),vals.max(),35)
        for i,c in enumerate(cases):
            ax=axs[i,j];cs=ax.tricontourf(tri,data[c,'sensors2024'][key]*1000,levels=levels,cmap='viridis');ax.plot(ox,oz,color='.5',lw=.4)
            ax.set(xlabel='r (mm)',ylabel='z - H (mm)',xlim=(0,10),ylim=(-1.5,1.5),title=LABELS[c]+'\n'+key.replace('_T',''))
        fig.colorbar(cs,ax=axs[:,j],label='mT; shared component scale',shrink=.85)
    fig.suptitle('Primary steel: identical D20 physical evaluation points and fine reference mesh')
    save(fig,'02_ROI20_fields.png')
    fig,axs=plt.subplots(2,3,figsize=(14.4,7.3),layout='constrained')
    limit=max(abs(data[c,m]['residual_ppm']).max() for c in cases for m in materials);diff_limit=max(abs(data['optimized',m]['residual_ppm']-data['previous30',m]['residual_ppm']).max() for m in materials)
    for i,mat in enumerate(materials):
        for j,c in enumerate(cases):
            cs=axs[i,j].tricontourf(tri,data[c,mat]['residual_ppm'],levels=np.linspace(-limit,limit,41),cmap='RdBu_r')
            axs[i,j].set_title(f'{LABELS[c]}\n{mat}: RMS {metrics[c,mat]["rms_ppm"]:.4f} ppm')
        delta=data['optimized',mat]['residual_ppm']-data['previous30',mat]['residual_ppm']
        cd=axs[i,2].tricontourf(tri,delta,levels=np.linspace(-diff_limit,diff_limit,41),cmap='RdBu_r');axs[i,2].set_title(f'New minus previous residual\n{mat}; individual center normalization')
    for ax in axs.ravel():ax.plot(ox,oz,color='.5',lw=.4);ax.set(xlabel='r (mm)',ylabel='z - H (mm)',xlim=(0,10),ylim=(-1.5,1.5))
    fig.colorbar(cs,ax=axs[:,:2],label='Signed residual (ppm)',shrink=.85);fig.colorbar(cd,ax=axs[:,2],label='Residual difference (ppm)',shrink=.85)
    fig.suptitle('Height-linear trend removed; all panels use the SAME D20/T3/H25 ROI')
    save(fig,'03_ROI20_residual_ppm.png')
    fig,axs=plt.subplots(2,2,figsize=(12.8,8),layout='constrained');x=np.arange(len(sequence))
    for key,label,style in [('J','Total','-'),('J_B','Magnetic','--'),('J_regularization','Thickness term',':')]:axs[0,0].plot(x,[v[key] for v in sequence],style,label=label,lw=2)
    axs[0,0].set_yscale('log');axs[0,0].set(title='Fixed inherited lambda; total-objective convergence',ylabel='Dimensionless objective');axs[0,0].legend(loc='upper left',bbox_to_anchor=(.10,.98),fontsize=9)
    inset=axs[0,0].inset_axes([.48,.38,.49,.38]);tail=max(0,len(sequence)-30);inset.plot(x[tail:],[v['J'] for v in sequence[tail:]],color='#3267a8');inset.set_title('Final 30 iterations: total',fontsize=8);inset.tick_params(labelsize=7);inset.ticklabel_format(axis='y',useOffset=False)
    axs[0,1].plot(x,[v['rms_ppm'] for v in sequence]);axs[0,1].axhline(100,color='.5',ls=':',label='100 ppm is not a stop rule');axs[0,1].set_yscale('log');axs[0,1].set(title='RMS during the complete run',ylabel='Residual RMS (ppm)');axs[0,1].legend(fontsize=8)
    for key,label in [('thickness_mean_mm','Mean'),('thickness_std_mm','SD'),('min_thickness_mm','Minimum')]:axs[1,0].plot(x,[v[key] for v in sequence],label=label)
    axs[1,0].set(title='Actual thickness moments and minimum',ylabel='mm');axs[1,0].legend(loc='center right',bbox_to_anchor=(.99,.43),fontsize=9)
    axs[1,1].plot(x,[v['elapsed_s'] for v in sequence]);axs[1,1].set(title=f'{opt["callback_iterations"]} iterations / {opt["stop_reason"]}',ylabel='Elapsed optimization time (s)')
    for ax in axs.ravel():ax.set_xlabel('SLSQP callback iteration');ax.grid(alpha=.2)
    save(fig,'04_ROI20_history.png')
    fig,axs=plt.subplots(1,3,figsize=(14,4.5),layout='constrained')
    for j,mat in enumerate(materials):
        prefix='primary' if mat=='sensors2024' else 'sensitivity'
        for c in cases:
            reference=metrics[c,mat]['rms_ppm'];levels=['coarse','medium','fine'] if mat=='sensors2024' else ['medium','fine'];hh=[1.,.5,.25] if mat=='sensors2024' else [.5,.25]
            vals=[load(ROOT/'results'/f'{c}_{prefix}_{level}'/'result.json')['metrics']['192']['rms_ppm']-reference for level in levels]
            axs[j].plot(hh,vals,'o-',label=LABELS[c],color=COLORS[c])
        axs[j].set_yscale('symlog',linthresh=1e-5)
        xlabel='Independent mesh h: 1/p3, 0.5/p4, 0.25/p4' if mat=='sensors2024' else 'Independent mesh h (both order 4)'
        axs[j].axhline(0,color='.5',ls=':');axs[j].set(xlabel=xlabel,ylabel='RMS minus common fine result (ppm)',title=mat);axs[j].legend(fontsize=7)
    xp=np.arange(2);prim=[metrics[c,'sensors2024'] for c in cases]
    axs[2].bar(xp,[v['J_B'] for v in prim],label='J_B',color='#3267a8');axs[2].bar(xp,[v['J_regularization'] for v in prim],bottom=[v['J_B'] for v in prim],label='lambda J_t',color='#d9781e')
    axs[2].set(xticks=xp,xticklabels=['Previous at D20','Optimized D20'],ylabel='Dimensionless objective',title='Same D20 ROI and same fixed lambda');axs[2].legend()
    for ax in axs:ax.grid(axis='y',alpha=.2)
    save(fig,'05_ROI20_convergence.png')
    fig,axs=plt.subplots(1,2,figsize=(12,4.7),layout='constrained');xx=np.linspace(-75,75,301);zz=np.linspace(-23,67,241);X,Z=np.meshgrid(xx,zz)
    for ax,c in zip(axs,cases):
        folder=ROOT/'results'/f'{c}_primary_fine';mesh=a.ng.Mesh(str(folder/'mesh.vol'));fes=a.ng.H1(mesh,order=4,dirichlet='outer');g=a.ng.GridFunction(fes);g.Load(str(folder/'solution.sol'))
        val=np.asarray(a.B(g)(mesh(abs(X).ravel()*.001,Z.ravel()*.001)));bx=val[:,0].reshape(X.shape)*np.sign(X);bz=val[:,1].reshape(X.shape);mag=np.hypot(bx,bz)
        np.savez_compressed(OUT/f'{c}_overview_grid.npz',x_mm=xx,z_mm=zz,Bx_T=bx,Bz_T=bz,Bmag_T=mag)
        cs=ax.pcolormesh(X,Z,mag,norm=LogNorm(vmin=.003,vmax=3),cmap='viridis',shading='auto');ax.streamplot(xx,zz,bx,bz,color='white',linewidth=.35,density=.9,arrowsize=.55)
        front=M@params[c];ax.plot(np.r_[-r[::-1],r[1:]],np.r_[front[::-1],front[1:]],color='#ffbc44',lw=1.6);ax.plot([-50,50],[-8,-8],color='#ffbc44')
        for edge in [-50,50]:ax.plot([edge,edge],[-8,0],color='#ffbc44')
        ax.add_patch(Rectangle((-50,-18),100,10,fill=False,ec='#ff9da0'));ax.add_patch(Ellipse((0,25),20,3,fill=False,ec='#ffee88',lw=1.5))
        ax.set(xlabel='Signed radius (mm)',ylabel='z (mm)',title=LABELS[c],xlim=(-75,75),ylim=(-23,67));ax.set_aspect('equal');del mesh,fes,g;gc.collect()
    fig.colorbar(cs,ax=axs,label='|B| (T), shared logarithmic scale',shrink=.8);fig.suptitle('Primary material: independent physical fine meshes; fixed D20 ROI')
    save(fig,'06_ROI20_meridional_field.png')
    timings=[{'stage':k,'seconds':v} for k,v in opt['timing_s'].items()]+[{'stage':'independent_and_common_precision_validation','seconds':summary['timing_s']['validation']}]
    csvout('timing.csv',timings)
    image_names=['00_ROI20_conditions.png','01_ROI20_shape_comparison.png','02_ROI20_fields.png','03_ROI20_residual_ppm.png','04_ROI20_history.png','05_ROI20_convergence.png','06_ROI20_meridional_field.png']
    body='<!doctype html><html lang="ja"><meta charset="utf-8"><title>H25・ROI D20・固定30%λ 再最適化</title><style>body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1360px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:7px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:14px 0}.note{background:#fff1cf;padding:14px}pre{white-space:pre-wrap}</style><h1>H25・ROI D20：前回30%の固定λによる再最適化</h1>'
    body+=f'<p class="note">ROI直径のみ10→20 mmへ変更。固定λ={summary["fixed_lambda"]:.17g}を継承し、再校正していません。初期値は前回D10 ROIでの30%最良実行可能形状です。比較する旧形状・新形状は、どちらも同じD20/T3/H25 ROIで再評価しました。異なるROIのRMSを改善率として比較していません。</p>'
    body+='<p>J_total=(高さ線形除去後RMS_ppm/100)² + λ Var_dr(t)/(1 mm)²。実形状49節点・48直線の厚みをdr/Rで一様積分します。面積重み、平均厚み、傾斜・曲率の罰則はありません。背面z=-8、外周前面z=0、磁石z=-18～-8 mm、D100、係数±4.5 mmを維持しました。</p>'+picture(image_names[0])
    body+='<h2>同じD20 ROIでの精密比較</h2>'+table(rows)+picture(image_names[1])
    body+=f'<p>主材の同一ROI内RMS低減率は{summary["same_ROI_primary_RMS_reduction_percent"]:.6f}%、同じλでの総目的低減率は{summary["same_ROI_total_objective_reduction_percent"]:.6f}%です。厚み平均も併記しますが、平均を抑える目的項はありません。主材Sensors2024で最適化し、Ma2015は同一形状の感度評価です。</p>'
    body+='<h2>磁場・線形除去後残差</h2><p>全形状・両材質で一つの保存基準メッシュ（h=.25、次数4）を読み込み、形状変形を含む静磁場方程式を解きました。ROIは変位ゼロで、同じ192×192物理評価点と体積重みを使用します。残差は各候補の中心磁場でppm正規化しています。</p>'+picture(image_names[2])+picture(image_names[3])+table(fielddiff)
    body+='<h2>最適化履歴・時間</h2><p>SLSQP、総目的のftol=1e-9、最大120反復。RMS100 ppm到達による停止はありません。総目的が最小の実行可能形状を選択し、零厚み・負厚み到達はrun全体の失敗とする規則を維持しました。</p>'+picture(image_names[4])+table(timings)
    body+=f'<p>停止理由：{html.escape(opt["stop_reason"])}。{opt["callback_iterations"]}反復。最適化メッシュでの射影勾配∞ノルムは{opt["stationarity"]["projected_gradient_inf_per_mm"]:.8g}/mmです。前回解からの局所制約付き解であり、大域最適解を保証するものではありません。初回前進解析と定常前進解析の時間は分けて記録しました。定常時間はh=1/次数3の探索内ウォームスタート中央値で、細密解析の時間は後段の表に別記しています。既存NGSolve専用環境を再利用し、インストール時間は含みません。</p>'
    body+='<p>細密段階では選択形状の前進解析を検証しました。細密メッシュ上での再最適化や厳密な停留点証明は行っていません。射影勾配は探索メッシュ上の診断値です。</p>'
    body+='<h2>数値収束・全体磁場</h2>'+picture(image_names[5])+picture(image_names[6])
    body+='<p>独立した物理形状メッシュでh=1/次数3、h=.5/次数4、h=.25/次数4を照合し、非線形許容値1e-11→1e-13、空気領域L=4.8→9.6 m、ROI積分次数も確認しました。有限空気領域をKelvin境界と無条件に同等とは扱いません。全体磁場図は独立物理メッシュの解を使い、変形基準座標の保存解を無補正で可視化していません。</p>'
    body+=table(convergence)+'<pre>'+html.escape(json.dumps(summary['checks'],indent=2))+'</pre><p>二つの鋼材データは実ロット・熱処理の保証値や不確かさの上下限ではありません。既存D10結果と製造CADは変更していません。</p></html>'
    (OUT/'ROI20_fixed_lambda30_report.html').write_text(body,encoding='utf-8')
    write_json(OUT/'report_manifest.json',{'images':image_names,'report':'ROI20_fixed_lambda30_report.html','report_generation_s':time.perf_counter()-start})
    print(json.dumps({'images':image_names,'wall_s':time.perf_counter()-start}),flush=True)
if __name__=='__main__':main()
