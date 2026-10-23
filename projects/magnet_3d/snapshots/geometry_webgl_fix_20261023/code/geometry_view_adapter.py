"""Adapter for existing planar-extrusion plotting scripts; no NGSolve dependency.

Use after their existing plan=layout(...) call. Geometry and magnetization must
come from the SAME saved run. This A60 camera/axes framing is not a generic CAD
viewer: review framing before using a different apparatus extent or extrusion.
"""
import math
from export_viewer import export_viewer
COLORS={'steel':'#8995a4','mag_left':'#df8830','mag_right':'#df8830','mag_inner_0':'#e2ae34','mag_inner_1':'#38a0bd','mag_inner_2':'#b176c6','mag_inner_3':'#72a755'}
LABELS={'steel':'Yoke','mag_left':'ML','mag_right':'MR',**{f'mag_inner_{i}':f'I{i+1}' for i in range(4)}}
def scene_from_plan(plan,directions,depth_mm,roi_center_xz_mm=(0,18),roi_full_size_mm=(10,2),source_run='saved_run'):
    if depth_mm!=60:raise ValueError('This validated camera/axis framing is for 60 mm depth; review it before a different depth.')
    solids=[];half=depth_mm/2
    for p in plan['solids']:
        n=p['name'];v=p['vertices_mm'];assert len(v)==4
        vv=[[float(x),y,float(z)] for y in [-half,half] for x,z in v]
        quads=[[0,1,2,3],[4,7,6,5]]+[[i,i+4,(i+1)%4+4,(i+1)%4] for i in range(4)]
        edges=[[i,(i+1)%4] for i in range(4)]+[[i+4,(i+1)%4+4] for i in range(4)]+[[i,i+4] for i in range(4)]
        center=[sum(p[0] for p in v)/4,0,sum(p[1] for p in v)/4]
        size=[math.dist(v[0],v[1]),math.dist(v[0],v[3])]
        angle=plan['shape_angles_deg'][int(n[-1])] if n.startswith('mag_inner_') else 0
        solids.append({'name':n,'label':LABELS[n],'color':COLORS[n],'vertices_mm':vv,'triangle_indices':[q[j] for q in quads for j in [0,1,2,0,2,3]],'edges':edges,'center_mm':center,'magnetization_xyz':directions.get(n),'cross_section_size_mm':size,'angle_deg':angle})
    return {'title':'A60 — actual finite-depth solids','units':'mm','depth_mm':depth_mm,'bounds_mm':[-30,30,-30,30,-5,19],
      'solids':solids,'roi':{'type':'cross_section_only','center_mm':[roi_center_xz_mm[0],0,roi_center_xz_mm[1]],'semiaxes_xz_mm':[s/2 for s in roi_full_size_mm],'color':'#087e82','objective_volume':None},
      'minimum_inner_clearance_mm':plan['minimum_clearance_mm'],'inner_yoke_gaps_mm':plan['actual_yoke_gaps_mm'],
      'source_run':source_run,'projection':'orthographic, equal physical scale on x/y/z','geometry_modified':False}
def export_geometry_view(plan,directions,depth_mm,output_html,**kwargs):
    return export_viewer(scene_from_plan(plan,directions,depth_mm,**kwargs),output_html)
