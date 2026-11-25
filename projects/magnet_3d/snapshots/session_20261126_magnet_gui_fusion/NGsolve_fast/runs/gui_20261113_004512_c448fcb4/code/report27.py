"""Local Japanese report from the recovered, independently verified 98-magnet run."""
from pathlib import Path
import csv,datetime,hashlib,json,textwrap
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.font_manager import FontProperties
from PIL import Image
import fitz
R=Path(__file__).resolve().parents[1];O=R/'output';D=O/'pdf';D.mkdir(exist_ok=True)
read=lambda p:json.loads(p.read_text(encoding='utf8'))
utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
dt=datetime.datetime.fromisoformat
b=read(R/'best_feasible.json');opt=read(R/'optimization_summary.json');pipe=read(R/'pipeline_summary.json')
iv=read(R/'validation/initial_field.json');cfg=read(R/'results/final_p5/case3d.json');ev=read(O/'evaluation.json')
checks={k:read(R/'validation'/f'final_{k}.json') for k in ('p5','ROI_quadrature')}
assert pipe['numerical_pipeline_complete'] and all(v['passed'] for v in checks.values())
assert cfg['physical_magnet_count']==98 and len(cfg['design_variables'])==27 and not cfg['outer_variable_indices']
old=read(R/'source/previous_summary.json');events=[json.loads(s) for s in (R/'logs/optimization.jsonl').read_text().splitlines()]
its=[v for v in events if v['event']=='iteration'];grads=[v for v in events if v['event']=='gradient_complete'];fields=list({v['label']:v for v in events if v['event']=='field_complete'}.values())
def stats(v):return dict(count=len(v),min_s=float(min(v)),median_s=float(np.median(v)),max_s=float(max(v))) if v else None
perf=dict(field=stats([v['host_s'] for v in fields]),gradient=stats([v['seconds'] for v in grads]),iteration=stats([v['iteration_s'] for v in its]),extra_boundary_fields=sum(v['extra_field_evaluations'] for v in grads),scope='Actual H100 case; not a controlled H100/RTX5090 speed comparison.')
rows=list(csv.DictReader((R/'logs/GPU_usage.csv').open(encoding='utf8')));v=[r for r in rows if not r['error']]
times=[dt(r['utc']) for r in v];u=np.array([float(r['gpu_percent']) for r in v]);m=np.array([float(r['memory_used_MiB'])/1024 for r in v]);minutes=np.array([(t-times[0]).total_seconds()/60 for t in times])
mask=np.array([dt(opt['start_utc'])<=t<=dt(opt['end_utc']) for t in times])
gpu=dict(samples=len(v),errors=len(rows)-len(v),max_sample_gap_s=float(max(np.diff([t.timestamp() for t in times]))),peak_memory_GiB=float(m.max()),optimization_mean_percent=float(u[mask].mean()) if mask.any() else None,scope='Whole device; 5-second sampling. CPU geometry and sensitivity stages can have low GPU utilization.')
gpu.update(first_sample_utc=v[0]['utc'],last_sample_utc=v[-1]['utc'],start_lag_from_pipeline_s=(times[0]-dt(pipe['start_utc'])).total_seconds(),end_lag_to_pipeline_s=(dt(pipe['end_utc'])-times[-1]).total_seconds())
fig,axs=plt.subplots(2,1,figsize=(12,6),sharex=True);fig.subplots_adjust(left=.09,right=.97,top=.88,bottom=.14,hspace=.22)
axs[0].plot(minutes,u,lw=.65);axs[0].set(ylabel='GPU utilization [%]',ylim=(0,105));axs[1].plot(minutes,m,lw=.8);axs[1].set(ylabel='Memory [GiB]',xlabel='Minutes since validation launch')
stage_colors={'optimization':('#6da9dc','Optimization'),'final_cold':('#6bbd92','Cold check'),'final_p5':('#e2ad52','p5 check'),'final_outer':('#b38dcc','Outer boundary')}
for ax in axs:
    ax.grid(alpha=.2)
    for step in pipe['steps']:
        if step['name'] in stage_colors:
            color,label=stage_colors[step['name']]
            x=(dt(step['start_utc'])-times[0]).total_seconds()/60
            end=(dt(step['end_utc'])-times[0]).total_seconds()/60
            ax.axvspan(x,end,color=color,alpha=.15,label=label)
            ax.axvline(x,color='gray',lw=.6,ls=':')
