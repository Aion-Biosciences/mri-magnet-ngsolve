"""Produce scientifically comparable figures from completed sequential phases."""
from pathlib import Path
import json,csv,html,base64,hashlib,gc,time
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Rectangle,Ellipse
from matplotlib.tri import Triangulation
import axisym as a
from shape_adjoint import face_map
from radial_regularization import RadialThicknessVariance
from run_regularized import weights,projected

ROOT=a.BASE;OUT=ROOT/'deliverables';OUT.mkdir(exist_ok=True)
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def dump(path,data):Path(path).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
def csvout(name,rows):
    with (OUT/name).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def save(fig,name):fig.savefig(OUT/name,dpi=180);plt.close(fig)
def ftable(rows,keys=None):
    keys=list(rows[0]) if keys is None else keys
    return '<table><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.8g}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in keys)+'</tr>' for r in rows)+'</table>'
def image(name):return '<img alt="'+name+'" src="data:image/png;base64,'+base64.b64encode((OUT/name).read_bytes()).decode()+'">'

def build():
    start=time.perf_counter();u,M=face_map();rr=50*u;reg=RadialThicknessVariance(rr,M,-8)
    phases={k:load(ROOT/f'study/phase{k}/phase_summary.json') for k in ['10','30']}
    assert all(p['validation_passed'] and p['optimizer_success'] for p in phases.values())
    p0=np.array(load(ROOT/'baseline/selected_candidate.json')['p_mm'])
    params={'unregularized':p0,'phase10':np.array(phases['10']['selected_p_mm']),'phase30':np.array(phases['30']['selected_p_mm'])}
    np.testing.assert_array_equal(phases['10']['initial_p_mm'],p0)
    np.testing.assert_array_equal(phases['30']['initial_p_mm'],params['phase10'])
    labels={'unregularized':'Unregularized','phase10':'10% calibrated weight','phase30':'30% calibrated weight'}
    colors={'unregularized':'#3267a8','phase10':'#d9781e','phase30':'#20866d'}
    lambdas={'unregularized':0.,'phase10':weights()['10'],'phase30':weights()['30']}
    material_names={'sensors2024':'Primary: Sensors2024','ma2015':'Sensitivity: Ma2015'}
    cases=list(params);materials=list(material_names)
    metrics={};fields={};rows=[];profiles=[];cross=[];source_ids=set()
    for case in cases:
        stats,_=reg.evaluate(params[case]);assert stats['min_thickness_mm']>0 and stats['outer_thickness_mm']==8
        assert np.max(abs(params[case]))<=4.5+1e-10
        for mat in materials:
            folder=ROOT/'results'/f'common_{case}_{mat}';result=load(folder/'result.json');source_ids.add(result['reference_mesh_sha256'])
            d=np.load(folder/'field_192.npz');fields[case,mat]={k:d[k] for k in d.files};met=result['metrics']['192'];metrics[case,mat]=met
            assert met['gradient_T_m']<=1e-10
            for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(fields[case,mat][key],fields['unregularized','sensors2024'][key])
            JB=(met['rms_ppm']/100)**2
            row={'case':case,'material':mat,'fixed_lambda':lambdas[case],'active_bound_count':int(np.sum(abs(params[case])>4.5-1e-9)),'rms_ppm':met['rms_ppm'],'center_T':met['center_T'],'gradient_T_m':met['gradient_T_m'],
                 **stats,'J_B':JB,'J_regularization':lambdas[case]*stats['J_t'],'J_total':JB+lambdas[case]*stats['J_t']}
            rows.append(row)
            cross.append({'case':case,'material':mat,'J_B':JB,'J_t':stats['J_t'],
                          'total_at_lambda0':JB,'total_at_lambda10':JB+weights()['10']*stats['J_t'],'total_at_lambda30':JB+weights()['30']*stats['J_t']})
        front=M@params[case]
        profiles.extend({'case':case,'radius_mm':float(r),'front_z_mm':float(z),'back_z_mm':-8.,'thickness_mm':float(z+8)} for r,z in zip(rr,front))
    assert len(source_ids)==1
    csvout('comparison_common_precision.csv',rows);csvout('cross_objective_comparison.csv',cross);csvout('profiles_all_cases.csv',profiles)
    history_rows=[];runs={}
    for phase in ['10','30']:
        runs[phase]=load(ROOT/f'study/phase{phase}/result.json')
        for i,h in enumerate([runs[phase]['calls'][0]]+runs[phase]['history']):
            history_rows.append({'phase':phase,'iteration':i,**{k:h[k] for k in ['elapsed_s','rms_ppm','J_B','J_t','J_regularization','J','thickness_mean_mm','thickness_std_mm','min_thickness_mm','max_thickness_mm']}})
            assert abs(h['J']-(h['J_B']+weights()[phase]*h['J_t']))<1e-13
            assert h['lambda']==weights()[phase]
    csvout('optimization_history.csv',history_rows)
    plt.rcParams.update({'font.size':10,'axes.titlesize':12,'axes.labelsize':10,'figure.facecolor':'white','axes.spines.top':False,'axes.spines.right':False})
    fig,axs=plt.subplots(1,2,figsize=(13.5,4.8),layout='constrained')
    for case in cases:
        front=M@params[case];x=np.r_[-rr[::-1],rr[1:]];z=np.r_[front[::-1],front[1:]]
        axs[0].plot(x,z,color=colors[case],lw=2,label=labels[case])
        st,_=reg.evaluate(params[case]);axs[1].plot(rr,front+8,color=colors[case],lw=2,label=f'{labels[case]}: SD {st["thickness_std_mm"]:.3f} mm')
    axs[0].add_patch(Rectangle((-50,-18),100,10,fc='#edb2b0',ec='#b66b70',alpha=.6));axs[0].text(-46,-14,'N40, +z magnetization',fontsize=9)
    axs[0].plot([-50,50],[-8,-8],color='#555555',lw=1.5,label='Fixed back z = -8 mm');axs[0].add_patch(Ellipse((0,25),10,3,fill=False,ec='#9a7522',lw=2));axs[0].text(7,25,'Fixed ROI D10 / T3',va='center',fontsize=9)
    for edge in [-50,50]:axs[0].plot([edge,edge],[-8,0],color='#555555',lw=1.2)
    axs[0].set(xlabel='Signed radial coordinate (mm)',ylabel='z (mm)',title='D100 / H25 / initial thickness 8 mm',ylim=(-20,29));axs[0].set_aspect('equal');axs[0].legend(loc='upper left',fontsize=8)
    axs[1].axhline(8,color='.6',ls=':',label='Initial flat thickness');axs[1].set(xlabel='Radius r (mm)',ylabel='Physical thickness (mm)',xlim=(0,50),title='Uniform dr weighting; actual 48 straight segments');axs[1].legend(fontsize=8)
    for ax in axs:ax.grid(alpha=.2)
    save(fig,'01_profiles_and_thickness.png')

    reference=fields['unregularized','sensors2024'];r=reference['r_mm'];z=reference['z_mm']-25;tri=Triangulation(r,z)
    theta=np.linspace(-np.pi/2,np.pi/2,400);outline_r=5*np.cos(theta);outline_z=1.5*np.sin(theta)
    fig,axs=plt.subplots(3,3,figsize=(13,10),layout='constrained')
    for j,key in enumerate(['Br_T','Bz_T','Bmag_T']):
        vals=np.concatenate([fields[c,'sensors2024'][key]*1000 for c in cases]);levels=np.linspace(vals.min(),vals.max(),35)
        for i,case in enumerate(cases):
            ax=axs[i,j];cs=ax.tricontourf(tri,fields[case,'sensors2024'][key]*1000,levels=levels,cmap='viridis')
            ax.plot(outline_r,outline_z,color='.4',lw=.5);ax.set(xlim=(0,5),ylim=(-1.5,1.5),xlabel='r (mm)',ylabel='z - H (mm)',title=labels[case]+' / '+key.replace('_T',''))
        fig.colorbar(cs,ax=axs[:,j],label='mT; shared scale in this column',shrink=.85)
    fig.suptitle('Primary material: Br, Bz and |B| at identical physical ROI points',fontsize=14)
    save(fig,'02_ROI_fields_common_mesh.png')

    fig,axs=plt.subplots(2,3,figsize=(13.8,7),layout='constrained')
    limit=max(float(abs(fields[c,m]['residual_ppm']).max()) for c in cases for m in materials);levels=np.linspace(-limit,limit,35)
    for i,mat in enumerate(materials):
        for j,case in enumerate(cases):
            ax=axs[i,j];cs=ax.tricontourf(tri,fields[case,mat]['residual_ppm'],levels=levels,cmap='RdBu_r')
            ax.plot(outline_r,outline_z,color='.4',lw=.5);ax.set(xlim=(0,5),ylim=(-1.5,1.5),xlabel='r (mm)',ylabel='z - H (mm)',title=f'{labels[case]}\n{material_names[mat]} / RMS {metrics[case,mat]["rms_ppm"]:.4f} ppm')
    fig.colorbar(cs,ax=axs,label='Signed residual / each candidate center field (ppm)',shrink=.88)
    fig.suptitle('Height-linear trend removed; one common precision reference mesh',fontsize=14)
    save(fig,'03_residual_ppm_comparison.png')

    fig,axs=plt.subplots(2,2,figsize=(12.8,8.4),layout='constrained')
    for j,phase in enumerate(['10','30']):
        seq=[h for h in history_rows if h['phase']==phase];x=np.array([h['iteration'] for h in seq]);col=colors['phase'+phase]
        for key,label,style in [('J','Total','-'),('J_B','Magnetic','--'),('J_regularization','Thickness penalty',':')]:
            axs[0,j].plot(x,[h[key] for h in seq],style,lw=2,label=label)
        axs[0,j].set(xlabel='SLSQP callback iteration',ylabel='Dimensionless objective',title=f'{phase}%: fixed lambda = {weights()[phase]:.8g}');axs[0,j].legend(loc='upper left',bbox_to_anchor=(.015,.77),fontsize=9)
        inset=axs[0,j].inset_axes([.47,.27,.49,.42]);values=np.array([h['J'] for h in seq])
        inset.plot(x,values-values[0],color=col,lw=1.4);inset.set_title('Total change from start',fontsize=8)
        inset.tick_params(labelsize=7);inset.ticklabel_format(axis='y',style='sci',scilimits=(0,0));inset.grid(alpha=.2)
        axs[1,0].plot(x,[h['rms_ppm'] for h in seq],color=col,label=phase+'%')
        axs[1,1].plot(x,[h['thickness_std_mm'] for h in seq],color=col,label=phase+'%')
    axs[1,0].set(xlabel='Iteration within each separate run',ylabel='Magnetic residual RMS (ppm)',title='10% starts at unregularized; 30% starts at best 10%')
    axs[1,1].set(xlabel='Iteration within each separate run',ylabel='Uniform-radius thickness SD (mm)',title='No RMS<100 ppm stopping rule')
    for ax in axs.ravel():ax.grid(alpha=.2)
    for ax in axs[1]:ax.legend()
    save(fig,'04_optimization_history.png')

    fig,axs=plt.subplots(2,2,figsize=(12.6,8.2),layout='constrained')
    for mat,style in zip(materials,['o-','s--']):
        subset=[next(row for row in rows if row['case']==case and row['material']==mat) for case in cases]
        axs[0,0].plot([row['thickness_std_mm'] for row in subset],[row['rms_ppm'] for row in subset],style,label=material_names[mat])
        for row,case in zip(subset,cases):axs[0,0].annotate('0%' if case=='unregularized' else case[5:]+'%',(row['thickness_std_mm'],row['rms_ppm']),xytext=(5,5),textcoords='offset points',fontsize=8)
    axs[0,0].set(xlabel='Thickness SD (mm)',ylabel='Residual RMS (ppm)',title='Measured tradeoff at the completed local solutions');axs[0,0].legend(fontsize=8)
    x=np.arange(3);primary=[next(row for row in rows if row['case']==case and row['material']=='sensors2024') for case in cases]
    axs[0,1].bar(x,[row['J_B'] for row in primary],label='J_B',color='#3267a8');axs[0,1].bar(x,[row['J_regularization'] for row in primary],bottom=[row['J_B'] for row in primary],label='lambda J_t',color='#d9781e')
    axs[0,1].set(xticks=x,xticklabels=['No regularizer','10%','30%'],ylabel='Dimensionless objective',title='Components at each run\'s own fixed lambda');axs[0,1].legend(fontsize=9)
    for case in cases:
        if case=='unregularized':folder1=ROOT/'results/baseline_primary_medium';folder2=ROOT/'results/baseline_primary_fine'
        else:folder1=ROOT/'results'/f'{case}_primary_medium';folder2=ROOT/'results'/f'{case}_primary_fine'
        v1=load(folder1/'result.json')['metrics']['192']['rms_ppm'];v2=load(folder2/'result.json')['metrics']['192']['rms_ppm'];vc=metrics[case,'sensors2024']['rms_ppm']
        axs[1,0].plot([.5,.25],[v1-vc,v2-vc],'o-',color=colors[case],label=labels[case])
    axs[1,0].axhline(0,color='.4',ls=':');axs[1,0].set(xlabel='Independent-remesh h (smaller is finer)',ylabel='RMS minus common-reference fine result (ppm)',title='Primary material: numerical agreement');axs[1,0].legend(fontsize=8)
    means=[row['thickness_mean_mm'] for row in primary];stds=[row['thickness_std_mm'] for row in primary]
    axs[1,1].bar(x-.18,means,.36,label='Mean',color='#3267a8');axs[1,1].bar(x+.18,stds,.36,label='SD',color='#20866d')
    axs[1,1].set(xticks=x,xticklabels=['No regularizer','10%','30%'],ylabel='mm',title='Mean is reported, not penalized');axs[1,1].legend()
    for ax in axs.ravel():ax.grid(alpha=.2,axis='y')
    save(fig,'05_tradeoff_and_convergence.png')

    fig,axs=plt.subplots(1,3,figsize=(14.4,4.8),layout='constrained');xx=np.linspace(-75,75,301);zz=np.linspace(-23,67,241);X,Z=np.meshgrid(xx,zz)
    for ax,case in zip(axs,cases):
        folder=ROOT/'results'/('baseline_primary_fine' if case=='unregularized' else case+'_primary_fine')
        mesh=a.ng.Mesh(str(folder/'mesh.vol'));fes=a.ng.H1(mesh,order=4,dirichlet='outer');g=a.ng.GridFunction(fes);g.Load(str(folder/'solution.sol'))
        val=np.asarray(a.B(g)(mesh(abs(X).ravel()*.001,Z.ravel()*.001)));bx=val[:,0].reshape(X.shape)*np.sign(X);bz=val[:,1].reshape(X.shape);mag=np.hypot(bx,bz)
        np.savez_compressed(OUT/(case+'_overview_grid.npz'),x_mm=xx,z_mm=zz,Bx_T=bx,Bz_T=bz,Bmag_T=mag)
        cs=ax.pcolormesh(X,Z,mag,norm=LogNorm(vmin=.003,vmax=3),cmap='viridis',shading='auto');ax.streamplot(xx,zz,bx,bz,color='white',linewidth=.35,density=.9,arrowsize=.55)
        front=M@params[case];x=np.r_[-rr[::-1],rr[1:]];zf=np.r_[front[::-1],front[1:]];ax.plot(x,zf,color='#ffbc44',lw=1.6);ax.plot([-50,50],[-8,-8],color='#ffbc44',lw=1.2)
        for edge in [-50,50]:ax.plot([edge,edge],[-8,0],color='#ffbc44',lw=1.2)
        ax.add_patch(Rectangle((-50,-18),100,10,fill=False,ec='#ff9da0',lw=1.4));ax.add_patch(Ellipse((0,25),10,3,fill=False,ec='#ffee88',lw=1.5))
        ax.set(xlabel='Signed radius (mm)',ylabel='z (mm)',title=labels[case],xlim=(-75,75),ylim=(-23,67));ax.set_aspect('equal')
        del mesh,fes,g;gc.collect()
    fig.colorbar(cs,ax=axs,label='|B| (T), shared logarithmic scale',shrink=.68)
    fig.suptitle('Primary material / independent physical fine meshes / unchanged geometry reference')
    save(fig,'06_meridional_field_comparison.png')

    timings=[{'phase':k,'initial_source':p['initial_source'],'iterations':p['callback_iterations'],'stop_reason':p['stop_reason'],**p['timing_s']} for k,p in phases.items()]
    csvout('timing_and_stop_reasons.csv',timings)
    old_station=load(ROOT/'baseline/final_stationarity.json')
    stations=[{'case':'unregularized','active_bound_count':int(np.sum(abs(p0)>4.5-1e-9)),
               'projected_gradient_inf_per_mm':float(abs(projected(old_station['gradient']['J'],p0)).max()),
               'gradient_mesh':'optimization h=1/order3/n24'}]
    stations += [{'case':'phase'+k,'active_bound_count':s['stationarity']['active_bound_count'],
                  'projected_gradient_inf_per_mm':s['stationarity']['projected_gradient_inf_per_mm'],
                  'gradient_mesh':'optimization h=1/order3/n24'} for k,s in phases.items()]
    csvout('stationarity_diagnostics.csv',stations)
    full={'condition':load(ROOT/'study/conditions.json'),'comparison':rows,'cross_objective':cross,'phase_summaries':phases,'timing':timings,
          'identical_reference_mesh_sha256':next(iter(source_ids)),'tests':load(ROOT/'verification/final_checks.json') if (ROOT/'verification/final_checks.json').exists() else {},
          'report_generation_s':time.perf_counter()-start,'note':'Sequential local constrained solutions with distinct starting shapes. Not global optima; percent labels describe calibration at the original shape, not a dynamically maintained objective fraction.'}
    dump(OUT/'comparison_summary.json',full)
    body='<!doctype html><html lang="ja"><meta charset="utf-8"><title>H25 厚み分散正則化 10%→30%</title><style>body{font:16px/1.65 Segoe UI,Meiryo,sans-serif;max-width:1320px;margin:30px auto;padding:0 24px;color:#193147}table{display:block;overflow-x:auto;border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccd8df;padding:7px;white-space:nowrap}th{background:#e8f1f6}img{max-width:100%;margin:14px 0}.note{background:#fff1cf;padding:14px}pre{white-space:pre-wrap}</style><h1>H25 厚み分散正則化：10%→30%の逐次最適化</h1>'
    body+='<p class="note">D100 / H25 / 初期厚8 mm / 10係数±4.5 mm / 45# steel。10%は最新の正則化なし解から開始し、30%は完了した10%の最良実行可能形状から開始した継続法です。局所解であり、大域最適解ではありません。10%・30%は元形状での校正比率で、計算中に維持する比率ではありません。</p>'
    body+='<p>J_total=(高さ線形傾向除去後RMS_ppm/100)² + λ Var_radial(t)/(1 mm)²。半径方向dr/Rで均等に積分し、実形状49頂点・48線分の上面と固定背面の差を使います。面積重み、平均厚み・傾斜・曲率罰則は加えていません。</p>'
    body+='<p>最適化は主材Sensors2024で行いました。感度材Ma2015は同一形状の前進評価であり、Ma2015に対して最適化した形状ではありません。</p>'
    body+=f'<p>固定λ：10%={weights()["10"]:.17g}、30%={weights()["30"]:.17g}。SLSQPの総目的収束判定ftol=1e-9、各run最大120反復。RMS&lt;100 ppmによる終了条件はありません。</p>'
    body+='<h2>断面と厚み</h2>'+image('01_profiles_and_thickness.png')+ftable(rows)
    body+='<h2>同一精密メッシュでの磁場比較</h2><p>全3形状・両材質で同一の基準メッシュ、h=.25、次数4、L=4.8 m、ROI積分192×192、非線形許容値1e-11を使用。変形写像を含む静磁場方程式を解き、変形がゼロの固定ROIで物理座標と重みを一致させました。別途、各物理形状を独立再メッシュして照合しています。</p>'+image('02_ROI_fields_common_mesh.png')+image('03_residual_ppm_comparison.png')
    body+='<h2>履歴・停止・トレードオフ</h2>'+image('04_optimization_history.png')+image('05_tradeoff_and_convergence.png')+ftable(timings)
    body+='<p>10%の検証時間には非正則化形状の共通精密メッシュ再評価も含みます。30%ではその基準結果を再利用します。環境は既存NGSolve専用venvを再利用し、インストール時間は含めていません。</p>'
    body+='<p>停止は既存設定の総目的関数を渡したSLSQPによるものです。最適化用メッシュでの箱制約への射影勾配も以下に記録します。厳密な停留点や大域最適性を保証するものではありません。</p>'+ftable(stations)
    body+='<p>上の積み上げ棒は各run自身のλでの目的値です。異なるλの合計値だけで優劣を判定せず、同じλを全形状へ適用した次の表も参照してください。</p>'+ftable(cross)
    body+='<h2>全体磁場</h2><p>全体磁場図は独立した物理メッシュ上の解を使用しています。共通基準メッシュの保存解を変形補正なしに評価したものではありません。</p>'+image('06_meridional_field_comparison.png')
    body+='<h2>数値確認と限界</h2><p>厚み項は2点Gauss積分と全10係数の中心差分で検証。総目的の随伴勾配も独立な磁場差分で確認しています。元のゼロ・負肉厚時の全run失敗規則を維持しました。背面z=-8 mm、磁石z=-18〜-8 mm、外周厚8 mm、固定ROI H25を変更せず、製造CADは変更していません。</p>'
    body+='<p>厚み分散は平均厚みの一様変化を罰せず、上下面が同時に動く場合の共通変形も抑えません。現モデルは背面・外周を固定しています。材質主ケースSensors2024と感度ケースMa2015は保証上下限ではありません。有限空気領域をKelvin境界と無条件に同等とは扱いません。</p>'
    body+='<pre>'+html.escape(json.dumps({'10':phases['10']['numerical_convergence'],'30':phases['30']['numerical_convergence'],'common_precision_checks_10':phases['10']['common_precision_checks'],'common_precision_checks_30':phases['30']['common_precision_checks']},indent=2))+'</pre></html>'
    (OUT/'H25_radial_variance_regularization_report.html').write_text(body,encoding='utf-8')
    print(json.dumps({'comparison':rows,'timing':timings,'images':len(list(OUT.glob('*.png'))),'wall_s':time.perf_counter()-start},indent=2),flush=True)

if __name__=='__main__':build()
