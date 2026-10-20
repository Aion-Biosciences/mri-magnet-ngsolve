"""One-sided geometry and oblate-volume readback; no optimization entrypoint."""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np
from numpy.polynomial.legendre import leggauss
from femm_pole_opt.shape import evaluate_s_mm
from femm_pole_opt.specs.problem_spec import ProblemSpec
from femm_pole_opt.adapters.femm_geometry_builder import SegmentSpec,ArcSpec,BlockLabelSpec,_merge_segment,_assert_simple_polygon,_validate_kelvin_envelope

@dataclass(frozen=True)
class OblateROI:
    radial_semiaxis_mm:float=7.5
    axial_semiaxis_mm:float=2.5
    center_z_mm:float=6.0
    boundary_segments:int=192

    def validate(self):
        if not all(math.isfinite(v) for v in (self.radial_semiaxis_mm,self.axial_semiaxis_mm,self.center_z_mm)) or min(self.radial_semiaxis_mm,self.axial_semiaxis_mm)<=0 or self.boundary_segments<32:
            raise ValueError('Invalid ROI dimensions or discretization')

@dataclass(frozen=True)
class OneSidedPlan:
    pole_polygon_rz:tuple
    magnet_polygon_rz:tuple
    roi_curve_rz:tuple
    segments:tuple
    arcs:tuple
    labels:tuple
    kelvin_zo_mm:float
    kelvin_ri_mm:float
    kelvin_ro_mm:float
    clearance_mm:float
    pole_polygons_rz:tuple=()

def point_inside_polygon(point,polygon):
    x,y=point;inside=False
    for (x1,y1),(x2,y2) in zip(polygon,(*polygon[1:],polygon[0])):
        if (y1>y)!=(y2>y) and x<(x2-x1)*(y-y1)/(y2-y1)+x1:inside=not inside
    return inside

NONCONTACT_TOL_MM=1e-6
THICKNESS_ROUNDOFF_MM=1e-12

def rendered_face(problem,native,minimum_pole_thickness_mm=None):
    s=evaluate_s_mm(native,problem.shape_family.render_u,problem.shape_family)
    if minimum_pole_thickness_mm==0:
        thickness=problem.geometry.pole_back_thickness_mm+s
        # Canonicalize only floating-point-sized values at physical zero.
        mask=abs(thickness)<=THICKNESS_ROUNDOFF_MM
        s[mask]=-problem.geometry.pole_back_thickness_mm
    return s

def shape_safety(problem,native,roi,minimum_pole_thickness_mm=None):
    """Exact clearance of the FEMM piecewise-linear face against the true ellipse.

    On each radial segment, ellipse lower surface minus the linear face is
    convex. Its minimum is at an endpoint or the analytic stationary point.
    This covers every radius, rather than relying on a finite checking grid.
    """
    roi.validate();r=np.asarray(problem.shape_family.render_u)*problem.geometry.pole_radius_mm
    s=rendered_face(problem,native,minimum_pole_thickness_mm)
    a=roi.radial_semiaxis_mm;b=roi.axial_semiaxis_mm;h=roi.center_z_mm;minimum=math.inf
    for i in range(len(r)-1):
        left=float(r[i]);right=float(min(r[i+1],a))
        if left>a:break
        slope=float((s[i+1]-s[i])/(r[i+1]-r[i]));candidate=[left,right]
        if slope>0:
            k=slope*a/b;critical=a*k/math.sqrt(1+k*k)
            if left<=critical<=right:candidate.append(critical)
        for x in candidate:
            lower=h-b*math.sqrt(max(0.,1-(x/a)**2))
            face=float(s[i]+slope*(x-r[i]));minimum=min(minimum,lower-face)
    thickness=float(problem.geometry.pole_back_thickness_mm+s.min())
    thickness_valid=thickness>NONCONTACT_TOL_MM if minimum_pole_thickness_mm is None else thickness>=minimum_pole_thickness_mm
    return {'clearance_mm':minimum,'minimum_pole_thickness_mm':thickness,'noncontact_tolerance_mm':NONCONTACT_TOL_MM,
        'physical_minimum_pole_thickness_mm':minimum_pole_thickness_mm,'thickness_roundoff_mm':THICKNESS_ROUNDOFF_MM if minimum_pole_thickness_mm==0 else 0.,
        'valid':minimum>NONCONTACT_TOL_MM and thickness_valid,'scope':'all radii of actual FEMM 49-point linear face, true ellipsoid envelope'}

