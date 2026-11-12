"""Small explicit numerical-validation designs, separate from user projects.

Construction only: no CAD check, mesh, GPU initialization or field solve.
"""
import copy
import math

from magnet_gui.outer_magnets import describe_outer_magnets, resize_outer_magnets
from magnet_gui.schema import validate_project
from solver_smoke_project import smoke_project, curved_smoke_project


def two_variable_project(*, curved=False):
    project = curved_smoke_project() if curved else smoke_project()
    project.update(id="synthetic_adjoint_2var_"+("cylinders" if curved else "prisms"),
                   name="随伴検証用・4磁石・2角度・"+("円柱" if curved else "角柱"))
    project["metadata"].update(synthetic_validation=True, adjoint_validation=True,
                              description="Four small mirrored magnets, two independent shared angles; numerical validation only.")
    original = [b for b in project["bodies"] if b["role"]=="magnet"]
    ids = []
    for old in original:
        body = copy.deepcopy(old)
        side = -1 if old["id"].endswith("L") else 1
        body["id"] = "inner_second_"+("L" if side<0 else "R")
        body["name"] = body["id"]
        body["group_id"] = "second_angle"
        geometry = body["geometry"]
        geometry["name"] = body["id"]
        geometry["center_xz_mm"] = [side*7.,8.]
        if not curved:
            geometry["vertices_mm"] = [[x+side*3.,z+4.] for x,z in geometry["vertices_mm"]]
        project["bodies"].append(body)
        ids.append(body["id"])
    if curved:
        # This is an explicitly separate synthetic fixture. Radius2 keeps the
        # native saved curve7 mapping within the unchanged1e-7 volume check;
        # the radius1 four-body trial failed before any FEM solve (retained in
        # gui_adjoint_check_cylinder_20261112_v1). Both compared methods use
        # this exact same radius2 geometry.
        for body in project["bodies"]:
            if body["role"] == "magnet":
                body["geometry"]["radius_mm"] = 2.
    variable=copy.deepcopy(project["design_variables"][0])
    variable.update(id="second_angle",name="second shared angle",body_ids=ids)
    project["design_variables"].append(variable)
    project["numerics"].update(order=2 if curved else 3,curve_order=7 if curved else 1,scale=4.)
    errors=validate_project(project)
    if errors:
        raise ValueError(errors)
    return project


def prism_two_variable_project():
    return two_variable_project(curved=False)


def cylinder_two_variable_project():
    return two_variable_project(curved=True)


def outer_circular_project():
    """One inner angle plus one outer pivot with an exactly circular yoke."""
    project=smoke_project()
    project.update(id="synthetic_adjoint_outer_circular",name="随伴検証用・内外4磁石・円弧支持ヨーク・2角度")
    project["metadata"].update(synthetic_validation=True,adjoint_validation=True,
        description="Two inner prisms and two pivoted outer prisms; exact circular yoke with specified7 mm thickness. Validation only.")
    alpha=math.radians(15.)
    half,radius,thickness,height=8.,8.,7.,3.
    interval=[-3.,3.]
    yoke=project["bodies"][0]
    central=dict(kind="prism",name="central",vertices_mm=[[-half,-thickness],[half,-thickness],[half,0.],[-half,0.]],y_interval_mm=interval.copy())
    parts=[central]
    for side,tag in ((-1,"L"),(1,"R")):
        bid="outer_"+tag
        inner=[half,0.]
        end=[half+radius*math.cos(alpha),-radius*math.sin(alpha)]
        normal=[height*math.sin(alpha),height*math.cos(alpha)]
        points=[inner,end,[end[0]+normal[0],end[1]+normal[1]],[inner[0]+normal[0],inner[1]+normal[1]]]
        points=[[side*x,z] for x,z in points]
        if side<0:
            points.reverse()
        body=dict(id=bid,name=bid,role="magnet",fixed=False,visible=True,material_id="N40",group_id=None,
                  rotation_sign=-side,angle_rad=alpha,shape_angle_rad=-side*alpha,
                  geometry=dict(kind="prism",name=bid,vertices_mm=points,y_interval_mm=interval.copy(),actual_angle_rad=-side*alpha),
                  magnetization=dict(Br_T=[-1.2*math.cos(alpha),0.,side*1.2*math.sin(alpha)],mu_r=1.05,material_id="N40",mode="coupled"))
        project["bodies"].append(body)
        project["contacts"].append(dict(a=bid,b="steel",kind="contact",full_support=True))
        parts.append(dict(kind="arc_support",name=bid+"_support",side=side,pivot_x_mm=side*half,
                          z_offset_mm=0.,radius_mm=radius,thickness_mm=thickness,alpha_rad=alpha,y_interval_mm=interval.copy()))
    yoke["geometry"]=dict(kind="union",name="steel",parts=parts,y_interval_mm=interval.copy())
    recipe=describe_outer_magnets(project)["recipe"]
    if recipe is None:
        raise ValueError(describe_outer_magnets(project))
    recipe["anchor_mode"]="inner_bottom_edge"
    recipe["yoke"].update(mode="follow",profile="circular",thickness_mode="specified",thickness_mm=thickness,
                          support_margin_mm=0.,depth_margin_mm=0.,extra_thickness_mm=0.)
    for group in recipe["groups"]:
        group["angle"]=dict(mode="optimize",initial_deg=15.,min_deg=5.,max_deg=25.)
    project=resize_outer_magnets(project,recipe)["project"]
    project["numerics"].update(order=3,curve_order=7,scale=4.,extent_mm=120.,worker_threads=1,BLAS_threads=1)
    errors=validate_project(project)
    if errors:
        raise ValueError(errors)
    return project
