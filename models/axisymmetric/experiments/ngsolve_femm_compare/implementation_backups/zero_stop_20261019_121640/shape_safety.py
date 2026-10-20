"""Explicit support checks for graph shapes and fixed-connectivity deformation."""
import numpy as np

class ShapeSafetyError(ValueError):
    def __init__(self,details):
        self.details=details
        super().__init__(details['reason'])

def clearance_mm(r,z,H=25.,a=5.,b=1.5):
    best=float('inf')
    for x0,x1,y0,y1 in zip(r[:-1],r[1:],z[:-1],z[1:]):
        lo=max(0.,x0);hi=min(a,x1)
        if hi<lo:continue
        slope=(y1-y0)/(x1-x0);intercept=y0-slope*x0;points=[lo,hi]
        if slope>0:
            critical=a*a*slope/np.sqrt(b*b+a*a*slope*slope)
            if lo<=critical<=hi:points.append(critical)
        for rr in points:best=min(best,H-b*np.sqrt(max(0.,1-(rr/a)**2))-(slope*rr+intercept))
    return float(best)

def inspect_shape(p,M49,u49,det_basis,R=40.,H=25.,quality_floor=.2):
    p=np.asarray(p,float)
    if p.shape!=(10,) or not np.isfinite(p).all():return {'action':'reject','reason':'NONFINITE_OR_WRONG_PARAMETER_SHAPE','physical_feasible':False}
    front=M49@p;thick=5+front;minimum=float(thick.min());clearance=clearance_mm(R*u49,front,H)
    ret={'min_thickness_mm':minimum,'clearance_mm':clearance,'quality_floor':quality_floor,'physical_min_thickness_mm':0.}
    if minimum < -1e-12:return {**ret,'action':'reject','reason':'NEGATIVE_THICKNESS','physical_feasible':False}
    if clearance<=1e-6:return {**ret,'action':'reject','reason':'ROI_CONTACT_OR_INTERSECTION','physical_feasible':False}
    if minimum<=1e-12:return {**ret,'action':'reject','reason':'ZERO_THICKNESS_TOPOLOGY_UNSUPPORTED','physical_feasible':True}
    # Current rectangular refinement box is fixed, and is deliberately larger than the ROI.
    box_front=max(float(np.interp(8.,R*u49,front)),float(front[R*u49<=8.].max()))
    if box_front>=H-4:return {**ret,'action':'reject','reason':'ROI_REFINEMENT_BOX_INTERSECTION_UNSUPPORTED','physical_feasible':True}
    determinant=1+det_basis@p;ret['min_det']=float(determinant.min())
    if not np.isfinite(determinant).all():return {**ret,'action':'reject','reason':'NONFINITE_DEFORMATION','physical_feasible':False}
    if determinant.min()<quality_floor:return {**ret,'action':'remesh','reason':'DEFORMATION_QUALITY_OR_INVERSION','physical_feasible':True}
    return {**ret,'action':'solve','reason':'SUPPORTED_FIXED_CONNECTIVITY','physical_feasible':True}

def remesh_supported(model,p,name='D80_H25_safety_large13'):
    """Independent forward remesh only; no derivative or optimizer continuation."""
    from pathlib import Path
    import shutil,json
    import axisym as a
    p=np.asarray(p,float);check=inspect_shape(p,model.M49,model.u49,model.det_basis)
    if check['action']=='reject':raise ShapeSafetyError(check)
    case=a.BASE/'inputs'/name;case.mkdir(exist_ok=True)
    for f in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copy2(model.case/f,case/f)
    ref=json.loads((model.case/'reference.json').read_text());ref.update(name=name,provenance='Synthetic large-deformation safety test only; not an optimized or CAD design');(case/'reference.json').write_text(json.dumps(ref,indent=2))
    np.savetxt(case/'profile.csv',np.c_[40*model.u49,model.M49@p],delimiter=',',header='r_mm,front_z_mm',comments='')
    mesh,_=a.geometry(case,model.L,model.h,order=model.order)
    areas=[]
    for el in mesh.Elements():
        q=np.array([mesh[v].point for v in el.vertices]);areas.append(abs(np.linalg.det(np.column_stack((q[1]-q[0],q[2]-q[0]))))/2)
    assert min(areas)>1e-20
    out=a.solve(name,L=model.L,h=model.h,order=model.order,tol=model.tol,tag=name)
    return {'classification':check,'new_mesh_min_triangle_area_m2':float(min(areas)),'new_mesh_elements':mesh.ne,'forward':out,'gradient_status':'Not transferred across remeshing; rebase and repeat derivative validation before any optimizer continuation.'}
