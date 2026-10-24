"""Read the new cold initial state, without a solve, for the fixed-main-tilt comparison."""
import os
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
from pathlib import Path
import ctypes
import json
import time
import numpy as np
import ngsolve as ng
from netgen.meshing import Mesh as NGMesh
from solve_initial import B
from native_backend import PointLocationCache
from roi_evaluation import quadrature, metrics_from_vectors
from material_law import steel_statistics, SteelLaw

R = Path(__file__).resolve().parents[1]


def main():
    started = time.perf_counter()
    if os.name == 'nt':
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x00004000):
            raise OSError('Cannot set BELOW_NORMAL process priority')
    ng.SetNumThreads(1)
    config = json.loads((R / 'config/case.json').read_text())
    trial = json.loads((R / 'config/trial.json').read_text())
    initial = json.loads((R / 'results/initial_diagnosis.json').read_text())['initial']
    raw = NGMesh(dim=2)
    raw.Load(str(R / 'meshes/base/mesh.vol'))
    mesh = ng.Mesh(raw)
    fes = ng.H1(mesh, order=3, dirichlet='outer')
    gf = ng.GridFunction(fes)
    gf.Load(str(R / 'inputs/new_initial.sol'))
    field = B(gf)
    cache = PointLocationCache()
    rows = []
    for label, z in [('previous_fourlayer_height', trial['previous_z_mm']),
                     ('new_tilted_stationary_height', initial['z_mm'])]:
        roi = dict(config['ROI'])
        roi['center_mm'] = [0, z]
        xx, zz, weights = quadrature(roi, nradius=100, nangle=400)
        values = cache.evaluate(field, mesh, (xx, zz), 'saved-initial', .001)
        center = np.asarray(field(mesh(0, z * .001)))
        metrics, _ = metrics_from_vectors(values, weights, center)
        magnitude = np.linalg.norm(values, axis=-1)
        metrics.update(nradius=100, nangle=400, p2p_T=float(np.ptp(magnitude)),
                       p2p_mean_ppm=float(np.ptp(magnitude) / metrics['ROI_mean_Bmag_T'] * 1e6))
        h = .025
        sample = cache.evaluate(field, mesh,
                                (np.array([h, -h, 0, 0]), np.array([z, z, z+h, z-h])),
                                'saved-initial', .001)
        norms = np.linalg.norm(sample, axis=-1)
        gradient = (norms[[0, 2]] - norms[[1, 3]]) / (2*h)
        rows.append(dict(label=label, z_mm=z, center_vector_T=center.tolist(),
                         native_gradient_h025_T_per_mm=gradient.tolist(), ROI=metrics))
    law = SteelLaw(config['steel']['selected'], config['steel']['tail'], config['steel']['tail_transition_T'])
    steel = steel_statistics(mesh, field, law.bh[-1, 0])
    steel.update(samples_above_table_endpoint=int(round(steel['samples'] * steel['fraction_samples_above_table_endpoint'])),
                 extension_law=config['steel']['tail'], extension_transition_T=config['steel']['tail_transition_T'],
                 extension_formula=law.metadata['tail_formula'], sample_fraction_is_area_fraction=False)
    result = dict(source_solution='inputs/new_initial.sol', nonlinear_solve_performed=False,
                  ndof=fes.ndof, threads=1, records=rows, steel=steel, elapsed_s=time.perf_counter()-started)
    (R / 'results/initial_reference_diagnostics.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