axs[0].legend(loc='upper center',ncol=4,fontsize=9,framealpha=.9)
fig.suptitle('H100 80GB | 98 magnets / 27 angles / fixed outer16deg');fig.savefig(O/'GPU_usage.png',dpi=180);plt.close(fig)
initial=iv['initial_GPU']['metrics'];final=b['result']['metrics'];geom=checks['p5']['geometry'];now=utc()
timing=dict(prepared_utc=read(R/'prepared.json')['utc'],report_utc=now,optimization_start_utc=opt['start_utc'],optimization_end_utc=opt['end_utc'],optimization_s=opt['elapsed_s'],optimization_wall_s=(dt(opt['end_utc'])-dt(opt['start_utc'])).total_seconds(),initial_field_s=iv['initial_GPU']['host_elapsed_s'],pipeline_steps=pipe['steps'],pipeline_wall_s=(dt(pipe['end_utc'])-dt(pipe['start_utc'])).total_seconds(),preparation_to_report_s=(dt(now)-dt(read(R/'prepared.json')['utc'])).total_seconds())
S=dict(run=R.name,selected=b['label'],initial_p4=initial,selected_p4=final,independent_p5=checks['p5']['metrics'],optimization=opt,validation=checks,geometry=geom,ROI=cfg['ROI'],geometry_contract=cfg['geometry_contract'],material_assumptions=cfg['material_assumptions'],variable_names=cfg['variable_names'],angles_deg=np.rad2deg(b['q']).tolist(),initial_q_rad=read(R/'config/initial_angles.json')['q'],physical_magnet_count=98,variable_count=27,performance=perf,timing=timing,GPU=gpu,constraint_margins=dict(mean_mT=final['mean_mT']-28,gap_mm=geom['minimum_noncontact_gap_mm']-.5,steel_mm=geom['remaining_yoke_mm']-3),center_axis=dict(p5=ev['datasets']['p5']['center'],p4_p5_comparison=ev['p4_p5_axis_comparison'],definition=ev['gradient_definition']),previous_comparison=dict(run=old['run'],selected=old['selected'],p4=old['selected_p4'],inner_volume_old_mm3=21240,inner_volume_new_mm3=21240,scope='Identical geometry/materials; previous ROI36 versus current ROI40. Cross-ROI metrics are not a fair design ranking. Current initial/final comparison uses the same ROI40.'),validation_reuse=read(R/'source/validation_inheritance.json'),omitted_new_checks=['separate cold-p4','outer-domain enlargement','nonlinear Taylor'],numerical_validation_complete=True,visual_QA_pending=True,global_optimum_certified=False,manufacturability_certified=False,NGSolve_threads=4,BLAS_threads=1)
(O/'FINAL_SUMMARY.json').write_text(json.dumps(S,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
metrics=[('mean_mT','平均 |B| [mT]'),('total_RMS_ppm','傾斜込み RMS [ppm]'),('residual_RMS_ppm','傾斜除去 RMS [ppm]'),('gradient_norm_T_m','3D fit 傾斜 [T/m]'),('J','目的関数 J')]
with (O/'design_comparison.csv').open('w',newline='',encoding='utf8') as f:
    w=csv.writer(f);w.writerow(['case','magnets','variables','inner_volume_mm3',*[k for k,_ in metrics]])
    for name,count,n,volume,mv in [('previous98_ROI36_p4',98,27,21240,old['selected_p4']),('new98_initial_p4',98,27,21240,initial),('new98_selected_p4',98,27,21240,final),('new98_independent_p5',98,27,21240,checks['p5']['metrics'])]:w.writerow([name,count,n,volume,*[mv[k] for k,_ in metrics]])
F=FontProperties(fname='C:/Windows/Fonts/msgothic.ttc');plt.rcParams.update({'pdf.fonttype':42,'axes.unicode_minus':False})
pdfpath=D/'magnet98_3mm6seg_ROI40_report.pdf';pages=[];figures=[]
JST=datetime.timezone(datetime.timedelta(hours=9))
jst=lambda t:dt(t).astimezone(JST).strftime('%Y-%m-%d %H:%M:%S JST')
duration=lambda s:f'{int(s//3600)}時間{int(s%3600//60)}分{s%60:.0f}秒'
def txt(f,x,y,s,size=10,**kw):return f.text(x,y,s,fontproperties=F,fontsize=size,color='#20354d',va='top',**kw)
def page(title,subtitle='',landscape=False):
    f=plt.figure(figsize=(11.6929,8.2677) if landscape else (8.2677,11.6929),facecolor='white');txt(f,.07,.955,'磁石設計 / 計算報告書',9);txt(f,.07,.922,title,19)
    if subtitle:txt(f,.07,.884,subtitle,10)
    return f
def lines(f,s,y=.84,width=49,size=10,spacing=.026):
    for para in s.split('\n'):
        for line in textwrap.wrap(para,width=width,replace_whitespace=False,drop_whitespace=False) or ['']:txt(f,.075,y,line,size);y-=spacing
        y-=spacing*.25
    return y
def table(f,headers,rows,box,size=9,widths=None):
    ax=f.add_axes(box);ax.axis('off');t=ax.table(cellText=rows,colLabels=headers,cellLoc='right',colLoc='center',bbox=[0,0,1,1],colWidths=widths);t.auto_set_font_size(False)
    for (i,j),c in t.get_celld().items():
        c.get_text().set_fontproperties(F);c.get_text().set_fontsize(size);c.set_edgecolor('#d6e0eb');c.set_linewidth(.4)
        if i==0:c.set_facecolor('#e6edf5')
        if j==0:c.get_text().set_ha('left')
def finish(pdf,f,title):
    n=len(pages)+1;txt(f,.07,.045,'奥行70 mm / 98磁石・27角度 / 外側16度固定 / ROI中心40 mm',8);txt(f,.92,.045,str(n),8,ha='right');pdf.savefig(f,dpi=200);plt.close(f);pages.append(dict(number=n,title=title))
def imagepage(pdf,title,name,caption):
    p=O/name;im=Image.open(p);w,h=im.size;land=w/h>1.35;f=page(title,'採用した保存場・実形状から作成',land);asp=(w/h)/(f.get_figwidth()/f.get_figheight());fw=min(.9,.66*asp);fh=fw/asp
    ax=f.add_axes([(1-fw)/2,.19+(.66-fh)/2,fw,fh]);ax.imshow(im);ax.axis('off');lines(f,caption,y=.16,width=75 if land else 54,size=9,spacing=.025 if land else .021);figures.append(dict(name=name,SHA256=hashlib.sha256(p.read_bytes()).hexdigest()));finish(pdf,f,title)
stop={'iteration_limit':'30反復上限（最適化の収束は未認定）','SLSQP_converged':'SLSQP停止基準を満足（大域最適性は未認定）'}.get(opt['stop_reason'],opt['stop_reason'])
with PdfPages(pdfpath,metadata={'Title':'3 mm角磁石の6分割・下段追加：ROI40再最適化報告書','Author':'NGsolve_fast'}) as pdf:
    f=page('同一配置でROI高さ40 mmへ再最適化','98磁石 / 27変数 / H100 80GB / 旧成果を保持した独立run')
    lines(f,f'採用評価：{b["label"]}\n停止理由：{stop}\n反復数：{opt["iterations"]}、追加場評価数：{opt["attempted_field_evaluations"]}\n初期・採用解は同一ROI、同じp4精度で比較しています。',y=.835,size=11)
    table(f,['指標','初期p4','採用p4','独立p5'],[[label,*[f'{mv[k]:.7g}' for mv in (initial,final,checks['p5']['metrics'])]] for k,label in metrics],[.075,.47,.85,.21],9,[.34,.22,.22,.22])
    lines(f,f'初期比：J {100*(final["J"]/initial["J"]-1):+.2f}%、傾斜込みRMS {100*(final["total_RMS_ppm"]/initial["total_RMS_ppm"]-1):+.2f}%。\n独立p5・ROI積分確認に合格。既存の重複検証は再利用。\n求解の収束と最適化の収束は区別します。大域最適性は未認定です。',y=.42)
    lines(f,f'最適化開始：{jst(opt["start_utc"])}\n最適化終了：{jst(opt["end_utc"])}\n最適化本体：{duration(timing["optimization_wall_s"])}\n検証・場出力を含む計算パイプライン：{duration(timing["pipeline_wall_s"])}\n準備開始から本書生成時点：{duration(timing["preparation_to_report_s"])}',y=.25,spacing=.024)
    finish(pdf,f,'主要結果')
    f=page('形状と初期値','x：左右、y：奥行、z：高さ。中央ヨーク上面をz=0とします。')
    rows=[['5 mm角磁石','N40、5×5×12 mm、60個'],['5 mm角の奥行','5分割、間隙2.5 mm×4、全長70 mm'],['3 mm角磁石','N40、3×3×10 mm、36個'],['3 mm角の奥行','6分割、間隙2 mm×5、全長70 mm'],['3 mm角の中心y','±6 / ±18 / ±30 mm（y=0には存在しない）'],['3 mm角上段','x=±4.0、z=19.75 mm'],['3 mm角中段','x=±3.8、z=15.00 mm（前回配置を維持）'],['3 mm角追加下段','x=±3.8、z=10.25 mm'],['外側2個','N35H、30×20×70 mm、16度に固定'],['ヨーク','厚さ11.5 mm、円弧R30、スリットなし']]
    table(f,['項目','条件'],rows,[.075,.41,.85,.43],9,[.29,.71])
    lines(f,'初期角度は直前98磁石・ROI36モデルの独立検証済みeval_0033を使用。\n27角度をそのまま移植しました。形状・材料・角度範囲・精度は同一で、ROI中心高さだけ36から40 mmへ移動します。\n位置は固定し、内側の形状と磁化を一緒に回転します。左右鏡映・前後共有、強度1、27角度、範囲±180度。',y=.35)
    finish(pdf,f,'形状・初期値')
    f=page('評価量と数値精度')
    lines(f,'ROI：楕円体体積、全径15×15×3 mm、中心(0,0,40) mm。\nJ = 傾斜除去後分散 / 平均|B|²\n    + 4.562227340614752e-5 × ||g||² / (1 T/m)²\n傾斜込みRMS = std(|B|) / mean(|B|) × 10⁶ ppm\n傾斜除去RMS = std(3D一次fit残差) / mean(|B|) ×10⁶ ppm\n1 T/mはsoft目標であり、超過による不適格判定はしません。',size=11)
    lines(f,'平均磁場28 mT以上、非接触間隙0.5 mm以上、外側接触端と底面の鉛直距離3 mm以上を維持。\nN40 Br=1.279843943536132 T、N35H Br=1.210 T、比透磁率1.05。非線形鉄材ma2015/vacuum_c1を継承。\nFP64 GPU組立・求解、NGSolve4 threads、BLAS1、1 worker。求解残差1e-12、数値対称性ガード1e-12は変更なし。',y=.56)
    lines(f,f'今回は新ROI初期場・必要な27変数随伴勾配・CPU/GPU接線行列を確認。前回の27変数座標・磁化対応と2刻みTaylorは同一実装の検証結果として再利用し、新規実行していません。\nCPU/GPU接線の相対Frobenius差：{iv["native_CPU_GPU_tangent"]["relative_Frobenius"]:.3e}。',y=.31)
    finish(pdf,f,'評価・精度')
    imagepage(pdf,'採用配置：等縮尺3D','geometry_3d.png','内側5 mm角60個＋3 mm角36個、外側2個。内側3 mm角の分割面と5 mm角の分割面は一致しません。')
    imagepage(pdf,'実際の断面と磁化','magnetization_sections.png','y=0では3 mm角は間隙です。ほかの断面で内側・中間・最外の3 mm角角度を表示。負のy側は前後共有です。')
    imagepage(pdf,'磁場分布と磁束線','full_field_flux.png','独立p5保存場、y=0。|B|は対数色スケール。磁束線は(Bx,Bz)の断面投影で、表示密度は磁束量ではありません。')
    imagepage(pdf,'ROI内の磁場と傾斜除去残差','ROI_uniformity_sections.png','上下の各行は共通色尺度。下段は3D体積一次fitを差し引いた残差で、元の磁場均一度とは別です。')
    axis=S['center_axis']['p5'];near=ev['p4_p5_axis_comparison']['near2_30']
    imagepage(pdf,'中心Z軸の磁場と局所勾配','center_axis_field_gradient.png',f'ROI中心|B|={axis["B_mT"]:.6f} mT、d|B|/dz={axis["direct_gradient_T_m"]:.6f} T/m。体積fit傾斜とは別の量。近磁石z2～30 mmのp4/p5最大差は{near["maximum_field_delta_mT"]:.3g} mT、{near["maximum_gradient_delta_T_m"]:.3g} T/mで、局所ピークは未認証。')
    f=page('独立検証と幾何制約')
    table(f,['確認','判定','非線形残差','J相対差'],[[k,'合格',f'{checks[k]["nonlinear_relative_residual"]:.3e}',f'{checks[k]["delta"]["J_relative"]:.3e}'] for k in ('p5',)],[.075,.67,.85,.15],10,[.18,.15,.32,.35])
    lines(f,f'p5：ゼロ初期場から独立再計算し、採用p4と比較。\nROI積分：16×20×40、24×30×60、32×40×80。\n別途cold-p4・外境界拡大・Taylorは今回は省略。前回の合格は今回の直接検証とは区別しています。\n採用解の最小非接触間隙：{geom["minimum_noncontact_gap_mm"]:.9f} mm\n外側接触端の鉛直残厚：{geom["remaining_yoke_mm"]:.9f} mm\n平均磁場の下限余裕：{S["constraint_margins"]["mean_mT"]:.6f} mT',y=.61)
    lines(f,'全回転角の幾何下限は0.507359 mm、0.5 mm制約に対する余裕は約0.00736 mmです。数値上の非接触は確認していますが、製造公差・接着層・保持具の余裕を保証するものではありません。\n温度特性、不可逆減磁、加工性、大域最適性は未認証です。',y=.35)
    finish(pdf,f,'独立検証')
    imagepage(pdf,'固定ヨーク端部の接触形状','yoke_arc_detail.png','真円弧R30と磁石の接触端を一致させ、微小な外縁段差を設けません。表示の鉛直残厚は曲面法線方向の局所肉厚とは異なります。')
    f=page('最終角度','単位deg、強度は1。外側16度は固定値です。')
    table(f,['左右ペア・奥行群','採用角度 [deg]'],[[n.replace('theta_',''),f'{a:.8f}'] for n,a in zip(cfg['variable_names'],np.rad2deg(b['q']))],[.075,.25,.85,.60],8.5,[.72,.28])
    lines(f,'r0/r1/r2：下/中/上段、x0/x1：中央寄り/外側。\n5 mm角：middle / adjacent / ends = |y| 0 /14.5 /29 mm。\n3 mm角：inner_pair / middle_pair / outer_pair = |y| 6 /18 /30 mm。\n角度0は左向き（−x）。左側 Br=(-Br cosθ,0,-Br sinθ)。\n右側は形状角度と磁化Mzの符号を反転し、Mxは同方向。',y=.22,size=8.5,spacing=.018,width=72)
    finish(pdf,f,'角度')
    f=page('前回との比較と所要時間')
    table(f,['指標','前回ROI36 p4','今回ROI40 p4'],[[label,f'{old["selected_p4"][k]:.7g}',f'{final[k]:.7g}'] for k,label in metrics],[.075,.63,.85,.20],9,[.40,.30,.30])
    lines(f,'寸法・中心位置・材質を固定し、角度を再最適化した同じモデルです。内側体積21,240 mm³。前回ROI36と今回ROI40は評価位置が異なるため直接順位付けできません。初期対最終は同一ROI40の比較です。',y=.59)
    def stattext(k):return f'{perf[k]["median_s"]:.1f}秒（{perf[k]["min_s"]:.1f}～{perf[k]["max_s"]:.1f}）' if perf[k] else '該当なし'
    lines(f,f'初期場：{timing["initial_field_s"]:.1f}秒。\n通常場評価の中央値：{stattext("field")}\n感度計算の中央値：{stattext("gradient")}\n最適化1反復の中央値：{stattext("iteration")}\n境界差分用の追加場評価：{perf["extra_boundary_fields"]}回。\nGPU平均使用率：{gpu["optimization_mean_percent"] or 0:.1f}%、最大メモリ{gpu["peak_memory_GiB"]:.2f} GiB。',y=.43)
    lines(f,'CPU形状生成・残差・感度を含む実測です。前回と同型H100ですがROIと角度が異なり、GPU単体の高速化倍率は算定しません。再現はconfig、model27.py、motion27.py、pipeline27.py、環境構築記録と回収manifestを参照してください。',y=.19,size=9,spacing=.023,width=55)
    finish(pdf,f,'比較・時間')
    imagepage(pdf,'GPU使用率とメモリ','GPU_usage.png',f'5秒間隔、{gpu["samples"]}標本、取得エラー{gpu["errors"]}件、最大標本間隔{gpu["max_sample_gap_s"]:.2f}秒。GPU使用率だけで数値進捗を判定しません。')
(D/'PDF_manifest.json').write_text(json.dumps(dict(file=pdfpath.name,pages=pages,figure_sources=figures,SHA256=hashlib.sha256(pdfpath.read_bytes()).hexdigest(),render_QA_pending=True),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
render=D/'rendered';render.mkdir(exist_ok=True)
with fitz.open(pdfpath) as doc:
    for i,p in enumerate(doc):p.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False).save(render/f'page_{i+1:02}.png')
(O/'REPORT.txt').write_text('\n'.join([f'採用：{b["label"]} / {stop}',*[f'{label}：{initial[k]:.9g} -> {final[k]:.9g}' for k,label in metrics],f'最適化本体：{duration(timing["optimization_wall_s"])}','製造公差・不可逆減磁・大域最適性は未認証。']),encoding='utf8')
print(json.dumps({'PDF':str(pdfpath),'pages':len(pages),'visual_QA_pending':True,'selected':b['label']}),flush=True)
