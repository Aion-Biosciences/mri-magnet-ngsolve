import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Ellipse
import axisym as a

out=a.BASE/'deliverables';out.mkdir(exist_ok=True)
fig,axs=plt.subplots(1,2,figsize=(13,6),gridspec_kw={'width_ratios':[1.45,1]},layout='constrained')
ax=axs[0];ax.add_patch(Rectangle((-50,-15),100,10,fc='#da7b7b',ec='#572d2d'));ax.add_patch(Rectangle((-50,-5),100,5,fc='#b5cddd',ec='#355a72'));ax.add_patch(Ellipse((0,35),10,3,fc='#f8d775',ec='#99700b'))
ax.axhline(0,color='.35',ls='--',lw=1);ax.axvline(0,color='.5',ls=':',lw=1)
ax.text(0,-10,'N40 magnet / 10 mm / magnetization +z',ha='center',va='center',fontsize=9);ax.text(0,-2.5,'45# steel / initial flat thickness 5 mm',ha='center',va='center',fontsize=9)
ax.annotate('',(57,35),(57,0),arrowprops={'arrowstyle':'<->','color':'#273e50'});ax.text(60,17.5,'H = 35 mm',rotation=90,va='center');ax.plot([4,57],[35,35],color='.4',lw=.8)
ax.annotate('',(50,-20),(-50,-20),arrowprops={'arrowstyle':'<->'});ax.text(0,-24,'Magnet and pole diameter = 100 mm',ha='center',fontsize=10)
ax.text(-49,2,'Outer front reference: z = 0 (fixed)',fontsize=9);ax.annotate('Fixed ROI center (0, 35)',(1,35),(-35,43),arrowprops={'arrowstyle':'->'},fontsize=10)
for r in [-35,35]:ax.annotate('',(r,-6.2),(r,-13.8),arrowprops={'arrowstyle':'->','color':'#7c2222','lw':2})
ax.set(xlim=(-56,67),ylim=(-28,49),xlabel='Signed radial section coordinate (mm)',ylabel='z (mm)',title='D100 / H35: axisymmetric initial geometry');ax.set_aspect('equal');ax.grid(alpha=.15)
ax=axs[1];ax.add_patch(Ellipse((0,35),10,3,fc='#f8d775',ec='#99700b'));ax.axvline(0,color='.4',ls=':');ax.axhline(35,color='.4',ls=':');ax.scatter([0],[35],color='#273e50',s=25)
ax.annotate('',(5,32.8),(-5,32.8),arrowprops={'arrowstyle':'<->'});ax.text(0,32.3,'ROI diameter 10 mm',ha='center');ax.annotate('',(6,36.5),(6,33.5),arrowprops={'arrowstyle':'<->'});ax.text(6.4,35,'3 mm',rotation=90,va='center')
ax.set(xlim=(-6.5,7.5),ylim=(31.6,38),xlabel='Signed radial section coordinate (mm)',ylabel='z (mm)',title='Fixed oblate ellipsoidal ROI');ax.set_aspect('equal');ax.grid(alpha=.15)
fig.suptitle('Flat 5 mm start | 10 coefficients in +/-3 mm | heat treatment unknown',fontsize=14)
fig.text(.5,.01,'Computational air lies outside this view: near radius 112.5 mm; outer L = 4.8 m, sensitivity L = 9.6 m. Pole back z = -5 mm.',ha='center',fontsize=9)
fig.savefig(out/'conditions_D100_H35.png',dpi=180);plt.close(fig)
