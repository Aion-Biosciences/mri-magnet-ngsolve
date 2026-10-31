"""Matched ROI/accuracy comparison; raw RMS is the first performance metric."""
import csv,hashlib,json
from pathlib import Path
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];out=Path(__file__).parent/'output';out.mkdir(exist_ok=True)
read=lambda p:json.loads(p.read_text())
summaries=[];rows=[];first=None
for depth in (60,80,100):
 R=P/'runs'/f'opt_shift3mm_depth{depth}_z40_20261031_v1';s=read(R/'output/FINAL_SUMMARY.json')
 assert s['complete'] and read(R/'validation/deliverables_QA.json')['passed']
 t=read(R/'config/geometry_template.json');spec=read(R/'config/experiment.json')
 identity=dict(angles=spec['initial_x_rad'],bounds=spec['angle_bounds_rad'],ROI=t['ROI'],objective=t['optimization_objective'],centers=t['geometry_mm']['inner_centers_xz_mm'])
 if first is None:first=identity
 assert identity==first
 summaries.append(s)
 for label,order,m,vol in [('initial',4,s['initial'],s['volume_mm3']['initial']),('final',4,s['final_p4'],s['volume_mm3']['final']),('final_p5',5,s['final_p5'],s['volume_mm3']['final'])]:
  rows.append(dict(depth_mm=depth,stage=label,order=order,raw_RMS_ppm=m['total_RMS_ppm'],detrended_RMS_ppm=m['residual_RMS_ppm'],mean_mT=m['mean_mT'],gradient_norm_T_m=m['gradient_norm_T_m'],J=m['J'],
   gradient_weight=m['gradient_weight'],inner_mm3=vol['inner_mm3'],outer_mm3=vol['outer_mm3'],yoke_mm3=vol['yoke_mm3'],
   termination=s['termination']['reason'],iterations=s['iterations'],optimization_ended_with_error=s['optimization_ended_with_error']))
with (out/'depth_comparison.csv').open('w',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
finals=[q for q in rows if q['stage']=='final'];raw_best=min(finals,key=lambda q:q['raw_RMS_ppm']);J_best=min(finals,key=lambda q:q['J'])
fig,axes=plt.subplots(2,2,figsize=(11,8),layout='constrained')
for ax,key,title,unit in [(axes[0,0],'raw_RMS_ppm','Raw RMS (includes gradient)','ppm'),(axes[0,1],'detrended_RMS_ppm','Detrended RMS','ppm'),(axes[1,0],'mean_mT','Volume mean |B|','mT'),(axes[1,1],'gradient_norm_T_m','Fitted 3D gradient norm','T/m')]:
 for label,color in [('initial','#9aafbf'),('final','#27658f')]:
  values=[q[key] for q in rows if q['stage']==label];xx=np.arange(3)+(-.18 if label=='initial' else .18)
  bars=ax.bar(xx,values,width=.34,label=label,color=color)
  ax.bar_label(bars,fmt='%.3g',padding=3,fontsize=8)
 ax.set(xticks=np.arange(3),xticklabels=['60 mm','80 mm','100 mm'],ylabel=unit,title=title);ax.grid(axis='y',alpha=.2);ax.margins(y=.18)
 if key=='mean_mT':ax.axhline(28,ls='--',color='#ac5d55',lw=1,label='hard28mT')
 if key=='gradient_norm_T_m':ax.axhline(1,ls=':',color='#ac5d55',lw=1,label='soft1T/m');ax.set_ylim(0,max(1.15,ax.get_ylim()[1]))
 ax.legend(fontsize=8)
stops='; '.join(f"{s['depth_mm']:g} mm: {s['iterations']} iterations"+(' (numerical stop)' if s['optimization_ended_with_error'] else '') for s in summaries)
fig.suptitle('3x3 mm magnets shifted +z2 mm | same z40 ROI, initial angles and p4 accuracy\n'+stops,fontsize=11)
fig.savefig(out/'depth_comparison.png',dpi=170);plt.close(fig)
result=dict(complete=True,rows=rows,raw_RMS_primary=True,lowest_raw_RMS_depth_mm=raw_best['depth_mm'],lowest_J_depth_mm=J_best['depth_mm'],
 identical_initial_angles_and_ROI=True,independent_checks_all_passed=True,objective_weight=4.562227340614752e-5,
 caveats=['Three independent local optimization attempts; iteration limit is not convergence','Unequal achieved iterations and numerical stops are disclosed; these are validated candidates, not certified converged optima','All depths include outer magnets and yoke; volume changes with depth','Raw RMS is the primary reported indicator, while the original composite objective remains unchanged'],
 summaries=summaries)
(out/'SWEEP_SUMMARY.json').write_text(json.dumps(result,indent=2)+'\n')
lines=['3x3mm magnets +z2mm,5 segments,ROI full15x10x3mm center(0,0,40)mm. Same initial28 angles and fixed lambda.',
 'All final values below: coldp4,scale1.3,outer+-480mm,49152 volume points.']
for q in finals:lines.append(f"Depth{q['depth_mm']}mm: rawRMS{q['raw_RMS_ppm']:.3f}ppm,detrended{q['detrended_RMS_ppm']:.3f}ppm,mean{q['mean_mT']:.6f}mT,gradient{q['gradient_norm_T_m']:.6f}T/m,J={q['J']:.12g};{q['termination']}")
lines.append(f"Lowest raw RMS:depth{raw_best['depth_mm']}mm;lowest compositeJ:depth{J_best['depth_mm']}mm. No global-optimum certification.")
lines.append(stops+'. Unequal achieved iteration counts; numerical-stop candidates are independently validated best feasible fields only.')
(out/'RESULTS.txt').write_text('\n'.join(lines)+'\n')
print(json.dumps(dict(complete=True,final_rows=finals,lowest_raw_RMS_depth_mm=raw_best['depth_mm'],lowest_J_depth_mm=J_best['depth_mm'],output=str(out))))
