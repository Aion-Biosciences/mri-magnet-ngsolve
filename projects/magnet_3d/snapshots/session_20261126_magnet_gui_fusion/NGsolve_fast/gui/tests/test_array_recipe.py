"""Pure recipe generation and light CAD regressions. No mesh or field solve."""
import copy
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magnet_gui.array_recipe import (validate_recipe, generate_array,
                                     required_pair_gap, check_recipe_consistency)
from magnet_gui.geometry import check_geometry, check_rotation_envelope


def base_project():
    return dict(schema_version="1.0", id="array_test", name="配列試験", revision=0,
                units=dict(length="mm", angle="deg", field="T"),
                bodies=[dict(id="steel", name="鋼", role="yoke", fixed=True, visible=True,
                             geometry=dict(kind="prism", name="steel", vertices_mm=[[-100,-10],[100,-10],[100,0],[-100,0]], y_interval_mm=[-50,50]),
                             magnetization=dict(Br_T=[0.,0.,0.], material_id="steel", mu_r=1., mode="fixed"), angle_rad=0., rotation_sign=1, group_id=None)],
                materials=[dict(id="steel", kind="yoke"), dict(id="N40", kind="magnet", mu_r=1.05)],
                contacts=[], design_variables=[], constraints=dict(minimum_gap_mm=.5, minimum_yoke_mm=3., mean_floor_T=.028),
                roi=dict(shape="ellipsoid", center_mm=[0.,0.,40.], full_dimensions_mm=[15.,15.,3.]),
                objective=dict(type="saved", gradient_weight=.001, gradient_reference_T_m=1.),
                numerics=dict(order=4, extent_mm=480., Newton_relative=1e-12), metadata={}, validation={})


def recipe():
    return dict(schema_version="inner-array/1.0", id="inner_array",
                grid=dict(columns=2, rows=2, rotation_deg=0., shear_deg=0., pitch_mode="manual", pitch_x_mm=7.6,
                          pitch_z_mm=7.6, pitch_ratio=1., anchor_mode="manual", origin_x_mm=8., origin_z_mm=4., lower_z_mm=1.),
                clearance=dict(minimum_mm=.5, extra_xz_mm=.2, extra_center_mm=.1, check_mode="current"),
                types=[dict(id="square", name="5mm角", kind="rectangle", width_mm=5., height_mm=5., material_id="N40", mu_r=1.05, Br_T=1.28)],
                depth_profiles=[dict(id="depth", name="奥行", mode="span", span_mm=20., count=3, segment_length_mm=6., extra_gap_mm=.5)],
                sites=[dict(id=f"s{i}_{j}", name=f"{i},{j}", enabled=True, position_mode="grid", i=i, j=j,
                            type_id="square", depth_id="depth", angle_group_ids=["angle", "angle"]) for j in range(2) for i in range(2)],
                angle_groups=[dict(id="angle", name="共通角", value_deg=0., min_deg=-180., max_deg=180., fixed=False, mode="coupled",
                                   right_shape_sign=1, right_shape_offset_deg=0., right_magnetization_sign=1, right_magnetization_offset_deg=180.)],
                managed_body_ids=[], body_bindings={})


def generated(r=None):
    return generate_array(base_project(), r or recipe())


