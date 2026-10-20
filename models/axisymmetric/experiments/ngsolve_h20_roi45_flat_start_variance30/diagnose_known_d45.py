import json
from validate_d45 import *
rows=[]
for label in known_params():
 for mat,prefix in MATERIALS:
  for lo,hi in [('medium','fine'),('fine','order5')]:
   lt=label+'_'+prefix+'_'+lo;ht=label+'_'+prefix+'_'+hi
   low=load(ROOT/'results'/lt/'result.json');high=load(ROOT/'results'/ht/'result.json')
   delta=high['metrics']['192']['rms_ppm']-low['metrics']['192']['rms_ppm'];fd=differences(arrays(lt),arrays(ht))
   rows.append({'case':label,'material':mat,'check':lo+' to '+hi,'RMS_change_ppm':delta,'residual_map_ppm':fd['residual_ppm'],'passed':abs(delta)<.01 and fd['residual_ppm']<.02})
for row in rows:print(json.dumps(row),flush=True)