def split_nonnegative_pole_regions(r,s,back):
    """Remove zero-area intervals, split pinches, keep every positive-area region."""
    thickness=s-back
    if np.any(thickness<0):raise ValueError('Negative pole thickness')
    regions=[];start=None
    for i in range(len(r)-1):
        active=thickness[i]>0 or thickness[i+1]>0
        if active and start is None:start=i
        end_region=active and (i==len(r)-2 or thickness[i+1]==0)
        if end_region:
            points=[*( (float(r[k]),float(s[k])) for k in range(start,i+2)),(float(r[i+1]),back),(float(r[start]),back)]
            clean=[]
            for point in points:
                if not clean or point!=clean[-1]:clean.append(point)
            if clean[-1]==clean[0]:clean.pop()
            poly=tuple(clean);_assert_simple_polygon(poly,name='nonnegative_pole_region')
            area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,(*poly[1:],poly[0]))))/2
            if area<=0:raise ValueError('Zero-area pole region')
            intervals=range(start,i+1);k=max(intervals,key=lambda j:(thickness[j]+thickness[j+1])*(r[j+1]-r[j]))
            rr=float((r[k]+r[k+1])/2);zz=float((back+(s[k]+s[k+1])/2)/2)
            if not point_inside_polygon((rr,zz),poly):raise ValueError('Pole label outside split region')
            regions.append((poly,(rr,zz)));start=None
        elif not active:start=None
    if not regions:raise ValueError('No positive-area pole remains')
    return regions

def volume_sampling(roi:OblateROI,n_z:int=24,n_q:int=24):
    roi.validate()
    if min(n_z,n_q)<2:raise ValueError('At least two nodes per dimension required')
    t,wt=leggauss(n_z);q,wq=leggauss(n_q);q=(q+1)/2;wq=wq/2
    tt,qq=np.meshgrid(t,q,indexing='ij')
    r=roi.radial_semiaxis_mm*np.sqrt((1-tt**2)*qq)
    z=roi.center_z_mm+roi.axial_semiaxis_mm*tt
    # q=r^2/[a^2(1-t^2)], hence 2*pi*r*dr*dz = pi*a^2*b*(1-t^2)*dq*dt.
    w=math.pi*roi.radial_semiaxis_mm**2*roi.axial_semiaxis_mm*(1-tt**2)*wt[:,None]*wq[None,:]
    return r.ravel(),z.ravel(),w.ravel()

def fit_magnitude(r,z,w,br,bz,center_magnitude_T,center_z_mm):
    r,z,w,br,bz=[np.asarray(v,dtype=float) for v in (r,z,w,br,bz)]
    if len({v.shape for v in (r,z,w,br,bz)})!=1 or not all(np.isfinite(v).all() for v in (r,z,w,br,bz)) or np.any(w<=0) or center_magnitude_T<=0:
        raise ValueError('Invalid readback or normalization reference')
    bm=np.hypot(br,bz);dz=z-center_z_mm;wn=w/w.sum()
    x=np.c_[np.ones(len(z)),dz];coef=np.linalg.lstsq(x*np.sqrt(wn[:,None]),bm*np.sqrt(wn),rcond=None)[0]
    intercept,slope=map(float,coef);residual=bm-x@coef
    def metrics(e):return {'rms_T':float(np.sqrt(wn@e**2)),'max_abs_T':float(np.max(abs(e))),'rms_ppm':float(np.sqrt(wn@e**2)/center_magnitude_T*1e6),'max_abs_ppm':float(np.max(abs(e))/center_magnitude_T*1e6)}
    return {'b_T':intercept,'g_T_per_mm':slope,'g_T_per_m':slope*1000,'slope_sign_constraint':None,'trend':('decreasing_with_positive_z' if slope<0 else 'increasing_with_positive_z' if slope>0 else 'flat'),
        'normalization_reference':'actual |B| at r=0,z=H','normalization_T':center_magnitude_T,'before_linear_removal_mean_reference':metrics(bm-intercept),'before_center_reference':metrics(bm-center_magnitude_T),'after_linear_removal':metrics(residual),'volume_mm3':float(w.sum()),'num_points':len(w),'Br_rms_T':float(np.sqrt(wn@br**2)),'Br_max_abs_T':float(np.max(abs(br))),'Bz_min_T':float(bz.min()),'Bz_max_T':float(bz.max()),'Bmag_min_T':float(bm.min()),'Bmag_max_T':float(bm.max()),'max_angle_from_positive_z_deg':float(np.degrees(np.arctan2(abs(br),bz)).max()),'field_lower_bound_T':None,'lambda':None,'optimization_performed':False}