class ArrayRecipeTests(unittest.TestCase):
    def test_generation_preserves_unmanaged_and_physics_without_mutating_input(self):
        p, r = base_project(), recipe()
        p0, r0 = copy.deepcopy(p), copy.deepcopy(r)
        result = generate_array(p, r)
        q = result["project"]
        self.assertEqual(p, p0)
        self.assertEqual(r, r0)
        for key in ("materials", "contacts", "roi", "objective", "numerics"):
            self.assertEqual(q[key], p[key])
        self.assertEqual(q["bodies"][0], p["bodies"][0])
        self.assertEqual(result["summary"]["inner_magnets"], 24)
        self.assertEqual(result["summary"]["independent_angles"], 1)
        self.assertEqual(q["revision"], 1)
        self.assertEqual(check_recipe_consistency(q), [])
        self.assertEqual(check_geometry(q)["status"], "passed")

    def test_x_mirror_shapes_and_br_and_y_front_back(self):
        r = recipe()
        r["angle_groups"][0]["value_deg"] = 23.
        q = generated(r)["project"]
        bs = {b["id"]: b for b in q["bodies"]}
        bindings = q["array_recipe"]["body_bindings"]
        for k in range(3):
            left, right = (bs[bindings[f"s0_0:{side}:{k}"]] for side in ("L", "R"))
            lv = sorted(left["geometry"]["vertices_mm"])
            reflected = sorted([[-x,z] for x,z in right["geometry"]["vertices_mm"]])
            for a,b in zip(lv,reflected):
                for x,y in zip(a,b): self.assertAlmostEqual(x,y)
            lbr,rbr = left["magnetization"]["Br_T"], right["magnetization"]["Br_T"]
            self.assertAlmostEqual(lbr[0], rbr[0])
            self.assertAlmostEqual(lbr[2], -rbr[2])
            self.assertEqual(left["group_id"], right["group_id"])
        a, b = (bs[bindings[f"s0_0:R:{k}"]]["geometry"]["y_interval_mm"] for k in (0,2))
        self.assertEqual(a, [-b[1],-b[0]])
        self.assertEqual(bs[bindings["s0_0:R:1"]]["geometry"]["y_interval_mm"], [-3.,3.])

    def test_rotation_and_shear_move_centres_only(self):
        r = recipe()
        r["grid"].update(rotation_deg=30., shear_deg=13., origin_x_mm=30.)
        q = generated(r)["project"]
        bid = q["array_recipe"]["body_bindings"]["s1_1:R:1"]
        b = next(b for b in q["bodies"] if b["id"] == bid)
        a = math.radians(30)
        x,z = 7.6+7.6*math.tan(math.radians(13)), 7.6
        self.assertAlmostEqual(b["geometry"]["center_xz_mm"][0], 30+x*math.cos(a)-z*math.sin(a))
        self.assertAlmostEqual(b["geometry"]["center_xz_mm"][1], 4+x*math.sin(a)+z*math.cos(a))
        self.assertEqual(b["shape_angle_rad"], 0.)
        self.assertAlmostEqual(b["magnetization"]["Br_T"][0], -1.28)

    def test_depth_even_length_mode_and_centre_gap(self):
        r = recipe()
        r["depth_profiles"][0].update(mode="length", count=4, segment_length_mm=3., extra_gap_mm=1.)
        result = generated(r)
        d = result["summary"]["depth_profiles"][0]
        self.assertEqual(d["span_mm"], 16.5)
        self.assertEqual(d["gap_mm"], 1.5)
        self.assertEqual(d["intervals_mm"][1][1], -.75)
        self.assertEqual(d["intervals_mm"][2][0], .75)

    def test_per_pair_clearance_persists_and_unmanaged_uses_physical_minimum(self):
        q = generated()["project"]
        bs = {b["id"]:b for b in q["bodies"]}
        bind = q["array_recipe"]["body_bindings"]
        a = bs[bind["s0_0:R:0"]]
        self.assertAlmostEqual(required_pair_gap(q,a,bs[bind["s0_0:R:1"]]),1.)
        self.assertAlmostEqual(required_pair_gap(q,a,bs[bind["s1_0:R:0"]]),.7)
        self.assertAlmostEqual(required_pair_gap(q,a,bs[bind["s0_0:L:0"]]),.8)
        self.assertAlmostEqual(required_pair_gap(q,a,bs["steel"]),.5)

    def test_current_auto_pitch_matches_axis_aligned_clearance(self):
        r = recipe()
        r["grid"].update(pitch_mode="auto", anchor_mode="auto")
        result = generated(r)
        s = result["summary"]
        self.assertAlmostEqual(s["pitch_x_mm"],5.7,places=5)
        self.assertAlmostEqual(s["pitch_z_mm"],5.7,places=5)
        self.assertAlmostEqual(s["origin_x_mm"],2.9,places=7)
        self.assertAlmostEqual(s["origin_z_mm"],3.5,places=7)
        self.assertEqual(check_geometry(result["project"])["status"],"passed")
        self.assertEqual(check_recipe_consistency(result["project"]),[])

    def test_full_rotation_auto_and_ratio_convention(self):
        r = recipe()
        r["grid"].update(pitch_mode="auto",anchor_mode="auto",pitch_ratio=2.)
        r["clearance"]["check_mode"]="full_rotation"
        result = generated(r)
        self.assertAlmostEqual(result["summary"]["pitch_z_mm"],math.sqrt(50)+.7,places=5)
        self.assertAlmostEqual(result["summary"]["pitch_x_mm"],2*result["summary"]["pitch_z_mm"])
        self.assertEqual(check_rotation_envelope(result["project"])["status"],"certified")

    def test_diagonal_distant_grid_neighbour_is_not_missed(self):
        r = recipe()
        r["grid"].update(columns=3,pitch_x_mm=6.,pitch_z_mm=.4,shear_deg=math.degrees(math.atan(30)))
        r["sites"].append(dict(r["sites"][0],id="s2_0",i=2,j=0))
        result = generated(r)
        self.assertTrue(result["summary"]["warnings"])
        self.assertEqual(check_geometry(result["project"])["status"],"failed")

    def test_mirror_boundary_collision_is_previewed_not_moved(self):
        r=recipe();r["grid"]["origin_x_mm"]=2.
        result=generated(r)
        self.assertEqual(result["recipe"]["grid"]["origin_x_mm"],2.)
        self.assertTrue(result["summary"]["warnings"])
        self.assertEqual(check_geometry(result["project"])["status"],"failed")

    def test_same_xz_different_depth_profiles_are_checked_in_3d(self):
        r=recipe()
        r["depth_profiles"]=[dict(id="central",mode="span",span_mm=2.,count=1,extra_gap_mm=0.),
                             dict(id="ends",mode="span",span_mm=8.,count=2,extra_gap_mm=3.5)]
        r["sites"]=[dict(id="a",enabled=True,position_mode="world",x_mm=10.,z_mm=6.,type_id="square",depth_id="central",angle_group_ids=["angle"]),
                    dict(id="b",enabled=True,position_mode="world",x_mm=10.,z_mm=6.,type_id="square",depth_id="ends",angle_group_ids=["angle"])]
        result=generated(r)
        self.assertFalse(result["summary"]["warnings"])
        self.assertEqual(check_geometry(result["project"])["status"],"passed")

    def test_auto_fixed_anchor_does_not_assume_larger_is_always_feasible(self):
        r=recipe()
        r["grid"].update(pitch_mode="auto",rotation_deg=180.,origin_x_mm=10.,origin_z_mm=20.)
        result=generated(r)
        self.assertAlmostEqual(result["summary"]["pitch_x_mm"],5.7,places=5)
        self.assertEqual(check_geometry(result["project"])["status"],"passed")

    def test_auto_world_exception_is_explicit_error(self):
        r = recipe()
        r["grid"]["pitch_mode"]="auto"
        r["sites"][0].update(position_mode="world",x_mm=8.,z_mm=4.)
        with self.assertRaisesRegex(ValueError,"world"):
            generated(r)

    def test_world_and_local_positions_have_different_transform_rules(self):
        r = recipe()
        r["grid"].update(rotation_deg=45.,origin_x_mm=30.)
        r["sites"][0].update(position_mode="world",x_mm=10.,z_mm=10.)
        r["sites"][1].update(position_mode="local",x_mm=10.,z_mm=10.)
        q=generated(r)["project"]
        bs={b["id"]:b for b in q["bodies"]}
        bind=q["array_recipe"]["body_bindings"]
        self.assertEqual(bs[bind["s0_0:R:1"]]["geometry"]["center_xz_mm"],[10.,10.])
        local=bs[bind["s1_0:R:1"]]["geometry"]["center_xz_mm"]
        self.assertAlmostEqual(local[0],30.)
        self.assertAlmostEqual(local[1],4.+math.sqrt(200))

    def test_stable_ids_disable_and_reenable(self):
        first=generated()["project"]
        original_bindings=copy.deepcopy(first["array_recipe"]["body_bindings"])
        r=copy.deepcopy(first["array_recipe"])
        r["sites"][0]["enabled"]=False
        second=generate_array(first,r)["project"]
        self.assertEqual(len(second["array_recipe"]["managed_body_ids"]),18)
        self.assertEqual(check_recipe_consistency(second),[])
        r=copy.deepcopy(second["array_recipe"])
        r["sites"][0]["enabled"]=True
        third=generate_array(second,r)["project"]
        self.assertEqual(third["array_recipe"]["body_bindings"],original_bindings)
        self.assertEqual(check_recipe_consistency(third),[])

    def test_disabled_outside_grid_cell_can_be_retained_for_resize(self):
        r=recipe();r["grid"]["columns"]=1
        self.assertTrue(validate_recipe(r))
        for site in r["sites"]:
            if site["i"]==1:site["enabled"]=False
        self.assertEqual(validate_recipe(r),[])
        self.assertEqual(generated(r)["summary"]["sites"],2)

    def test_managed_ids_and_external_binding_cannot_be_forged(self):
        q=generated()["project"]
        r=copy.deepcopy(q["array_recipe"])
        r["managed_body_ids"].pop()
        with self.assertRaisesRegex(ValueError,"内側磁石全体"):
            generate_array(q,r)
        r=recipe()
        r["body_bindings"]["s0_0:R:0"]="steel"
        with self.assertRaisesRegex(ValueError,"置換対象外"):
            generated(r)

    def test_mutated_generated_geometry_variables_and_constraints_rejected(self):
        p=generated()["project"]
        for kind in ("geometry","Br","variable","constraints","binding"):
            q=copy.deepcopy(p)
            body=next(b for b in q["bodies"] if b.get("array_site_id"))
            if kind=="geometry":body["geometry"]["vertices_mm"][0][0]+=.1
            if kind=="Br":body["magnetization"]["Br_T"][0]+=.1
            if kind=="variable":q["design_variables"][0]["value_deg"]+=1
            if kind=="constraints":q["constraints"]["minimum_gap_mm"]+=.1
            if kind=="binding":q["array_recipe"]["body_bindings"].pop(next(iter(q["array_recipe"]["body_bindings"])))
            with self.subTest(kind=kind):self.assertTrue(check_recipe_consistency(q))

    def test_unmanaged_inner_and_ghost_variable_cannot_hide(self):
        p=generated()["project"]
        q=copy.deepcopy(p)
        extra=copy.deepcopy(next(b for b in q["bodies"] if b.get("array_site_id")))
        extra["id"]="inner_unmanaged"
        for key in list(extra):
            if key.startswith("array_"):extra.pop(key)
        extra["group_id"]=None
        q["bodies"].append(extra)
        self.assertTrue(check_recipe_consistency(q))
        extra["id"]="anonymous_magnet"
        self.assertTrue(check_recipe_consistency(q))
        q=copy.deepcopy(p)
        ghost=copy.deepcopy(q["design_variables"][0]);ghost.update(id="ghost",body_ids=[])
        q["design_variables"].append(ghost)
        self.assertTrue(check_recipe_consistency(q))

    def test_magnetic_drift_above_numerical_roundoff_is_rejected(self):
        q=generated()["project"]
        b=next(b for b in q["bodies"] if b.get("array_site_id"))
        b["magnetization"]["Br_T"][0]+=1e-9
        self.assertTrue(check_recipe_consistency(q))

    def test_zero_br_and_depth_type_overrides_keep_magnetic_domains(self):
        r=recipe()
        r["types"].append(dict(r["types"][0],id="zero",Br_T=0.))
        r["sites"][0]["type_id_by_depth_group"]=["zero","square"]
        q=generated(r)["project"]
        bs={b["id"]:b for b in q["bodies"]}; bind=q["array_recipe"]["body_bindings"]
        self.assertEqual(bs[bind["s0_0:R:1"]]["magnetization"]["Br_T"],[0.,0.,0.])
        self.assertAlmostEqual(bs[bind["s0_0:R:1"]]["magnetization"]["mu_r"],1.05)
        self.assertAlmostEqual(math.hypot(*bs[bind["s0_0:R:0"]]["magnetization"]["Br_T"]),1.28)
        self.assertEqual(check_recipe_consistency(q),[])

    def test_coupled_circle_mode_and_magnetic_rotation_preserved(self):
        r=recipe()
        r["types"][0].update(kind="circle",radius_mm=2.5)
        r["angle_groups"][0].update(right_shape_sign=0,value_deg=45.)
        q=generated(r)["project"]
        b=next(b for b in q["bodies"] if b.get("array_side")=="R")
        self.assertEqual(b["magnetization"]["mode"],"coupled")
        self.assertEqual(b["rotation_sign"],1)
        self.assertAlmostEqual(b["magnetization"]["Br_T"][0],-1.28/math.sqrt(2))

    def test_invalid_finite_integer_and_mode_inputs(self):
        r=recipe();r["clearance"]["minimum_mm"]=0
        self.assertTrue(validate_recipe(r))
        for field,value in (("columns",2.5),("rows",True),("rotation_deg",float('nan')),("shear_deg",89.),("pitch_ratio",0.)):
            r=recipe();r["grid"][field]=value
            with self.subTest(field=field):self.assertTrue(validate_recipe(r))
        r=recipe();r["angle_groups"][0]["mode"]="magnetization"
        self.assertTrue(validate_recipe(r))
        r=recipe();r["angle_groups"][0]["mode"]="fixed"
        self.assertTrue(validate_recipe(r))
        r=recipe();r["depth_profiles"][0]["count"]=8
        self.assertTrue(validate_recipe(r))


if __name__ == '__main__':
    unittest.main()
