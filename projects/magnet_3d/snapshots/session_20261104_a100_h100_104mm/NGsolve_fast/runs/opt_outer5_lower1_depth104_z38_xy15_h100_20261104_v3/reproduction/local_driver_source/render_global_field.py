"""Read an accepted saved field and render actual B; never solve or optimize."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

P = Path(__file__).resolve().parents[1]
R = P / 'runs' / 'opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3'
OUT = R / 'output'
STEM = 'global_field_streamlines_v2'
parser = argparse.ArgumentParser()
parser.add_argument('--probe', action='store_true')
parser.add_argument('--reuse-samples', action='store_true')
args = parser.parse_args()
sys.path.insert(0, str(R / 'code'))
import ngsolve as ng
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.colors import LogNorm
from matplotlib.patches import Ellipse, Polygon, Rectangle
from matplotlib.lines import Line2D
import psutil
from forward3d import field
from material_inverse import InverseSteel

ng.SetNumThreads(1)
if args.probe:
    print(json.dumps(dict(ngsolve=ng.__version__, matplotlib=matplotlib.__version__,
        python_processes=[dict(pid=p.pid, name=p.info['name'])
            for p in psutil.process_iter(['name'])
            if 'python' in (p.info['name'] or '').lower()])), flush=True)
    raise SystemExit(0)

start = time.monotonic()
for suffix in ('.png', '.npz', '.json'):
    assert not (OUT / (STEM + suffix)).exists(), 'Refusing to overwrite an existing artifact'
F = R / 'results' / 'endpoint_cold'
read = lambda p: json.loads(p.read_text())
metrics = read(F / 'endpoint.json')
checks = read(R / 'independent_checks' / 'results.json')
cfg = read(F / 'case3d.json')
assert checks['accepted'] and metrics['accepted']
assert metrics['nonlinear_residual'] < 1e-12
assert cfg['depth_mm'] == 104
center = np.asarray(cfg['ROI']['center_xyz_mm'])
assert np.array_equal(center, [0, 0, 38])
assert cfg['ROI']['full_dimensions_xyz_mm'] == [15, 15, 3]
paths = [F / n for n in ('mesh.vol', 'potential.sol', 'case3d.json', 'endpoint.json')]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before = {p.relative_to(P).as_posix(): sha(p) for p in paths}
mesh = ng.Mesh(str(F / 'mesh.vol'))
fes = ng.H1(mesh, order=metrics['order'], dirichlet='outer')
phi = ng.GridFunction(fes)
phi.Load(str(F / 'potential.sol'))
Bcf = field(mesh, phi, cfg, InverseSteel())
assert fes.ndof == metrics['DOF']

def sample(x, z, name):
    xx, zz = np.meshgrid(x, z)
    xyz = np.column_stack((xx.ravel(), np.zeros(xx.size), zz.ravel()))
    assert np.max(np.abs(xyz)) < metrics['extent_mm']
    chunks = []
    for first in range(0, len(xyz), 40000):
        p = xyz[first:first + 40000] * .001
        mp = mesh(*p.T)
        assert np.all(mp['nr'] >= 0), 'Points outside the finite element mesh'
        v = np.asarray(Bcf(mp)).reshape(-1, 3)
        assert np.isfinite(v).all(), 'Undefined field sample'
        chunks.append(v)
    B = np.concatenate(chunks).reshape(len(z), len(x), 3)
    print(json.dumps(dict(stage='sampled', view=name, points=len(xyz),
        B_T_min=float(np.linalg.norm(B, axis=-1).min()),
        B_T_max=float(np.linalg.norm(B, axis=-1).max()))), flush=True)
    return B

if args.reuse_samples:
    saved = np.load(OUT / 'global_field_streamlines_v1.npz')
    x, z, B, xf, zf, Bf = [saved[k] for k in ('x_mm', 'z_mm', 'B_T', 'domain_x_mm', 'domain_z_mm', 'domain_B_T')]
    original = read(OUT / 'global_field_streamlines_v1.json')
    assert original['source_hashes'] == before
    roi_error = original['ROI_reload_max_error_T']
else:
    with ng.TaskManager():
        x = np.linspace(-85, 85, 1135)
        z = np.linspace(-45, 90, 901)
        B = sample(x, z, 'main')
        xf = np.linspace(-479.5, 479.5, 601)
        zf = xf.copy()
        Bf = sample(xf, zf, 'finite_domain')
        roi = np.load(F / 'ROI.npz')
        points = roi['points_mm'] * .001
        mp = mesh(*points.T)
        for key in ('x', 'y', 'z', 'nr', 'VorB', 'facetnr', 'eb'):
            mp[key] = roi['mapped_' + key]
        roi_error = float(np.max(np.abs(np.asarray(Bcf(mp)).reshape(-1, 3) - roi['B_T'])))
assert roi_error < 1e-10, 'Loaded field does not match the verified ROI samples'

if not args.reuse_samples:
    np.savez_compressed(OUT / (STEM + '.npz'), x_mm=x, z_mm=z, B_T=B,
        domain_x_mm=xf, domain_z_mm=zf, domain_B_T=Bf, plane_y_mm=0.)
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11,
    'axes.titlesize': 13, 'axes.labelsize': 12, 'figure.facecolor': '#f7f9fc',
    'axes.facecolor': '#edf2f7', 'axes.edgecolor': '#64748b',
    'text.color': '#152438', 'axes.labelcolor': '#152438',
    'xtick.color': '#334155', 'ytick.color': '#334155'})
fig = plt.figure(figsize=(16, 10.3))
gs = fig.add_gridspec(2, 2, width_ratios=[3.3, 1.05], height_ratios=[1, 1],
    left=.06, right=.965, bottom=.16, top=.86, wspace=.12, hspace=.16)
ax = fig.add_subplot(gs[:, 0])
small = fig.add_subplot(gs[0, 1])
notes = fig.add_subplot(gs[1, 1]); notes.axis('off')
norm = LogNorm(vmin=.05, vmax=2500.)
cmap = 'magma'

def outlines(a, thin=False):
    for s in cfg['layout']['solids']:
        lo, hi = s['y_interval_mm']
        if not lo < 0 < hi:
            continue
        name = s['name']
        color = '#66e0ff' if name == 'steel' else '#ffffff'
        patch = Polygon(s['vertices_mm'], closed=True, facecolor='none',
            edgecolor=color, linewidth=.6 if thin else 1.35, zorder=7)
        if not thin:
            patch.set_path_effects([pe.Stroke(linewidth=2.4, foreground='#111827'), pe.Normal()])
        a.add_patch(patch)
    a.add_patch(Ellipse(center[[0, 2]], width=15, height=3, facecolor='none',
        edgecolor='#68ffa2', linewidth=.8 if thin else 2, zorder=8))

def paint(a, xx, zz, bb, density, linewidth, arrowsize):
    mag = np.linalg.norm(bb, axis=-1) * 1000
    im = a.pcolormesh(xx, zz, np.ma.masked_invalid(mag), shading='auto',
        cmap=cmap, norm=norm, rasterized=True)
    # Integrate the measured in-plane vector, preserving signs and magnitude.
    # No manual paths, extrapolation, smoothing or reconnection are applied.
    stream = a.streamplot(xx, zz, np.ma.masked_invalid(bb[:, :, 0]),
        np.ma.masked_invalid(bb[:, :, 2]), density=density, color='#a6dff7',
        linewidth=linewidth, arrowsize=arrowsize, arrowstyle='->',
        minlength=.08, maxlength=8., integration_direction='both', zorder=4)
    stream.lines.set_alpha(.77)
    a.set_aspect('equal')
    a.set_xlabel('x [mm]'); a.set_ylabel('z [mm]')
    a.set_xlim(xx[0], xx[-1]); a.set_ylim(zz[0], zz[-1])
    return im, stream

im, stream = paint(ax, x, z, B, 3.7, .57, .9)
outlines(ax)
ax.set_title('Assembly and surrounding air  |  central section y = 0 mm', pad=12, loc='left')
ax.annotate('ROI: 15 x 3 mm section\ncenter z = 38 mm', xy=(7.5, 38), xytext=(30, 55),
    color='#c0ffd6', fontsize=11, ha='left', va='bottom',
    arrowprops=dict(arrowstyle='-', color='#68ffa2', linewidth=1.3),
    bbox=dict(boxstyle='round,pad=.35', facecolor='#152438', edgecolor='none', alpha=.86),
    zorder=9)
paint(small, xf, zf, Bf, 1.5, .45, .65)
outlines(small, thin=True)
small.add_patch(Rectangle((-85, -45), 170, 135, facecolor='none',
    edgecolor='#68ffa2', linestyle='--', linewidth=1.3, zorder=10))
small.set_xlim(-480, 480); small.set_ylim(-480, 480)
small.set_xticks([-480, 0, 480]); small.set_yticks([-480, 0, 480])
small.tick_params(labelsize=9)
small.set_xlabel('x [mm]', fontsize=10); small.set_ylabel('z [mm]', fontsize=10)
small.set_title('Finite computation domain', fontsize=12, pad=9)

handles = [Line2D([0], [0], color='#3a7a99', lw=1, marker='>', markevery=[1], label='B streamlines + direction'),
    Line2D([0], [0], color='#334155', lw=1.5, label='Magnet outlines (white)'),
    Line2D([0], [0], color='#0099bd', lw=1.7, label='Steel yoke outline (cyan)'),
    Line2D([0], [0], color='#14a256', lw=1.7, label='Ellipsoid ROI (green)')]
notes.legend(handles=handles, loc='upper left', frameon=False, borderaxespad=0,
    fontsize=10, handlelength=2, labelspacing=.8)
notes.text(0, .48, 'VERIFIED CANDIDATE FIELD', fontsize=11, fontweight='bold', transform=notes.transAxes)
notes.text(0, .39, f"ROI mean  {metrics['mean_mT']:.2f} mT\nRaw RMS  {metrics['total_RMS_ppm']:,.0f} ppm\nDepth  104 mm  |  5 segments\n100 magnets; central slice shown",
    fontsize=10.6, linespacing=1.45, va='top', transform=notes.transAxes)
notes.text(0, -.015, 'Dashed box: main view\nOuter boundary: +/-480 mm in x, y, z',
    fontsize=9.2, color='#475569', va='bottom', linespacing=1.5, transform=notes.transAxes)
cax = fig.add_axes([.09, .100, .57, .021])
bar = fig.colorbar(im, cax=cax, orientation='horizontal', extend='both',
    ticks=[.05, .1, .5, 1, 5, 10, 40, 100, 500, 1000, 2500])
bar.ax.set_xticklabels(['0.05', '0.1', '0.5', '1', '5', '10', '40', '100', '500', '1000', '2500'])
bar.ax.tick_params(labelsize=9)
bar.set_label('Magnetic flux density |B| [mT]  -  logarithmic color scale', fontsize=11, labelpad=5)
fig.text(.06, .947, '104 mm magnet design', fontsize=25, fontweight='bold')
fig.text(.06, .910, 'Full-field distribution with magnetic flux lines', fontsize=17, color='#475569')
fig.text(.06, .012,
    'Arrows follow the sampled (Bx, Bz) projection of the 3D field at y = 0. Lines stop at the displayed edges; no exterior field is extrapolated.\n'
    'Streamline spacing is a plotting choice, not a calibrated flux measure. Saved independent p4 solution; no new solve or optimization.',
    fontsize=9.5, color='#475569', linespacing=1.45)
png = OUT / (STEM + '.png')
fig.savefig(png, dpi=220, facecolor=fig.get_facecolor())
plt.close(fig)
after = {p.relative_to(P).as_posix(): sha(p) for p in paths}
assert before == after
norms = np.linalg.norm(B, axis=-1)
strong = norms > 1e-5
record = dict(source='accepted independent cold p4 final field', source_hashes=before,
    sources_unchanged=True, no_new_solve=True, no_optimization=True,
    physical_depth_mm=104, plane_y_mm=0., view_x_mm=[-85, 85], view_z_mm=[-45, 90],
    finite_domain_xyz_half_extent_mm=480, colors='3D |B| in mT, log scale 0.05..2500',
    streamlines='Matplotlib integration of directly sampled Bx,Bz; bilinear grid interpolation; no manual connections',
    main_sample_shape=list(B.shape), sample_spacing_mm=[float(x[1]-x[0]), float(z[1]-z[0])],
    sample_data_file='global_field_streamlines_v1.npz' if args.reuse_samples else STEM+'.npz',
    all_samples_inside_mesh=True, all_samples_finite=True, ROI_reload_max_error_T=roi_error,
    main_B_range_T=[float(norms.min()), float(norms.max())],
    main_By_absolute_max_T=float(np.max(np.abs(B[:, :, 1]))),
    main_By_fraction_percentiles=np.percentile(np.abs(B[:, :, 1][strong])/norms[strong], [50, 95, 99, 100]).tolist(),
    accepted_nonlinear_residual=metrics['nonlinear_residual'], elapsed_s=time.monotonic()-start,
    figure=str(png.relative_to(P)), figure_sha256=sha(png), image_pixels=[3520, 2266],
    image_QA='pending visual inspection')
(OUT / (STEM + '.json')).write_text(json.dumps(record, indent=2)+'\n')
print(json.dumps(record), flush=True)
