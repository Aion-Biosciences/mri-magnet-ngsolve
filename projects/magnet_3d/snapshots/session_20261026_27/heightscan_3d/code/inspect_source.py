"""Short saved-field/geometry inspection before volume integration."""
from common import *
import argparse
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source',required=True);a=ap.parse_args();S=Path(a.source)
    setup();t=time.perf_counter();cfg=read(S/'config/case3d.json')
    magnets=[s for s in cfg['layout']['solids'] if s['name'].startswith('mag_')]
    top=max(v[1] for s in magnets for v in s['vertices_mm']);main_top=max(v[1] for s in magnets if s['name'] in ('mag_left','mag_right') for v in s['vertices_mm'])
    heights=np.arange(8,51,2,dtype=float);pts=np.c_[heights*0,heights*0,top+heights]
    rows=[];fields={}
    for tag in ['same_mesh_p4_L480','coarse_p3_L480','boundary_p3_L960']:
        with ng.TaskManager():
            f=AirField(S,tag);fields[tag]=f.vector(pts)
            if tag=='same_mesh_p4_L480':
                faces=[]
                for L in (100,160,240,320,420):
                    u=np.linspace(-L,L,int(2*L/10)+1);z=np.linspace(top+.000001,top+L,int(L/10)+1)
                    U,V=np.meshgrid(u,u,indexing='ij');U2,Z=np.meshgrid(u,z,indexing='ij')
                    for name,p in [('top',np.c_[U.ravel(),V.ravel(),np.full(U.size,top+L)]),
                                   ('x+',np.c_[np.full(U2.size,L),U2.ravel(),Z.ravel()]),
                                   ('x-',np.c_[np.full(U2.size,-L),U2.ravel(),Z.ravel()]),
                                   ('y+',np.c_[U2.ravel(),np.full(U2.size,L),Z.ravel()]),
                                   ('y-',np.c_[U2.ravel(),np.full(U2.size,-L),Z.ravel()])]:
                        b=f.norm(p)
                        faces.append({'half_width_mm':L,'z_top_mm':top+L,'face':name,'sample_max_mT':float(b.max()*1000),'samples':len(b)})
                dump(ROOT/'results/domain_face_probe.json',faces)
            emit('inspection_case',tag=tag,points=f.points,field_evaluation_s=f.eval_s)
        del f
    for i,h in enumerate(heights):
        b=fields['same_mesh_p4_L480'][i];bn=float(np.linalg.norm(b));lo=bn-HALF_B_T
        r={'height_above_top_mm':float(h),'absolute_z_mm':float(top+h),'Bx_mT':float(b[0]*1000),'By_mT':float(b[1]*1000),'Bz_mT':float(b[2]*1000),'center_B_mT':bn*1000,'center_frequency_kHz':bn*GAMMA_HZ_PER_T/1000,'lower_B_mT':lo*1000,'upper_B_mT':(bn+HALF_B_T)*1000,'unbounded_upper_free_space':lo<=0}
        for tag in ['coarse_p3_L480','boundary_p3_L960']:
            r[tag+'_center_mT']=float(np.linalg.norm(fields[tag][i])*1000)
        rows.append(r)
    csvwrite(ROOT/'results/center_field_inspection.csv',rows)
    manifest=[]
    for rel in ['config/case3d.json']+[f'runs/{tag}/{name}' for tag in fields for name in ('mesh.vol','potential.sol','result.json')]:
        p=S/rel;manifest.append({'path':rel,'bytes':p.stat().st_size,'sha256':sha(p)})
    out={'source':str(S),'adopted_tag':'same_mesh_p4_L480','depth_mm':80,'magnet_count':len(magnets),'inner_count':42,'top_mm':top,'main_magnet_top_mm':main_top,'top_definition':'Maximum z of every actual permanent-magnet vertex, including highest inner row','height_samples_mm':heights.tolist(),'absolute_z_samples_mm':(top+heights).tolist(),'gamma_Hz_per_T':GAMMA_HZ_PER_T,'frequency_half_width_Hz':10000,'field_half_width_mT':HALF_B_T*1000,'gamma_source':'NIST 2022 CODATA proton gyromagnetic ratio in MHz/T: https://physics.nist.gov/cuu/pdf/wall_2022.pdf','proposed_physical_domain':'All accessible air above the horizontal plane z=top, all x,y; computational boxes expanded until positive bands do not clip upper/lateral faces. No old ellipse restriction.','source_hashes':manifest,'magnet_geometry':magnets,'steel_geometry':[s for s in cfg['layout']['solids'] if s['name']=='steel'],'elapsed_s':time.perf_counter()-t,'rows':rows}
    dump(ROOT/'config/inspection.json',out)
    emit('inspection_complete',top_mm=top,main_top_mm=main_top,absolute_z_range_mm=[float(pts[0,2]),float(pts[-1,2])],unbounded_heights=[r['height_above_top_mm'] for r in rows if r['unbounded_upper_free_space']],elapsed_s=time.perf_counter()-t)
    print(json.dumps([{k:r[k] for k in ['height_above_top_mm','center_B_mT','unbounded_upper_free_space']} for r in rows]),flush=True)
if __name__=='__main__':main()
