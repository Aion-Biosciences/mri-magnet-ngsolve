from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_depth62_z36_20261101_v1'
p=R/'code/adjoint.py';s=p.read_text()
s=s.replace('from design3d import build, valid','from design3d import build, valid, yoke_polygon, yoke_vertex_derivative, connection_tetrahedra')
a=s.index('    def solid_displacement(');b=s.index('    def make(',a)
s=s[:a]+'''    @staticmethod
    def fan_motion(points,poly,delta):
        center=np.array([0.,-.006]);out=np.zeros_like(points);assigned=np.zeros(len(points),bool)
        for k in range(6):
            l=(k+1)%6
            bary=(points-center)@np.linalg.inv(np.column_stack([poly[k]-center,poly[l]-center])).T
            mask=(bary.min(axis=1)>=-1e-8)&(bary.sum(axis=1)<=1+1e-8)&(~assigned)
            out[mask]=bary[mask]@np.stack([delta[k],delta[l]]);assigned[mask]=True
        assert assigned.all(),'Yoke point outside cross-sectional fan'
        return out

    def solid_displacement(self,name,xyz,direction=None,target=None):
        p=xyz[:,[0,2]]
        if name in self.inner:
            j,sign,index=self.inner[name]
            center=np.asarray(self.template['geometry_mm']['inner_centers_xz_mm'][index])*.001;q=p-center
            if target is None:return sign*direction[j]*np.column_stack([-q[:,1],q[:,0]])
            return q@self.rotate(sign*(target[j]-self.x[j])).T-q
        if name in self.cfg['outer_variables']:
            meta=self.cfg['outer_variables'][name];j=meta['variable'];alpha=self.x[j];W=.02;half=.04
            reflect=np.array([-1.,1.]) if meta['side']=='right' else np.ones(2);q=p*reflect
            if target is None:
                vel=np.column_stack([-(q[:,1]+W*np.sin(alpha)),q[:,0]+half-W*np.cos(alpha)])
                return direction[j]*vel*reflect
            new=target[j];origin=np.array([-half,-W*np.sin(alpha)]);new_origin=np.array([-half,-W*np.sin(new)])
            return ((q-origin)@self.rotate(new-alpha).T+new_origin-q)*reflect
        assert name=='steel'
        profiles=np.array([yoke_polygon(v) for v in self.x[27:]])*.001
        if target is None:delta=np.array([yoke_vertex_derivative(v)*direction[27+k] for k,v in enumerate(self.x[27:])])*.001
        else:delta=np.array([yoke_polygon(v) for v in target[27:]])*.001-profiles
        y=xyz[:,1]*1000;out=np.zeros_like(p);assigned=np.zeros(len(p),bool)
        for k,mask in enumerate((y<=-11+1e-8,(y>=-10-1e-8)&(y<=10+1e-8),y>=11-1e-8)):
            out[mask]=self.fan_motion(p[mask],profiles[k],delta[k]);assigned[mask]=True
        saved=self.cfg['layout']['solids'][0]['profiles_mm']
        for loidx,kind in ((1,0),(3,1)):
            ids=np.where(~assigned&(y>=saved[loidx]['y_mm']-1e-8)&(y<=saved[loidx+1]['y_mm']+1e-8))[0]
            verts,tets=connection_tetrahedra(saved[loidx],saved[loidx+1]);verts*=.001
            dv=np.zeros_like(verts);dv[1:7,0]=delta[kind,:,0];dv[1:7,2]=delta[kind,:,1]
            dv[8:14,0]=delta[kind+1,:,0];dv[8:14,2]=delta[kind+1,:,1]
            done=np.zeros(len(ids),bool)
            for tet in tets:
                v=verts[tet];bary=(xyz[ids]-v[0])@np.linalg.inv((v[1:]-v[0]).T).T
                mask=(bary.min(axis=1)>=-1e-7)&(bary.sum(axis=1)<=1+1e-7)&(~done)
                mapped=dv[tet[0]]+bary[mask]@(dv[tet[1:]]-dv[tet[0]])
                out[ids[mask]]=mapped[:,[0,2]];done[mask]=True
            assert done.all(),'Yoke point outside transition tetrahedra'
            assigned[ids]=True
        assert assigned.all(),'Unassigned yoke point'
        return out

'''+s[b:]
a=s.index('    def dbr(');b=s.index('\n\ndef residual_shape',a)
s=s[:a]+'''    def dbr(self,direction):
        d={}
        for name,(j,sign,index) in self.inner.items():
            b=np.asarray(self.cfg['magnets'][name]['Br_xyz_T'])
            d[name]=ng.CF(tuple(sign*direction[j]*np.array([-b[2],0,b[0]])))
        for name,meta in self.cfg['outer_variables'].items():
            j=meta['variable'];alpha=self.x[j];strength=np.linalg.norm(self.cfg['magnets'][name]['Br_xyz_T'])
            sign=-1 if meta['side']=='left' else 1
            d[name]=ng.CF(tuple(direction[j]*strength*np.array([-np.cos(alpha),0,sign*np.sin(alpha)])))
        return self.mesh.MaterialCF(d,default=ng.CF((0,0,0)))
'''+s[b:]
s=s.replace("elif j==9:","elif name in cfg['outer_variables'] and j==cfg['outer_variables'][name]['variable']:")
s=s.replace("alpha=motion.x[-1]","alpha=motion.x[j]").replace("name=='mag_left'","cfg['outer_variables'][name]['side']=='left'")
p.write_text(s)
p=R/'code/run_optimize_cpu.py';s=p.read_text().replace("outer_angle_deg=c['angles_deg'][-1]","outer_angles_deg=c['angles_deg'][27:]");p.write_text(s)
print('New run motion and outer-angle diagnostics updated')
