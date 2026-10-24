"""Plot local stationary profiles from existing CSV only; no FEM import or solve."""
import os,time,json
from pathlib import Path
R=Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(R/'.mplconfig')
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
def main():
    start=time.perf_counter();fig,axes=plt.subplots(2,2,figsize=(10,6.6),layout='constrained')
    records=[json.loads((R/'results/initial_objective.json').read_text()),json.loads((R/'checkpoints/best.json').read_text())]
    for col,(label,rec) in enumerate(zip(['initial','final'],records)):
        data=np.genfromtxt(R/'results'/f'{label}_central_line_recovered.csv',delimiter=',',names=True)
        dz=data['z_mm']-rec['z_mm'];sel=abs(dz)<=.6000001;z=dz[sel]
        axes[0,col].plot(z,(data['B_native_T'][sel]-rec['B_native_T'])*1e6,label='Native FEM')
        axes[0,col].plot(z,(data['B_fit_T'][sel]-rec['B_native_T'])*1e6,'--',label='Recovered fit')
        axes[1,col].plot(z,data['gz_native_h0p05_T_per_mm'][sel]*1e6,label='Native FEM, h=0.05 mm')
        axes[1,col].plot(z,data['gz_fit_T_per_mm'][sel]*1e6,'--',label='Recovered fit')
        axes[0,col].set_title(f'{label.capitalize()}: z0={rec["z_mm"]:.3f} mm; B0={rec["B_native_T"]*1000:.5f} mT')
        axes[0,col].set_ylabel('|B(z)| - |B(z0)| (microT)');axes[1,col].set_ylabel('d|B|/dz (microT/mm)')
        for ax in axes[:,col]:
            ax.axvline(0,color='k',lw=.7);ax.axhline(0,color='k',lw=.7);ax.set_xlabel('z - z0 (mm), x=0');ax.grid(alpha=.2);ax.legend(fontsize=8)
    fig.suptitle('Local vertical maximum: field curvature and sign reversal\nSaved native FEM profiles around fixed initial/final candidates; no additional optimization')
    fig.savefig(R/'figures/stationary_local_profiles.png',dpi=160);plt.close(fig)
    (R/'results/local_plot_timing.json').write_text(json.dumps(dict(elapsed_s=time.perf_counter()-start,source='existing initial/final_central_line_recovered.csv',new_field_evaluations=0)))
    print('Local profile PNG saved from existing CSV')
if __name__=='__main__':main()
