"""Geometry-only proposal from the user's 100x70 mm sketch; never runs a solver."""
from pathlib import Path
import json, math, shutil, datetime

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'runs/layout_rect5_depth70_gap05_20261106_v1'
assert R.is_dir() and R.resolve().parent==(ROOT/'runs').resolve()
archive=R/'source/default_template'
archive.mkdir(parents=True,exist_ok=False)
for name in ('code','config','inputs_2d'):
    src=(R/name).resolve(); dst=(archive/name).resolve()
    assert src.is_relative_to(R.resolve()) and dst.is_relative_to(R.resolve())
    shutil.move(str(src),str(dst))
(R/'code').mkdir();(R/'config').mkdir()
a=5.;gap=.5;radius=a/math.sqrt(2);minimum_pitch=2*radius+gap;pitch=7.60
xs=[(k-1.5)*pitch for k in range(4)]
zs=[4.05+k*pitch for k in range(3)]
inner=[dict(id=f'inner_c{c+1}_r{r+1}',center_xyz_mm=[x,0,z],dimensions_xyz_mm=[5,70,5],initial_shape_angle_deg=0,initial_magnetization_unit=[-1,0,0]) for r,z in enumerate(zs) for c,x in enumerate(xs)]
cfg=dict(status='geometry_proposal_only',solve_authorized=False,optimization_authorized=False,
    new_field_solves=0,new_meshes=0,created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    coordinate_system='x horizontal, y depth, z up; central yoke top z=0',
    source='User-attached schematic in current message; dimensions override former cylinder model',
    confirmed_from_image=dict(depth_mm=70,yoke_width_mm=100,yoke_thickness_mm=10,outer_cross_section_xz_mm=[30,20],outer_grade='N35H',inner_cross_section_xz_mm=[5,5],inner_count=12,ROI_center_z_mm=40,ROI_diameter_xy_mm=15,ROI_vertical_full_size_mm=3),
    assumptions_pending_confirmation=dict(inner_shape_rotates=True,rotation_axis='y through each fixed center',angle_range_for_clearance='arbitrary full rotation; conservative for a restricted angle range',depth_segmentation='none; all parts extend from y=-35 to +35 mm',ROI_shape='volume ellipsoid, full xyz dimensions15x15x3mm',inner_material='unconfirmed: N35H or previous N40',outer_angle_variables=False,inner_strength='fixed1 proposal',symmetry='left/right mirror pairs; 6 independent inner shape/magnetization angles if later optimized',objective='not assigned; no field computation or optimization in this task'),
    yoke=dict(x_mm=[-50,50],y_mm=[-35,35],z_mm=[-10,0],slits=False,steel_law='not assigned'),
    outer=[dict(id='outer_L',x_mm=[-50,-20],y_mm=[-35,35],z_mm=[0,20],magnetization_unit=[0,0,1]),dict(id='outer_R',x_mm=[20,50],y_mm=[-35,35],z_mm=[0,20],magnetization_unit=[0,0,-1])],
    ROI=dict(shape='ellipsoid_proposed',full_dimensions_xyz_mm=[15,15,3],center_xyz_mm=[0,0,40]),
    inner=inner,placement=dict(rotation_envelope_radius_mm=radius,theoretical_minimum_pitch_mm=minimum_pitch,center_pitch_mm=pitch,x_columns_mm=xs,z_rows_mm=zs,
      rationale='Compact symmetric uniform4-column3-row layout; x-z centers are proposed, not dimensioned in the sketch. Bottom gap also protected against yoke.'))
(R/'config/layout_proposal.json').write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(R/'config/experiment.json').write_text(json.dumps(dict(solve_authorized=False,optimization_authorized=False,purpose='geometry drawing only; solver configuration not prepared'),indent=2)+'\n',encoding='utf8')
(R/'README_CASE.txt').write_text('奥行70 mm矩形磁石案：条件整理と断面図のみ。磁場求解・最適化・メッシュ生成は未実施。\nconfig/layout_proposal.json の未確定条件を確認してから数値モデルを準備する。\n旧D05テンプレートはsource/default_template内に隔離しており本案の計算条件ではない。\n',encoding='utf8')
print(json.dumps(dict(run=str(R),pitch_mm=pitch,x_columns=xs,z_rows=zs,new_field_solves=0)))
