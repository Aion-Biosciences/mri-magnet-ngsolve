import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Ellipse
import axisym as a
from study_d100 import T,H,R,BOX
out=a.BASE/'deliverables';out.mkdir(exist_ok=True)
fig,axs=plt.subplots(1,2,figsize=(13,6.3),gridspec_kw={'width_ratios':[1.45,1]},layout='constrained')
ax=axs[0];ax.add_patch(Rectangle((-R,-T-10),2*R,10,fc='#da7b7b',ec='#572d2d'));ax.add_patch(Rectangle((-R,-T),2*R,T,fc='#b5cddd',ec='#355a72'));ax.add_patch(Ellipse((0,H),10,3,fc='#f8d775',ec='#99700b'))
ax.axhline(0,color='.35',ls='--',lw=1);ax.axvline(0,color='.5',ls=':',lw=1)
ax.text(0,-T-5,'N40 / 10 mm / magnetization +z',ha='center',va='center',fontsize=9);ax.text(0,-T/2,f'45# steel / initial flat thickness {T:g} mm',ha='center',va='center',fontsize=9)
ax.annotate('',(57,H),(57,0),arrowprops={'arrowstyle':'<->','color':'#273e50'});ax.text(60,H/2,f'H = {H:g} mm',rotation=90,va='center');ax.plot([4,57],[H,H],color='.4',lw=.8)
ax.annotate('',(R,-T-15),(-R,-T-15),arrowprops={'arrowstyle':'<->'});ax.text(0,-T-19,f'Magnet and pole diameter = {2*R:g} mm',ha='center',fontsize=10)
ax.text(-49,2,'Initial / outer front reference: z = 0 (fixed)',fontsize=9);ax.annotate(f'Fixed ROI center (0, {H:g})',(1,H),(-36,H+8),arrowprops={'arrowstyle':'->'},fontsize=10)
for r in [-35,35]:ax.annotate('',(r,-T-1),(r,-T-9),arrowprops={'arrowstyle':'->','color':'#7c2222','lw':2})
ax.set(xlim=(-56,67),ylim=(-T-23,H+14),xlabel='Signed radial section coordinate (mm)',ylabel='z (mm)',title='D100 / H25 / T8: axisymmetric initial geometry');ax.set_aspect('equal');ax.grid(alpha=.15)
ax=axs[1];ax.add_patch(Ellipse((0,H),10,3,fc='#f8d775',ec='#99700b'));ax.axvline(0,color='.4',ls=':');ax.axhline(H,color='.4',ls=':');ax.scatter([0],[H],color='#273e50',s=25)
ax.annotate('',(5,H-2.2),(-5,H-2.2),arrowprops={'arrowstyle':'<->'});ax.text(0,H-2.7,'ROI diameter 10 mm',ha='center');ax.annotate('',(6,H+1.5),(6,H-1.5),arrowprops={'arrowstyle':'<->'});ax.text(6.4,H,'3 mm',rotation=90,va='center')
ax.set(xlim=(-6.5,7.5),ylim=(H-3.4,H+3),xlabel='Signed radial section coordinate (mm)',ylabel='z (mm)',title='Fixed oblate ellipsoidal ROI');ax.set_aspect('equal');ax.grid(alpha=.15)
fig.suptitle(f'Flat {T:g} mm start | 10 coefficients in +/-{BOX:g} mm | heat treatment unknown',fontsize=14)
fig.text(.5,.01,f'Only ROI height changed H30 to H25; front reference z=0 fixed. Pole back z = {-T:g} mm; magnet z = {-T-10:g} to {-T:g} mm. Finite air L = 4.8 / 9.6 m.',ha='center',fontsize=9)
fig.savefig(out/'conditions_D100_H25_T8.png',dpi=180);plt.close(fig)
