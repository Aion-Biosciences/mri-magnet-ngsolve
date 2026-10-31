"""Check exact deformed material volumes and original physical constraints."""
import json
import numpy as np
import ngsolve as ng
from adjoint import Observation,GeometryMotion
from accelerated_solver import ROOT,load_case
from design3d import build,valid
from geometry3d import polygon_area
from forward3d import dump

def main():
    ng.SetNumThreads(1)
    with ng.TaskManager():
        mesh,fes,cfg,_,_=load_case('cold')
        obs=Observation(mesh,fes,cfg);motion=GeometryMotion(mesh,cfg,obs.elements)
        base_total=float(ng.Integrate(1,mesh));rows=[]
        # Exercise each independent shape direction using feasible exact rotations.
        for j in range(10):
            d=np.eye(10)[j];h=1e-4
            if not valid(motion.template,motion.x+h*d):h=-h
            assert valid(motion.template,motion.x+h*d)
            target=motion.x+h*d;new=build(motion.template,target)
            deformation=motion.make(target=target);mesh.SetDeformation(deformation)
            try:
                errors={}
                for solid in new['layout']['solids']:
                    expected=polygon_area(solid['vertices_mm'])*new['depth_mm']*1e-9
                    measured=float(ng.Integrate(1,mesh,definedon=mesh.Materials(solid['name'])))
                    errors[solid['name']]=abs(measured/expected-1)
                total_error=abs(float(ng.Integrate(1,mesh))/base_total-1)
                assert max(errors.values())<1e-9 and total_error<1e-10
                rows.append(dict(parameter=j,step_rad=h,max_material_volume_relative_error=max(errors.values()),
                    total_domain_volume_relative_error=total_error,minimum_gap_mm=new['layout']['minimum_inner_clearance_mm'],
                    remaining_yoke_thickness_mm=new['geometry_guard']['outer_remaining_thickness_mm']))
            finally:mesh.UnsetDeformation()
        dump(ROOT/'validation/geometry_motion.json',dict(complete=True,checks=rows))
        print(json.dumps(rows))

if __name__=='__main__':main()
