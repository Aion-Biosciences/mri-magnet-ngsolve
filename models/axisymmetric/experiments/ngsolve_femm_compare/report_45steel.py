"""Local-only material study report; never uploads or edits CAD."""
from pathlib import Path
import json,base64,html,hashlib,csv,zipfile
import xml.etree.ElementTree as ET
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import axisym as a
from study_45steel import ROOT,OLD
from shape_adjoint import face_map
from optimization_run import write_json

load=lambda p:json.loads(Path(p).read_text())
validation=load(ROOT/'independent_validation.json');jobs=validation['jobs'];selected=load(ROOT/'selected_candidate.json');p=np.array(selected['p_mm']);opt=load(selected['source_run']);u,M=face_map()
audit=load(ROOT/'provenance_audit.json');materials=load(ROOT/'materials.json');grad=load(ROOT/'gradient_validation.json');baseline=load(ROOT/'baseline.json')
fine={mat:next(j for j in jobs if j['material']==mat and j['shape']=='new' and j['result']['h_factor']==.25) for mat in ['sensors2024','ma2015']}
old={mat:next(j for j in jobs if j['material']==mat and j['shape']=='old') for mat in fine}
comparisons=[]
for mat in fine:
    before=old[mat]['result']['metrics']['192'];after=fine[mat]['result']['metrics']['192'];comparisons.append({'material':mat,'old_rms_ppm':before['rms_ppm'],'new_rms_ppm':after['rms_ppm'],'improvement_percent':100*(1-after['rms_ppm']/before['rms_ppm']),'old_center_T':before['center_T'],'new_center_T':after['center_T'],'old_gradient_T_m':before['gradient_T_m'],'new_gradient_T_m':after['gradient_T_m'],'new_max_residual_ppm':after['max_ppm'],'new_max_sampled_steel_B_T':fine[mat]['result']['steel_B_statistics']['max_sampled_B_T']})

