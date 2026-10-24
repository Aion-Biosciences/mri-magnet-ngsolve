"""Compare previously saved central-line CSVs. No FEM reevaluation."""
from pathlib import Path
import os,json,time
R=Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(R/'.mplconfig')
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
def main():
    start=time.perf_counter()
    prev=json.loads((R/'inputs/previous_results_summary.json').read_text())
    initial=json.loads((R/'results/initial_objective.json').read_text())
    best=json.loads((R/'checkpoints/best.json').read_text())
    paths=['inputs/previous_results_final_central_line_recovered.csv','results/initial_central_line_recovered.csv','results/final_central_line_recovered.csv']
    names=['Untilted yoke12:24 magnets','Tilt10 + wedges initial magnetization','Tilt10 + wedges re-optimized']
    records=[prev['final'],initial,best]
    fig,axes=plt.subplots(1,2,figsize=(12,4.8),layout='constrained')
    for i,(path,label,rec) in enumerate(zip(paths,names,records)):
        a=np.genfromtxt(R/path,names=True,delimiter=',');sel=(a['z_mm']>=34)&(a['z_mm']<=70)
        axes[0].plot(a['z_mm'][sel],1000*a['B_native_T'][sel],color=f'C{i}',label=label)
        axes[0].plot(rec['z_mm'],rec['B_native_T']*1000,'o',color=f'C{i}')
    axes[0].set(xlabel='z at x=0 (mm)',ylabel='|B| (mT)',title='Upper stationary branch; native FEM saved samples')
    axes[0].legend(fontsize=9);axes[0].grid(alpha=.25)
    colors=['C0','C1','C2'];heights=[r['z_mm'] for r in records]
    axes[1].bar(['Untilted best','Tilted initial','Tilted final'],heights,color=colors)
    for i,v in enumerate(heights):axes[1].text(i,v+.6,f'{v:.6f} mm',ha='center',fontsize=10)
    axes[1].set(ylabel='Candidate stationary height (mm)',ylim=(0,75),title='Fixed tilt/wedges and re-optimization separated')
    fig.suptitle('Only fixed main tilt10deg and same-steel wedges added; yoke12 and inner24 unchanged\nLocal solutions, not a proof of the globally highest stationary point')
    fig.savefig(R/'figures/previous_untilted_vs_tilt10.png',dpi=160,bbox_inches='tight',pad_inches=.12);plt.close(fig)
    out={'elapsed_s':time.perf_counter()-start,'source_files':paths,'no_FEM_evaluation':True}
    (R/'results/comparison_plot_timing.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out))
if __name__=='__main__':main()
