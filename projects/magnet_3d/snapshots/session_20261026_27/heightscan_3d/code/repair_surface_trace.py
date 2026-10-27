from sphere_volume import *
inp=read(ROOT/'config/inspection.json')
for old,nr,na,dz in [('coarse32x96_dz0p5',32,96,.5),('medium64x192_dz0p25',64,192,.25),('fine96x288_dz0p125',96,288,.125)]:
    calculate(inp['source'],'same_mesh_p4_L480',nr,na,dz,old+'_airtrace',reuse=ROOT/'results'/old/'Bnorm_T.npy')
