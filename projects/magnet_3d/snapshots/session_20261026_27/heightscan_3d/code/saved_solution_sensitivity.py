from sphere_volume import *
inp=read(ROOT/'config/inspection.json')
for tag,name in [('coarse_p3_L480','p3_L480_64x192_dz0p25_airtrace'),('boundary_p3_L960','p3_L960_64x192_dz0p25_airtrace')]:
    calculate(inp['source'],tag,64,192,.25,name)