def build_one_sided_plan(problem:ProblemSpec,native:tuple,roi:OblateROI,minimum_pole_thickness_mm=None):
    roi.validate();zo,ri,ro=_validate_kelvin_envelope(problem);g=problem.geometry;m=problem.mesh_policy_nominal
    if g.magnet_radius_mm!=g.pole_radius_mm:raise ValueError('This one-sided implementation requires equal radii')
    u=np.asarray(problem.shape_family.render_u);r=u*g.pole_radius_mm;s=rendered_face(problem,native,minimum_pole_thickness_mm)
    safety=shape_safety(problem,native,roi,minimum_pole_thickness_mm)
    thick=safety['minimum_pole_thickness_mm']
    if (thick<=NONCONTACT_TOL_MM if minimum_pole_thickness_mm is None else thick<minimum_pole_thickness_mm):raise ValueError('Invalid pole thickness')
    clearance=safety['clearance_mm']
    if clearance<=NONCONTACT_TOL_MM:raise ValueError('ROI intersects the pole')
    face=tuple(zip(map(float,r),map(float,s)));back=-g.pole_back_thickness_mm;bottom=back-g.magnet_thickness_mm
    pole=(*face,(g.pole_radius_mm,back),(0.,back));magnet=((0.,bottom),(g.magnet_radius_mm,bottom),(g.magnet_radius_mm,back),(0.,back))
    zero_contact=minimum_pole_thickness_mm==0 and np.any(s==back)
    if zero_contact:
        regions=split_nonnegative_pole_regions(r,s,back);pole=regions[0][0]
    else:
        _assert_simple_polygon(pole,name='one_sided_pole');regions=[(pole,(g.pole_radius_mm/2,(back+float(np.interp(g.pole_radius_mm/2,r,s)))/2))]
    _assert_simple_polygon(magnet,name='one_sided_magnet')
    theta=np.linspace(-math.pi/2,math.pi/2,roi.boundary_segments+1)
    curve=np.c_[roi.radial_semiaxis_mm*np.cos(theta),roi.center_z_mm+roi.axial_semiaxis_mm*np.sin(theta)];curve[[0,-1],0]=0
    _assert_simple_polygon(tuple(map(tuple,curve)),name='roi_polygon')
    if any(math.hypot(x,y-zo)>=ri for x,y in (*tuple(p for poly,_ in regions for p in poly),*magnet,*map(tuple,curve))):raise ValueError('Physical model is outside the inner Kelvin boundary')
    segments={}
    for polygon,mesh,group in [*((poly,m.mesh_pole_tip_mm,11) for poly,_ in regions),(magnet,m.mesh_magnet_mm,21)]:
        for a,b in zip(polygon,(*polygon[1:],polygon[0])):
            if zero_contact and a[1]==b[1]==back:continue
            _merge_segment(segments,start=a,end=b,mesh_size_mm=mesh,group=group)
    if zero_contact:
        # A single non-overlapping interface chain, including exposed magnet top.
        for left,right in zip(r[:-1],r[1:]):_merge_segment(segments,start=(float(left),back),end=(float(right),back),mesh_size_mm=min(m.mesh_pole_tip_mm,m.mesh_magnet_mm),group=21)
    for a,b in zip(curve[:-1],curve[1:]):_merge_segment(segments,start=tuple(a),end=tuple(b),mesh_size_mm=m.mesh_roi_mm,group=31)
    lo=roi.center_z_mm-roi.axial_semiaxis_mm;hi=roi.center_z_mm+roi.axial_semiaxis_mm
    for a,b,mesh,group in [(zo-ro,zo-ri,m.mesh_outer_air_mm,32),(zo-ri,bottom,m.mesh_gap_mm,30),(float(s[0]),lo,m.mesh_gap_mm,30),(lo,hi,m.mesh_roi_mm,31),(hi,zo+ri,m.mesh_gap_mm,30),(zo+ri,zo+ro,m.mesh_outer_air_mm,32)]:
        _merge_segment(segments,start=(0,a),end=(0,b),mesh_size_mm=mesh,group=group)
    arcs=tuple(ArcSpec(0,zo-radius,0,zo+radius,180,1.,radius/math.sqrt(2),zo+radius/math.sqrt(2),group) for radius,group in [(ri,30),(ro,32)])
    pole_labels=tuple(BlockLabelSpec('pole' if i==0 else f'pole_{i+1}',*point,problem.materials_nominal.pole.material_name,m.mesh_pole_bulk_mm,group=11) for i,(_,point) in enumerate(regions))
    labels=(*pole_labels,BlockLabelSpec('magnet',g.magnet_radius_mm/2,(bottom+back)/2,problem.materials_nominal.magnet_bottom.material_name,m.mesh_magnet_mm,90,21),BlockLabelSpec('roi_air',roi.radial_semiaxis_mm/4,roi.center_z_mm,'Air',m.mesh_roi_mm,group=31),BlockLabelSpec('inner_air',ri*.75,zo,'Air',m.mesh_gap_mm,group=30,is_default=True),BlockLabelSpec('outer_air',(ri+ro)/2,zo,'Air',m.mesh_outer_air_mm,group=32,is_outerspace=True))
    for label,polygon in zip(labels[:len(regions)+2],[*(poly for poly,_ in regions),magnet,tuple(map(tuple,curve))]):
        if not point_inside_polygon((label.r_mm,label.z_mm),polygon):raise ValueError('Block label outside intended region')
    return OneSidedPlan(pole,magnet,tuple(map(tuple,curve)),tuple(segments.values()),arcs,labels,zo,ri,ro,clearance,tuple(poly for poly,_ in regions))