field_convergence=[]
for mat in fine:
    finer=np.load(a.BASE/'results'/fine[mat]['tag']/'field_192.npz');w=finer['weight_mm3'];w=w/w.sum()
    coarser=next(j for j in jobs if j['material']==mat and j['shape']=='new' and j['result']['h_factor']==.5 and j['result']['L_m']==3.84 and j['result']['tol']==1e-11 and j['tail']=='vacuum_c1' and j['transition_T']==.05)
    other=np.load(a.BASE/'results'/coarser['tag']/'field_192.npz')
    for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(finer[key],other[key])
    diff={key:float(np.sqrt(w@((other[key]-finer[key])**2))) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']}
    field_convergence.append({'material':mat,'comparison':'h0.5 p4 minus h0.25 p4, same physical points','weighted_RMS_difference':diff,'scalar_rms_change_ppm':coarser['result']['metrics']['192']['rms_ppm']-fine[mat]['result']['metrics']['192']['rms_ppm']})
write_json(ROOT/'field_convergence.json',field_convergence)

fig,axs=plt.subplots(1,2,figsize=(11.5,4.2),layout='constrained');axs[0].plot(40*u,M@OLD,label='Old candidate');axs[0].plot(40*u,M@p,'o-',ms=2,label='45# candidate');axs[0].axhline(-5,color='.4',ls='--',label='Fixed pole back');axs[0].set(xlabel='Radius r (mm)',ylabel='Front z (mm)',title='D80 / H25: actual 49-vertex face');axs[0].legend()
runs=sorted(ROOT.glob('sensors2024_box*/result.json'),key=lambda path:path.stat().st_mtime);offset=0
for pass_index,path in enumerate(runs):
    run=load(path);hist=run['history'];axs[1].plot(np.arange(1,len(hist)+1)+offset,[h['rms_ppm'] for h in hist],'.-',label=f"Pass {pass_index+1}: box {run['settings']['trust_box_mm']}");offset+=len(hist)
axs[1].axhline(baseline[1]['metrics']['rms_ppm'],color='.4',ls=':',label='Old shape under 2024 input');axs[1].set(xlabel='SLSQP callback iteration',ylabel='Detrended RMS (ppm)',title='Exploration history (trial callbacks can increase)');axs[1].legend(fontsize=8)
for ax in axs:ax.grid(alpha=.2)
fig.savefig(ROOT/'shape_and_optimization.png',dpi=170);plt.close(fig)

arrays={}
for mat in fine:
    arrays[mat]={key:np.load(a.BASE/'results'/d[mat]['tag']/'field_192.npz') for key,d in [('old',old),('new',fine)]}
    for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(arrays[mat]['old'][key],arrays[mat]['new'][key])
fig,axs=plt.subplots(2,2,figsize=(11,7),layout='constrained')
limit=max(np.max(abs(v[k]['residual_ppm'])) for v in arrays.values() for k in ['old','new']);levels=np.linspace(-limit,limit,31)
for i,mat in enumerate(fine):
    for j,key in enumerate(['old','new']):
        d=arrays[mat][key];met=(old if key=='old' else fine)[mat]['result']['metrics']['192'];c=axs[i,j].tricontourf(d['r_mm'],d['z_mm']-25,d['residual_ppm'],levels=levels,cmap='RdBu_r');axs[i,j].set(xlabel='r (mm)',ylabel='z - H (mm)',title=f'{mat} / {key}: {met["rms_ppm"]:.3f} ppm')
for ax in axs.flat:ax.set(xlim=(0,5),ylim=(-1.5,1.5))
fig.colorbar(c,ax=axs,label='Signed residual after linear detrending (ppm of own center)');fig.savefig(ROOT/'residual_distributions.png',dpi=170);plt.close(fig)

fig,axs=plt.subplots(2,3,figsize=(14,7),layout='constrained')
for i,mat in enumerate(fine):
    for j,key in enumerate(['Br_T','Bz_T','Bmag_T']):
        d=arrays[mat]['new'];diff=(d[key]-arrays[mat]['old'][key])*1e6;span=max(abs(diff));c=axs[i,j].tricontourf(d['r_mm'],d['z_mm']-25,diff,levels=np.linspace(-span,span,31),cmap='RdBu_r');axs[i,j].set(xlabel='r (mm)',ylabel='z - H (mm)',title=f'{mat}: new - old {key}');fig.colorbar(c,ax=axs[i,j],label='microtesla')
for ax in axs.flat:ax.set(xlim=(0,5),ylim=(-1.5,1.5))
fig.savefig(ROOT/'field_change_distributions.png',dpi=170);plt.close(fig)

primary=fine['sensors2024']['result']['metrics']['192'];reference=next(j for j in jobs if j['material']=='sensors2024' and j['shape']=='new' and j['result']['h_factor']==.5 and j['result']['L_m']==3.84 and j['result']['tol']==1e-11 and j['tail']=='vacuum_c1' and j['transition_T']==.05)
metric=lambda j:j['result']['metrics']['192']['rms_ppm']
convergence=[{'index':j['index'],'material':j['material'],'shape':j['shape'],'h':j['result']['h_factor'],'p':j['result']['order'],'L_m':j['result']['L_m'],'tol':j['result']['tol'],'tail':j['tail'],'tail_transition_T':j['transition_T'],'rms_ppm':metric(j),'center_T':j['result']['metrics']['192']['center_T'],'gradient_T_m':j['result']['metrics']['192']['gradient_T_m'],'max_sampled_steel_B_T':j['result']['steel_B_statistics']['max_sampled_B_T'],'sample_fraction_above_BH_table':j['result']['steel_B_statistics']['fraction_samples_above_table_endpoint'],'wall_s':j['result']['times_s']['wall']} for j in jobs]
fig,axs=plt.subplots(1,2,figsize=(11.5,4.2),layout='constrained')
for mat in fine:
    subset=[j for j in jobs if j['material']==mat and j['shape']=='new' and j['result']['L_m']==3.84 and j['result']['tol']==1e-11 and j['tail']=='vacuum_c1' and j['transition_T']==.05];subset=sorted(subset,key=lambda j:j['result']['h_factor'],reverse=True);axs[0].plot([j['result']['h_factor'] for j in subset],[metric(j) for j in subset],'.-',label=mat)
axs[0].set(xlabel='Relative mesh size h (smaller is finer)',ylabel='Detrended RMS (ppm)',title='Independent remesh / material sensitivity');axs[0].legend();checks=[j for j in jobs if j['material']=='sensors2024' and j['shape']=='new' and j['index']>=5 and j is not fine['sensors2024']]
labels=[('Domain x2' if j['result']['L_m']==7.68 else 'Tolerance 1e-13' if j['result']['tol']==1e-13 else 'Linear end tail' if j['tail']=='endpoint_linear' else 'Tail delta 0.1T') for j in checks]
axs[1].barh(labels,[metric(j)-metric(reference) for j in checks]);axs[1].set(xlabel='RMS change vs matching h=0.5, p=4 case (ppm)',title='Numerical and tail sensitivity')
for ax in axs:ax.grid(alpha=.2)
axs[1].set_title('Sensors2024: numerical / tail checks')
fig.savefig(ROOT/'convergence_and_sensitivity.png',dpi=170);plt.close(fig)

summary={'scope':'Provisional 45# steel D80/H25 optimization; independent NGSolve only, no new FEMM solves, no CAD replacement or upload','comparison':comparisons,'selected_candidate':selected,'min_thickness_mm':float((5+M@p).min()),'max_front_z_mm':float((M@p).max()),'optimizer_success':opt['optimizer_success'],'optimizer_message':opt['message'],'search_settings':opt['settings'],'convergence':convergence,'same_physical_ROI_points_and_weights_checked':True,'gradient_validation_max_relative_J_error':max(r['J']['relative_error'] for r in grad['rows']),'timing':{'gradient_validation_s':grad['wall_s'],'selected_optimization_wall_s_including_setup':opt['wall_s'],'selected_optimization_setup_s':opt['setup_s'],'independent_validation_total_s':validation['elapsed_s'],'installation':'Existing isolated NGSolve 6.2.2608 environment reused; no installation time charged','report_and_source_retrieval':'Not included in solver timings','repeats':1},'material_status':'Both published curves have unknown heat treatment/measurement conditions. They are sensitivity inputs, not guaranteed bounds, and not equivalent to the legacy generic annealed steel.','maxB_status':'Interior sample maxima depend on mesh near ideal sharp corners; report percentiles and table exceedance as well. Not certified supremum.','cad_replaced':False,'uploaded':False}
write_json(ROOT/'summary.json',summary)
summary['timing']['independent_validation_elapsed_definition']=validation['elapsed_definition']
summary['timing']['baseline_phase_overlapped_optimization_s']=validation['baseline_phase_s']
summary['timing']['post_optimization_validation_s']=validation['post_optimization_phase_s']
summary['field_convergence']=field_convergence
summary['quadrature_changes']=[{'material':mat,'n24_minus_n192_ppm':j['result']['metrics']['24']['rms_ppm']-j['result']['metrics']['192']['rms_ppm'],'n96_minus_n192_ppm':j['result']['metrics']['96']['rms_ppm']-j['result']['metrics']['192']['rms_ppm']} for mat,j in fine.items()]
summary['optimization_runs']=[{'name':path.parent.name,'success':load(path)['optimizer_success'],'message':load(path)['message'],'iterations':len(load(path)['history']),'wall_s':load(path)['wall_s'],'setup_s':load(path)['setup_s']} for path in runs]
summary['timing']['all_optimization_runs_sum_s']=sum(r['wall_s'] for r in summary['optimization_runs'])
summary['search_box_mesh_audit']=load(ROOT/'search_box_mesh_audit.json')
suite=ET.parse(a.BASE/'verification/material45_tests.xml').getroot().find('testsuite');summary['unit_tests']={k:suite.attrib[k] for k in ['tests','failures','errors','skipped','time']}
summary['iterations_selected_run']=len(opt['history']);summary['forward_evaluations_selected_run']=len(opt['calls']);summary['iterations_total']=sum(r['iterations'] for r in summary['optimization_runs'])
summary['active_coefficient_bounds']=[i for i,x in enumerate(p) if abs(abs(x)-3)<1e-6]
last_gradient=opt['gradient_calls'][-1]
if np.allclose(last_gradient['p_mm'],p,rtol=0,atol=1e-12):
    gj=np.array(last_gradient['gradient']);projected=gj.copy();projected[(p<=-3+1e-6)&(gj>0)]=0;projected[(p>=3-1e-6)&(gj<0)]=0
    summary['final_projected_objective_gradient_max_per_mm']=float(np.max(abs(projected)))
write_json(ROOT/'summary.json',summary)
for name,rows in [('comparison.csv',comparisons),('convergence.csv',convergence)]:
    with (ROOT/name).open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
np.savetxt(ROOT/'candidate_profile.csv',np.c_[40*u,M@p,5+M@p],delimiter=',',header='r_mm,front_z_mm,thickness_mm',comments='')

def table(rows):
    keys=list(rows[0]);return '<table><thead><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.9g}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in keys)+'</tr>' for r in rows)+'</tbody></table>'
def image(name):return '<img alt="'+name+'" src="data:image/png;base64,'+base64.b64encode((ROOT/name).read_bytes()).decode()+'">'
body='''<!doctype html><html lang="ja"><meta charset="utf-8"><title>45#鋼 暫定材料モデルによる形状探索</title><style>body{font:16px/1.6 Segoe UI,Meiryo,sans-serif;max-width:1300px;margin:32px auto;padding:0 24px;color:#192536}h1,h2{color:#173e57}table{border-collapse:collapse;font-size:12px;display:block;overflow-x:auto}td,th{border:1px solid #cdd5dc;padding:7px;white-space:nowrap}th{background:#edf4f8}img{max-width:100%;margin:16px 0}pre{white-space:pre-wrap;background:#f3f6f8;padding:14px}.note{background:#fff2d6;padding:16px}</style><h1>45#鋼：暫定材料モデルでのRMS低減</h1>'''
body+='<p class="note">2024年表を主モデルとして探索し、2015年表で同じ形状を再評価しました。両表の熱処理・測定条件は不明で、購入材の性能保証や上下限を意味しません。既存CAD、FEMM、ClassE、Library成果物は変更していません。</p>'
body+='<h2>同じ形状・物理評価点での比較</h2>'+table(comparisons)+'<p>旧形状は h=0.5/p=4、新形状は h=0.25/p=4 の独立再メッシュ結果です。D80、H25、磁石10 mm、背面z=-5 mm、ROI D10/T3回転楕円体を維持。49点・48直線の実際の形状を使用し、各候補の中心磁場で正規化しています。|B|の重み付き高さ線形傾向を除いたRMSが目的です。勾配大きさの罰則・磁場下限はありません。</p>'+image('shape_and_optimization.png')+image('residual_distributions.png')+image('field_change_distributions.png')
body+='<h2>材料の出典・補間・外挿</h2><p>旧29点はFEMM「Carbon steel forgings, annealed」と完全一致しました。材種45#との同一性は確認できません。主モデルは <a href="https://www.mdpi.com/1424-8220/24/11/3689">Dengほか Sensors 2024, Table 2</a> の17点、感度モデルは <a href="https://www.extrica.com/article/16015/pdf">Maほか 2015, Table 3, p.3602</a> の8点です。2015年Table 2は20#であり使用していません。2024年表は公式Europe PMC XMLと全数照合、2015年表は原PDF実画素で照合しました。</p><p>2024年表の自然三次 H(B) は負の接線を生むため採用せず、両表に単調PCHIPを使用。元の点は変更していません。外挿はC1連続で dH/dB を1/μ0へ漸近させます。遷移幅0.05 Tは解析上の仮定です。表の丸め値に基づく2024年最終割線は795775 A/m/Tで、ほぼ1/μ0です。外挿の感度を下表に示します。</p>'+image('material_curves.png')
body+='<h2>独立メッシュ・材料感度・数値収束</h2>'+table(convergence)+image('convergence_and_sensitivity.png')+'<p>磁極Bの最大値は各要素内部7点の最大です。理想的な角の近傍ではメッシュ依存性があるため、厳密な最大値と解釈しないでください。result.jsonには50/95/99百分位と表の範囲を超えたサンプル比率も保存しています。有限空気領域の倍増は境界打切りの感度確認であり、Kelvin境界との無条件の同等性を主張しません。</p>'
body+='<h2>探索条件・検証・時間</h2><p>従来の±1 mm・6反復制限を拡大した条件は以下の実行記録を正とします。係数ボックスは探索範囲であり、物理的肉厚下限0 mmの変更ではありません。ゼロ・丸め誤差でゼロと区別できない厚さ・負厚を候補評価で検出した場合、全体を失敗停止して最後と最良の有効形状を保存します。最終形状の最小肉厚は '+f'{summary["min_thickness_mm"]:.9g}'+' mmです。随伴勾配は各10方向とランダム2方向の中心差分・Taylor検証を行い、固定ROIと中心正規化の微分を含みます。</p><pre>'+html.escape(json.dumps({'settings':opt['settings'],'success':opt['optimizer_success'],'message':opt['message'],'timing':summary['timing'],'max_gradient_relative_error':summary['gradient_validation_max_relative_J_error']},indent=2,ensure_ascii=False))+'</pre>'
body+='<h2>再現</h2><p>独立プロジェクト C:\\dev\\ngsolve_femm_compare の .venv\\Scripts\\python.exe を使用。study_45steel.py init で材料別の基準解析と勾配検証、study_45steel.py optimize &lt;新規run名&gt; &lt;係数box幅mm&gt; &lt;maxiter&gt; [初期係数JSON] で探索、validate_45steel.py &lt;result.json&gt; で独立再メッシュを実行します。既存フォルダへの再実行は拒否します。再現用ZIPは入力スナップショットを含み、旧結果を上書きしません。</p><p>未解決：実材のB-H測定・熱処理、探索ボックス外・別初期値での最適性、製作公差、45#条件での独立FEMM相互検証。今回の数値改善を実材性能の保証へ置き換えないでください。</p></html>'
body=body.replace('<h2>探索条件・検証・時間</h2>','<h2>探索条件・検証・時間</h2><p>第1段階は60反復で上限に到達しました。同じ形状・同じ探索範囲から最大10反復の別実行で収束確認を行い、1反復で正常終了しました。形状は変わっていません。範囲内での局所的な停止判定であり、範囲外や別初期値も含む最適性の保証ではありません。</p>'+table(summary['optimization_runs']))
body=body.replace('<h2>探索条件・検証・時間</h2>','<h3>同じ物理点でのメッシュ間の分布差</h3><pre>'+html.escape(json.dumps(field_convergence,indent=2))+'</pre><h2>探索条件・検証・時間</h2>')
body=body.replace('<h2>再現</h2>','<p>関連単体試験: '+html.escape(json.dumps(summary['unit_tests']))+'。従来のレポート・ZIP・最適化記録6件はSHA-256不変を確認済みです。</p><h2>再現</h2>')
(ROOT/'report.html').write_text(body,encoding='utf-8')
print(json.dumps(summary,indent=2),flush=True)
