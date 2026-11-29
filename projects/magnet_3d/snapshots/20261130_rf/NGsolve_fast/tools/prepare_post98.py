"""Prepare plotting code only; numerical jobs and source results remain untouched."""
from pathlib import Path
P=Path(__file__).resolve().parents[1]
S=P/'runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1'
R=P/'runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1'
s=(S/'code/plot24.py').read_text(encoding='utf8')
s=s.replace('24 inner angles','27 inner angles').replace('60 inner5mm +20 inner3mm','60 inner5mm +36 inner3mm')
s=s.replace("fig,axs=plt.subplots(1,3,figsize=(15,5.8))","fig,axs=plt.subplots(2,2,figsize=(14,10));axs=axs.ravel()")
s=s.replace("for ax,y in zip(axs,[0,14.5,29]):","for ax,y in zip(axs,[0,5.5,18,30]):")
s=s.replace("Three independent depth groups. y = -14.5 / -29 mm share the +14.5 / +29 mm angles. All strengths = 1.","5 mm: 5 x 12 mm, 2.5 mm gaps. 3 mm: 6 x 10 mm, 2 mm gaps; absent at y = 0. Front/back shared.")
s=s.replace("('middle','adjacent_pair','end_pair')[i%3]","(('middle','adjacent_pair','end_pair') if d['section_side_mm']==5 else ('inner_pair','middle_pair','outer_pair'))[i%3]")
(R/'code/plot27.py').write_text(s,encoding='utf8')
(R/'source/previous_summary.json').write_bytes((S/'output/FINAL_SUMMARY.json').read_bytes())
print('Prepared 98-magnet figures; no numerical work or plot generation yet.')