def draw_one_sided(femm,plan):
    from femm_pole_opt.adapters.femm_geometry_builder import draw_geometry_plan
    draw_geometry_plan(femm,plan)
    femm.mi_addboundprop('A_zero',0,0,0,0,0,0,0,0,0)
    for seg in plan.segments:
        if seg.start_r_mm==0 and seg.end_r_mm==0:
            femm.mi_selectsegment(0,(seg.start_z_mm+seg.end_z_mm)/2)
            femm.mi_setsegmentprop('A_zero',seg.mesh_size_mm or 0,0,0,seg.group);femm.mi_clearselected()
    femm.mi_selectarcsegment(plan.kelvin_ro_mm/math.sqrt(2),plan.kelvin_zo_mm+plan.kelvin_ro_mm/math.sqrt(2))
    femm.mi_setarcsegmentprop(1.,'A_zero',0,32);femm.mi_clearselected()

def evaluate_one_sided(problem,execution,native,roi,work_dir,minimum_pole_thickness_mm=None):
    """Exactly one solve; use existing FEMM setup/material loader, shifted center."""
    from pathlib import Path
    from time import perf_counter
    import json
    from femm_pole_opt.adapters.single_femm_evaluator import SingleFemmEvaluator
    from femm_pole_opt.adapters.femm_adapter import open_femm_session,close_femm_session
    from femm_pole_opt.specs.results import EvalRequest
    plan=build_one_sided_plan(problem,native,roi,minimum_pole_thickness_mm);path=Path(work_dir);path.mkdir(parents=True,exist_ok=False)
    (path/'solve_attempt.json').write_text(json.dumps({'solve_count':0}))
    legacy=SingleFemmEvaluator(problem,execution);req=EvalRequest('one_sided_single',native,(),(),'on')
    session=open_femm_session(execution);f=session.femm;start=perf_counter();solve_count=0
    try:
        f.newdocument(0);legacy._configure_problem(f,problem.mesh_policy_nominal);legacy._load_materials(f,legacy._build_material_plan(req))
        f.mi_defineouterspace(plan.kelvin_zo_mm,plan.kelvin_ro_mm,plan.kelvin_ri_mm);draw_one_sided(f,plan);f.mi_saveas(str(path/'model.fem'))
        solve_start=perf_counter();solve_count+=1
        (path/'solve_attempt.json').write_text(json.dumps({'solve_count':solve_count}))
        f.mi_analyze(1);f.mi_loadsolution();solve_s=perf_counter()-solve_start
        f.mo_smooth('on');center=f.mo_getpointvalues(0,roi.center_z_mm)
        r,z,w=volume_sampling(roi);v=np.array([f.mo_getpointvalues(float(x),float(y))[1:3] for x,y in zip(r,z)])
        return {'status':'ok','solve_count':solve_count,'center_Br_T':float(center[1]),'center_Bz_T':float(center[2]),'center_Bmag_T':float(math.hypot(center[1],center[2])),'num_elements':int(f.mo_numelements()),'solve_s':solve_s,'wall_s':perf_counter()-start,'r_mm':r,'z_mm':z,'weight_mm3':w,'Br_T':v[:,0],'Bz_T':v[:,1],'fem':str(path/'model.fem'),'ans':str(path/'model.ans'),'clearance_mm':plan.clearance_mm}
    finally:
        try:f.mo_close();f.mi_close()
        finally:close_femm_session(session)
