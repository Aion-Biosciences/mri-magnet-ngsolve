"""Isolated FEMM CLI/Lua forward verification; never uses COM or source models."""
from pathlib import Path
import json,time,subprocess,os,argparse
import numpy as np
import axisym as a
ROOT=a.BASE/'diagnosis'

def lua_path(p):return str(p).replace('\\','/')

def run_femm(mode='disk',boundary='finite',L=3840.,h=1.,layers=7,H=40.,far_h=None,case_name=None,output_root=None,roi_mesh=None,collect_only=False):
    tag=f'femm_{mode}_{boundary}_L{L:g}_h{h:g}_n{layers}_H{H:g}'
    if far_h is not None:tag+=f'_air{far_h:g}'
    if roi_mesh is not None:tag+=f'_roi{roi_mesh:g}'
    dest=(Path(output_root) if output_root else a.BASE/'candidate_femm' if case_name else ROOT)/tag;dest.mkdir(parents=True,exist_ok=True)
    if (dest/'result.json').exists():return json.loads((dest/'result.json').read_text())
    case=a.BASE/'inputs'/(case_name or 'D80_H40_flat')
    bh,mur,hc=a.material_data(case/'initial_model.fem')
    R=40.;face=np.array([[0.,0.],[R,0.]])
    if case_name:
        ref=json.loads((case/'reference.json').read_text());assert H==ref['H_mm'] and mode=='steel';R=ref['radius_mm']
        profile=np.genfromtxt(case/'profile.csv',names=True,delimiter=',');face=np.c_[profile['r_mm'],profile['front_z_mm']]
        assert len(face)==49 and np.all(np.diff(face[:,0])>0) and face[0,0]==0 and face[-1,0]==R and abs(face[-1,1])<1e-12 and np.all(face[:,1]>-5)
    axis_front=float(face[0,1])
    roi_h=.25*h if roi_mesh is None else roi_mesh
    if mode=='disk':mur=1.
    s=['newdocument(0)','mi_probdef(0,"millimeters","axi",1e-10,0,30,0)','mi_smartmesh(1)',
       'mi_addmaterial("Air",1,1,0,0,0,0,0,1,0,0,0,0,0)',
       f'mi_addmaterial("Magnet",{mur},{mur},{hc},0,0,0,0,1,0,0,0,0,0)',
       'mi_addmaterial("Steel",1,1,0,0,0,0,0,1,0,0,0,0,0)',
       'mi_addboundprop("A_zero",0,0,0,0,0,0,0,0,0)']
    s += [f'mi_addbhpoint("Steel",{b:.17g},{v:.17g})' for b,v in bh]
    nodes=set()
    def node(p):
        if p not in nodes:s.append(f'mi_addnode({p[0]},{p[1]})');nodes.add(p)
    def line(p,q,mesh,bc=''):
        node(p);node(q);s.extend([f'mi_addsegment({p[0]},{p[1]},{q[0]},{q[1]})',f'mi_selectsegment({(p[0]+q[0])/2},{(p[1]+q[1])/2})',f'mi_setsegmentprop("{bc}",{mesh},0,0,0)','mi_clearselected()'])
    def label(p,mat,mesh,mag=0,external=False):
        s.extend([f'mi_addblocklabel({p[0]},{p[1]})',f'mi_selectlabel({p[0]},{p[1]})',f'mi_setblockprop("{mat}",0,{mesh},"",{mag},0,1)'])
        if external:s.append('mi_attachouterspace()')
        s.append('mi_clearselected()')
    near=1.5*R if boundary in ('iabc','annulus') else 90.
    line((0,-15),(R,-15),.5*h);line((R,-15),(R,-5),.5*h)
    line((R,-5),(0,-5),.5*h);line((R,-5),tuple(face[-1]),.3*h)
    for p,q in zip(face[:0:-1],face[-2::-1]):line(tuple(p),tuple(q),.3*h)
    line((0,H-4),(8,H-4),roi_h);line((8,H-4),(8,H+4),roi_h);line((8,H+4),(0,H+4),roi_h)
    line((0,-near),(near,-near),3*h);line((near,-near),(near,near),3*h);line((near,near),(0,near),3*h)
    label((R/2,-10),'Magnet',.5*h,90);label((R/2,-2.5),'Steel' if mode=='steel' else 'Air',.5*h)
    label((2,H),'Air',roi_h);label(((R+near)/2,0),'Air',2*h)
    if boundary in ('finite','graded'):
        line((0,-L),(L,-L),L/6,'A_zero');line((L,-L),(L,L),L/6,'A_zero');line((L,L),(0,L),L/6,'A_zero')
        shells=[]
        if boundary=='graded':
            rad=near*2
            while rad<L:
                shells.append(rad)
                for p,q in [((0,-rad),(rad,-rad)),((rad,-rad),(rad,rad)),((rad,rad),(0,rad))]:line(p,q,rad/60)
                rad*=2
            for lo,hi in zip([near]+shells,shells+[L]):label(((lo+hi)/2,0),'Air',lo/60)
        else:label((.7*L,0),'Air',L/6)
        limits=sorted([-L,-near,-15,-5,axis_front,H-4,H+4,near,L]+shells+[-r for r in shells])
    elif boundary=='annulus':
        for rad,bc in [(96,''),(192,'A_zero')]:
            node((0,-rad));node((0,rad));s += [f'mi_addarc(0,{-rad},0,{rad},180,1)',f'mi_selectarcsegment({rad},0)',f'mi_setarcsegmentprop(1,"{bc}",0,0)','mi_clearselected()']
        label((80,0),'Air',2*h);label((144,0),'Air',2*h,external=True)
        s.append('mi_defineouterspace(0,192,96)');limits=[-192,-96,-near,-15,-5,axis_front,H-4,H+4,near,96,192]
    else:
        # FEMM's installed, official open boundary builder constructs ALL rings/BCs.
        s.append(f'mi_makeABC({layers},{L},0,0,0)')
        label((.88*L,0),'Air',2*h if far_h is None else far_h)
        limits=[-L,-near,-15,-5,axis_front,H-4,H+4,near,L]
    for lo,hi in zip(limits[:-1],limits[1:]):line((0,lo),(0,hi),(roi_h if H-4<=lo and hi<=H+4 else .5*h if -15<=lo and hi<=0 else 2*h if -near<=lo and hi<=near else max(abs(lo),abs(hi))/120 if boundary=='graded' else L/6),'A_zero')
    path=lua_path(dest)
    s += [f'mi_saveas("{path}/model.fem")',f'f=openfile("{path}/before_solve","w");write(f,"1");closefile(f)','mi_analyze(1)',f'f=openfile("{path}/after_solve","w");write(f,"1");closefile(f)','mi_loadsolution()','mo_smooth("on")']
    points=np.genfromtxt(case/'femm_192.csv',names=True,delimiter=',')
    if not case_name:points['z_mm']+=H-40
    np.savetxt(dest/'points.txt',np.c_[points['r_mm'],points['z_mm']],fmt='%.17g')
    s += [f'fi=openfile("{path}/points.txt","r")',f'fo=openfile("{path}/field.csv","w")','write(fo,"Br_T,Bz_T\n")',f'for k=1,{len(points)} do','r=read(fi,"*n");z=read(fi,"*n")','aa,br,bz=mo_getpointvalues(r,z)','write(fo,format("%.17g,%.17g\n",br,bz))','end','closefile(fi);closefile(fo)',f'fo=openfile("{path}/axis.csv","w")','write(fo,"z_mm,Br_T,Bz_T\n")']
    for z in [25,40,60,H]:s += [f'aa,br,bz=mo_getpointvalues(0,{z})',f'write(fo,format("{z},%.17g,%.17g\n",br,bz))']
    s += ['closefile(fo)',f'fo=openfile("{path}/mesh.txt","w");write(fo,mo_numnodes()," ",mo_numelements());closefile(fo)','mo_close()','mi_close()','quit()']
    # Lua 4 format strings must contain escaped newline, not a physical LF.
    (dest/'run.lua').write_text('\n'.join(x.replace('\n','\\n') for x in s),encoding='ascii')
    if collect_only:
        assert all((dest/name).exists() for name in ['after_solve','model.ans','field.csv','axis.csv','mesh.txt','process.json'])
        process=json.loads((dest/'process.json').read_text());pid=process['pid'];wall=(dest/'mesh.txt').stat().st_mtime-process['started']
    else:
        start=time.perf_counter();si=subprocess.STARTUPINFO();si.dwFlags|=subprocess.STARTF_USESHOWWINDOW;si.wShowWindow=0
        proc=subprocess.Popen([r'C:\femm42\bin\femm.exe',f'-lua-script={path}/run.lua','-windowhide'],cwd=dest,startupinfo=si,creationflags=0x00004000)
        (dest/'process.json').write_text(json.dumps({'pid':proc.pid,'started':time.time(),'command':'dedicated CLI Lua, no COM'}))
        rc=proc.wait(timeout=1200);wall=time.perf_counter()-start;pid=proc.pid
        if rc or not (dest/'field.csv').exists():raise RuntimeError(f'FEMM failed rc={rc}, {dest}')
    vals=np.genfromtxt(dest/'field.csv',names=True,delimiter=',');axis=np.genfromtxt(dest/'axis.csv',names=True,delimiter=',');center=abs(axis[-1]['Bz_T'])
    metrics,resid=a.fit_metrics(points,vals['Br_T'],vals['Bz_T'],center,H)
    out={'tag':tag,'mode':mode,'boundary':boundary,'L_mm':L,'h':h,'far_air_mesh_mm':far_h,'roi_mesh_mm':roi_h,'layers':layers,'H_mm':H,'metrics':metrics,'axis':[list(row) for row in axis],'wall_s':wall,'mesh_solve_s':(dest/'after_solve').stat().st_mtime-(dest/'before_solve').stat().st_mtime,'nodes_elements':(dest/'mesh.txt').read_text(),'pid':pid,'timing_basis':'saved timestamps after dispatcher pause' if collect_only else 'live perf_counter'}
    if case_name:
        import hashlib
        out.update(case_name=case_name,profile_sha256=hashlib.sha256((case/'profile.csv').read_bytes()).hexdigest(),profile_vertices_mm=face.tolist(),points_sha256=hashlib.sha256((dest/'points.txt').read_bytes()).hexdigest(),native_readback='mo_smooth on; center from same solution; exact192x192 original physical points/weights')
    np.savez_compressed(dest/'field.npz',r_mm=points['r_mm'],z_mm=points['z_mm'],weight_mm3=points['weight_mm3'],Br_T=vals['Br_T'],Bz_T=vals['Bz_T'],Bmag_T=np.hypot(vals['Br_T'],vals['Bz_T']),residual_ppm=resid)
    if mode=='disk':
        zs=axis['z_mm']*.001;analytic=a.MU0*hc/2*((zs+.015)/np.sqrt((zs+.015)**2+.04**2)-(zs+.005)/np.sqrt((zs+.005)**2+.04**2));out['analytic_T']=analytic.tolist();out['analytic_error_ppm']=((axis['Bz_T']/analytic-1)*1e6).tolist()
    (dest/'result.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:out[k] for k in ['tag','metrics','wall_s','nodes_elements']}),flush=True);return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mode',default='disk');p.add_argument('--boundary',default='finite');p.add_argument('--L',type=float,default=3840.);p.add_argument('--h',type=float,default=1.);p.add_argument('--layers',type=int,default=7);p.add_argument('--H',type=float,default=40.);p.add_argument('--far-h',type=float);args=p.parse_args();run_femm(args.mode,args.boundary,args.L,args.h,args.layers,args.H,args.far_h)
