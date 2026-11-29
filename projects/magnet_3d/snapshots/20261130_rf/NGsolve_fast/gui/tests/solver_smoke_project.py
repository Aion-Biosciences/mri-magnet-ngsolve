"""Small synthetic solver fixture. Construction performs no CAD, mesh or solve."""
import copy
from pathlib import Path

from magnet_gui.repository import Repository
from magnet_gui.schema import validate_project

ROOT = Path(__file__).resolve().parents[2]
CASE = "opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1"


def smoke_project(root=ROOT):
    source = Repository(root).load_case(CASE)
    p = {k: copy.deepcopy(source[k]) for k in ("schema_version", "units", "materials", "objective", "constraints", "numerics")}
    p.update(id="synthetic_solver_smoke", name="合成スモーク専用・2磁石・1角度", revision=0,
             metadata=dict(formulation="3D_H1_scalar_potential_full_domain", synthetic_validation=True,
                           numerical_solves=0, description="Two 2x2x4 mm test magnets; not the original98-magnet design or its result."),
             validation=dict(status="synthetic_unverified", current_geometry_checked=False), contacts=[])
    p["bodies"] = [dict(id="steel", name="synthetic steel", role="yoke", fixed=True, visible=True,
                         material_id="steel_ma2015", group_id=None,
                         geometry=dict(kind="prism", name="steel", vertices_mm=[[-10., -3.], [10., -3.], [10., 0.], [-10., 0.]], y_interval_mm=[-4., 4.]))]
    for side, tag in ((-1, "L"), (1, "R")):
        x, z = side*4., 4.
        bid = "inner_smoke_"+tag
        p["bodies"].append(dict(id=bid, name=bid, role="magnet", fixed=False, visible=True,
            material_id="N40", group_id="smoke_angle", rotation_sign=-side, angle_rad=0., shape_angle_rad=0.,
            geometry=dict(kind="prism", name=bid, vertices_mm=[[x-1., z-1.], [x+1., z-1.], [x+1., z+1.], [x-1., z+1.]],
                          center_xz_mm=[x,z], y_interval_mm=[-2.,2.], actual_angle_rad=0.),
            magnetization=dict(Br_T=[-1.2,0.,0.], mu_r=1.05, material_id="N40", mode="coupled")))
    p["design_variables"] = [dict(id="smoke_angle", name="smoke shared inner angle", value_deg=0., min_deg=-10., max_deg=10.,
                                 body_ids=["inner_smoke_L", "inner_smoke_R"], fixed=False, optimization_enabled=True, kind="angle")]
    p["roi"] = dict(shape="ellipsoid", center_mm=[0.,0.,20.], full_dimensions_mm=[4.,4.,2.], weighting="uniform volume",
                    field_quantity="|B|", purpose="synthetic_validation", source=dict(volume_quadrature=[3,3,8]))
    p["constraints"].update(minimum_gap_mm=.5, noncontact_gap_min_mm=.5, minimum_yoke_mm=3.,
                            yoke_remaining_thickness_min_mm=3., mean_floor_T=1e-6)
    p["objective"]["mean_floor_T"] = 1e-6
    p["numerics"].update(order=1, curve_order=1, scale=8., extent_mm=120., worker_threads=1, BLAS_threads=1)
    errors = validate_project(p)
    if errors:
        raise AssertionError(errors)
    return p


make_smoke_project = smoke_project


def curved_smoke_project(root=ROOT):
    """Small two-cylinder p2/curve7 counterpart for an explicit hardware check."""
    p=smoke_project(root)
    p.update(id="synthetic_curved_solver_smoke",name="合成曲面スモーク専用・2円柱磁石・p2")
    p["metadata"].update(synthetic_curved_validation=True,
        description="Two radius1 mm x depth4 mm cylinders; p2 field and curve7 geometry. Not a physical optimization study.")
    for body in p["bodies"]:
        if body["role"]!="magnet":
            continue
        old=body["geometry"]
        body["geometry"]=dict(kind="cylinder",name=body["id"],center_xz_mm=old["center_xz_mm"],
                              radius_mm=1.,y_interval_mm=old["y_interval_mm"])
        body["magnetization"]["mode"]="magnetization"
    p["numerics"].update(order=2,curve_order=7,scale=8.,extent_mm=120.,worker_threads=1,BLAS_threads=1)
    errors=validate_project(p)
    if errors:
        raise AssertionError(errors)
    return p
