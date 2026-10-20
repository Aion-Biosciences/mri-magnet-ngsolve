from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Ellipse
from shape_adjoint import face_map
import axisym as a
def main():
    root=a.BASE;c=json.loads((root/'study/conditions.json').read_text(encoding='utf-8'));u,M=face_map();p=np.array(c['initial_p_mm']);r=50*u;z=M@p
    fig,(ax,info)=plt.subplots(1,2,figsize=(13,5.8),gridspec_kw={'width_ratios':[1.2,1]},layout='constrained')
    x=np.r_[-r[::-1],r[1:]];front=np.r_[z[::-1],z[1:]]
    ax.fill_between(x,-8,front,color='#c5d9dd',alpha=.8);ax.plot(x,front,color='#166c77',lw=2,label='Initial: perfectly flat, all coefficients zero')
    ax.plot([-50,50],[-8,-8],color='#344955',lw=1.5);ax.hlines(0,-54,54,color='.5',ls=':',label='Outer-front reference z=0')
    for edge in [-50,50]:ax.plot([edge,edge],[-8,0],color='#344955')
    ax.add_patch(Rectangle((-50,-18),100,10,fc='#edb3ac',ec='#9c5e58'));ax.text(0,-13,'N40: +z magnetization',ha='center',va='center')
    ax.add_patch(Ellipse((0,18),50,3,fc='#e6b42b',ec='#8c6814',alpha=.6));ax.annotate('Fixed spheroid ROI\nD50 mm / T3 mm',(22,18),(31,35),arrowprops={'arrowstyle':'->'},ha='center')
    ax.annotate('',(0,0),(0,18),arrowprops={'arrowstyle':'<->','color':'#8c6814'});ax.text(-3,9,'H18 mm',rotation=90,ha='right',color='#8c6814')
    ax.annotate('',(-50,-23),(50,-23),arrowprops={'arrowstyle':'<->'});ax.text(0,-25,'Magnet and pole diameter 100 mm',ha='center',va='top')
    ax.set(xlabel='Signed radius (mm)',ylabel='z (mm)',xlim=(-60,60),ylim=(-32,43));ax.set_aspect('equal');ax.grid(alpha=.15);ax.legend(loc='upper left',fontsize=9)
    info.axis('off')
    lines=['D50 / H18: flat-start optimization',f"Fixed lambda = {c['fixed_lambda']:.17g}",'Fixed inherited lambda; zero variance is not recalibrated.','',
           'J = (RMS_ppm / 100)^2 + lambda Var_dr(t)/(1 mm)^2',
           'Thickness variance: uniform dr/R; no area weighting.',
           'Actual face: 49 nodes / 48 straight segments.','',
           'Pole back: z = -8 mm; outer-front: z = 0 mm.',
           'Magnet: z = -18 .. -8 mm. Initial thickness basis: 8 mm.',
           '10 shape coefficients, each in [-4.5, +4.5] mm.',
           'Zero / negative thickness: fatal run failure.',
           'Nonpositive field gradient; no center-field floor.','',
           'Primary steel: Sensors2024; sensitivity: Ma2015.',
           'SLSQP total-objective ftol = 1e-9; maxiter = 120.',
           'No RMS < 100 ppm stopping rule.','',
           'Compare flat / prior D45 / final at the SAME D50 ROI.',
           'Search L=4.8 m; final L=9.6 m, check 19.2 m.',
           'CAD unchanged; result is a local constrained solution.']
    for i,line in enumerate(lines):info.text(0,1-i*.044,line,fontsize=13 if i==0 else 9.3,weight='bold' if i in [0,1] else 'normal',va='top')
    fig.savefig(root/'deliverables/00_d50_h18_conditions.png',dpi=180);plt.close(fig)
if __name__=='__main__':main()
