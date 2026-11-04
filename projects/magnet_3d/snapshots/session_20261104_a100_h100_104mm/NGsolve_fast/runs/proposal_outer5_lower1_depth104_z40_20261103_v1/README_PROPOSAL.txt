104 mm / outer 20 mm cubes x 5 per side / ROI z40 geometry proposal

This is a geometry-only proposal awaiting user review of the image. No magnetic
field solve or optimization has been started. Do not run the inherited template
solver scripts. The optimization entry point is intentionally blocked. A future
compute run needs server authentication, environment verification and new
numerical/adjoint validation; no Lambda login or transfer was performed here.

Source: opt_outer2_lower1_depth62_z40_20261102_v1. Existing sources are unchanged.
Inner: 90 magnets; 5 segments of19.6 mm with4 gaps of1.5 mm. Outer:10 magnets;
each side has5 cubes20x20x20 mm separated by4 gaps of1 mm. Total y span -52..52 mm.
The lower20 inner prisms remain1 mm lower. Other x-z centers are unchanged.
Outer reduced angles: end pair, near pair, center. All start at13.392341459150723deg.
Inner27 original initial angles are retained, for30 variables total.
ROI: volume ellipsoid15x10x3 mm at(0,0,40) mm; z0 is the central yoke top.
Slits: y[-32,-31],[-11,-10],[10,11],[31,32] mm in outer chamfer footprints only.
Floor z-9 mm; bottom z-12 mm; continuous bottom thickness3 mm. Central yoke intact.

Validation: initial physical gaps, CAD non-overlap/contact, one closed connected
yoke, x/y reflection, analytic/CAD volumes, all8 outer-bound corner combinations,
slit air and continuous steel probes, reduced constraint Jacobian and shared
geometric displacement derivatives. Only an isolated yoke surface mesh was made
for the drawing; no full air mesh or field evaluation. Manufacturing details are
not certified. Existing numerical guard problems are not claimed to be solved.

Image: output/geometry_proposal_104mm.png (one self-contained proposal plate).
Initial angles: output/initial_angles.csv. Yoke CAD: output/yoke_proposal_mm.step.
Evidence: validation/geometry_proposal.json and validation/visual_QA.json.
Reproduction scripts: outer5_lower1_depth104_z40_proposal/{prepare,validate,render}.py
in the project root. Prepare only into a new run; do not overwrite this evidence.
