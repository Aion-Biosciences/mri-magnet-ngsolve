"""Explicit support checks for graph shapes and fixed-connectivity deformation."""
import numpy as np

BACK_Z_MM=-5.
ROUNDOFF_FACTOR=16.

class ShapeSafetyError(ValueError):
    def __init__(self,details):
        self.details=details
        super().__init__(details['reason'])


def thickness_profile(r_mm,front_z_mm,roundoff_mm=None,*,back_z_mm=BACK_Z_MM):
    """Minimum over the actual straight segments, not the generating cubic.

    Segment thickness is affine because the back is a constant parameter.
    Therefore its exact minimum is at an endpoint (or the entire flat segment).
    The roundoff envelope is a classification rule, never a geometry clip.
    """
    r=np.asarray(r_mm,float);front=np.asarray(front_z_mm,float)
    if r.ndim!=1 or len(r)<2 or front.shape!=r.shape or not np.isfinite(r).all() or not np.isfinite(front).all() or not np.all(np.diff(r)>0):
        return {'action':'reject','reason':'INVALID_PIECEWISE_LINEAR_PROFILE','thickness_classification':'invalid','physical_feasible':False}
    t=front-back_z_mm
    tol=ROUNDOFF_FACTOR*np.finfo(float).eps*(abs(back_z_mm)+abs(front)) if roundoff_mm is None else np.asarray(roundoff_mm,float)
    if tol.shape!=t.shape or not np.isfinite(tol).all() or np.any(tol<0):raise ValueError('Invalid thickness roundoff envelope')
    segmin=np.minimum(t[:-1],t[1:]);minimum=float(segmin.min());zero=abs(t)<=tol
    crossings=[]
    for i,(lo,hi) in enumerate(zip(t[:-1],t[1:])):
        if lo*hi<0:crossings.append(float(r[i]+(r[i+1]-r[i])*(-lo)/(hi-lo)))
    info={'min_thickness_mm':minimum,'physical_min_thickness_mm':0.,'roundoff_tolerance_mm':tol.tolist(),'roundoff_rule':'16*float64_eps*(abs(back_z_mm)+sum_j(abs(M_ij*p_j))) for coefficients; abs(front_i) for an explicit profile','thickness_at_vertices_mm':t.tolist(),'segment_min_thickness_mm':segmin.tolist(),'minimum_vertex_indices':np.flatnonzero(t==minimum).tolist(),'minimum_segment_indices':np.flatnonzero(segmin==minimum).tolist(),'zero_crossings_r_mm':crossings,'zero_or_roundoff_vertex_indices':np.flatnonzero(zero).tolist(),'zero_or_roundoff_segments':[[float(r[i]),float(r[i+1])] for i in range(len(r)-1) if zero[i] and zero[i+1]],'minimum_method':'Affine thickness on every straight face segment; endpoint minima cover all interior points.'}
    if np.any(t < -tol):return {**info,'action':'reject','reason':'NEGATIVE_THICKNESS','thickness_classification':'negative','physical_feasible':False}
    if np.any(zero):return {**info,'action':'reject','reason':'ZERO_THICKNESS_TOPOLOGY_UNSUPPORTED','thickness_classification':'zero_or_roundoff_ambiguous','exact_zero_vertex_present':bool(np.any(t==0)),'physical_feasible':True}
    return {**info,'action':'solve','reason':'POSITIVE_THICKNESS','thickness_classification':'positive','physical_feasible':True}


def coefficient_thickness(p,M49,u49,R=40.,back_z_mm=BACK_Z_MM):
    p=np.asarray(p,float)
    if p.shape!=(10,) or not np.isfinite(p).all():return {'action':'reject','reason':'NONFINITE_OR_WRONG_PARAMETER_SHAPE','thickness_classification':'invalid','physical_feasible':False}
    M=np.asarray(M49,float);front=M@p
    tol=ROUNDOFF_FACTOR*np.finfo(float).eps*(abs(back_z_mm)+abs(M)@abs(p))
    return thickness_profile(R*np.asarray(u49),front,tol,back_z_mm=back_z_mm)


def require_positive_profile(r_mm,front_z_mm,*,back_z_mm=BACK_Z_MM):
    check=thickness_profile(r_mm,front_z_mm,back_z_mm=back_z_mm)
    if check['action']!='solve':raise ShapeSafetyError(check)
    return check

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

def inspect_shape(p,M49,u49,det_basis,R=40.,H=25.,quality_floor=.2,back_z_mm=BACK_Z_MM):
    p=np.asarray(p,float)
    ret=coefficient_thickness(p,M49,u49,R,back_z_mm=back_z_mm)
    if ret['action']!='solve':return ret
    front=M49@p;clearance=clearance_mm(R*u49,front,H)
    ret.update(clearance_mm=clearance,quality_floor=quality_floor)
    if clearance<=1e-6:return {**ret,'action':'reject','reason':'ROI_CONTACT_OR_INTERSECTION','physical_feasible':False}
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
    p=np.asarray(p,float);R=getattr(model,'radius_mm',40.);H=getattr(model,'H_mm',25.);T=getattr(model,'initial_thickness_mm',5.);check=inspect_shape(p,model.M49,model.u49,model.det_basis,R=R,H=H,back_z_mm=-T)
    if check['action']=='reject':raise ShapeSafetyError(check)
    case=a.BASE/'inputs'/name;case.mkdir(exist_ok=True)
    for f in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copy2(model.case/f,case/f)
    ref=json.loads((model.case/'reference.json').read_text());ref.update(name=name,provenance='Synthetic large-deformation safety test only; not an optimized or CAD design');(case/'reference.json').write_text(json.dumps(ref,indent=2))
    np.savetxt(case/'profile.csv',np.c_[R*model.u49,model.M49@p],delimiter=',',header='r_mm,front_z_mm',comments='')
    mesh,_=a.geometry(case,model.L,model.h,order=model.order)
    areas=[]
    for el in mesh.Elements():
        q=np.array([mesh[v].point for v in el.vertices]);areas.append(abs(np.linalg.det(np.column_stack((q[1]-q[0],q[2]-q[0]))))/2)
    assert min(areas)>1e-20
    out=a.solve(name,L=model.L,h=model.h,order=model.order,tol=model.tol,tag=name)
    return {'classification':check,'new_mesh_min_triangle_area_m2':float(min(areas)),'new_mesh_elements':mesh.ne,'forward':out,'gradient_status':'Not transferred across remeshing; rebase and repeat derivative validation before any optimizer continuation.'}
