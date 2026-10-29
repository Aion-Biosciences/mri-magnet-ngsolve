from pathlib import Path
import json, collections
W=Path(__file__).resolve().parent
names=['A80_main20x20_inner18_yoke12_3D_depth60_ROIz40_initial_20261029','A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz40_mean28_20261029','A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz35_mean28_fromz40_20261029','catalog_main20x20_3D_20261029','D05_axis_z30_50_20261029','gpu_handoff_build_20261029']
allrows=[]
for name in names:
 p=W/name; rows=[{'relative':str(f.relative_to(p)).replace('\\','/'),'bytes':f.stat().st_size} for f in p.rglob('*') if f.is_file()]
 allrows.append({'name':name,'files':rows})
 c=collections.Counter();b=collections.Counter()
 for x in rows:
  top=x['relative'].split('/')[0];c[top]+=1;b[top]+=x['bytes']
 print(json.dumps({'name':name,'count':len(rows),'bytes':sum(x['bytes'] for x in rows),'top':[{'name':k,'count':c[k],'bytes':b[k]} for k in c],'large':sorted(rows,key=lambda r:r['bytes'],reverse=True)[:4]},ensure_ascii=False))
(W/'git_inventory_20261029.json').write_text(json.dumps(allrows,indent=2),encoding='utf-8')
