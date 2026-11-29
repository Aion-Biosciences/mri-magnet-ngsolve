"""Explicit saved-field postprocessing validation: no FEM solve or mesh edits."""
from pathlib import Path
import copy
import json
import math
import tempfile
import time

import numpy as np
from scipy.stats import qmc

from magnet_gui.native_field_reader import NativeFieldReader
from magnet_gui.nmr_physics import GAMMA_HZ_T, coil_field_T_per_A, signal_density_complex_V_m3
from magnet_gui.nmr_service import NmrService
from magnet_gui.repository import Repository
from magnet_gui.result_bundle import sha_file


def validate(root, result_id):
    run = root/'runs'/result_id
    # Every original result/config file is evidence; record and check all hashes.
    before = {p.relative_to(run).as_posix(): sha_file(p) for folder in ('output', 'config')
              for p in (run/folder).rglob('*') if p.is_file()}
    repository = Repository(root)
    service = NmrService(root, repository)
    start = time.perf_counter()
    standard = service.evaluate(result_id, {})['evaluation']
    standard_seconds = time.perf_counter()-start
    fine_settings = copy.deepcopy(standard['settings'])
    fine_settings['accuracy'] = 'fine'
    start = time.perf_counter()
    fine_payload = service.evaluate(result_id, fine_settings)
    fine = fine_payload['evaluation']
    fine_seconds = time.perf_counter()-start
    # Independent scrambled point set: same underlying saved FEM field, different
    # sample sequence from the production deterministic refinement hierarchy.
    project = repository.load_case(result_id)
    center = np.array(project['roi']['center_mm'])
    radii = np.array(project['roi']['full_dimensions_mm'])/2
    u = qmc.Sobol(3, scramble=True, seed=20261129).random_base2(19)
    r, c, angle = np.cbrt(u[:,0]), 2*u[:,1]-1, 2*np.pi*u[:,2]
    points = center+r[:,None]*np.column_stack((np.sqrt(1-c*c)*np.cos(angle),
                      np.sqrt(1-c*c)*np.sin(angle), c))*radii
    start = time.perf_counter()
    with NativeFieldReader(run) as reader:
        B = reader.evaluate_air(points)
    active = np.abs(GAMMA_HZ_T*np.linalg.norm(B, axis=1)-fine['center_frequency_hz']) <= 10000
    volume = fine['excitation']['roi_volume_mm3']*float(np.mean(active))
    phasor = np.sum(signal_density_complex_V_m3(B[active],
        coil_field_T_per_A(points[active], fine['coil']), np.array(fine['transmit_phase_axis'])))
    rms = abs(phasor)*fine['excitation']['roi_volume_mm3']*1e-9/len(points)/math.sqrt(2)
    independent = dict(method='Scrambled Sobol, independent seed 20261129', points=len(points),
        volume_mm3=volume, percent=100*float(np.mean(active)), signal_rms_V=float(rms),
        seconds=time.perf_counter()-start)
    independent['percentage_point_difference'] = abs(independent['percent']-fine['excitation']['percent'])
    independent['signal_relative_difference'] = abs(rms/fine['q_results'][0]['signal_rms_V']-1)
    assert fine['excitation']['convergence']['converged'], fine['excitation']['convergence']
    assert independent['percentage_point_difference'] < .1, independent
    assert independent['signal_relative_difference'] < .005, independent
    assert abs(fine['q_results'][2]['snr']/fine['q_results'][0]['snr']-math.sqrt(2)) < 1e-12
    assert fine['coil']['minimum_magnet_clearance_mm'] >= 1
    start = time.perf_counter()
    export = service.export(result_id, fine_settings, fine['evaluation_id'])
    bundle = repository.bundles.find(export['id'])
    # Only the new portable bundle is made available to the isolated workspace.
    with tempfile.TemporaryDirectory(prefix='nmr-portable-') as temporary:
        isolated_root = Path(temporary)
        isolated_repo = Repository(isolated_root)
        isolated_repo.bundles.import_file(bundle)
        restored = NmrService(isolated_root, isolated_repo).get(export['id'])
        assert restored['evaluation'] == fine
        assert not (isolated_root/'runs').exists()
        with NativeFieldReader(isolated_repo._run(export['id'])) as reader:
            restored_B = reader.evaluate_air([center])[0]
        np.testing.assert_allclose(restored_B, fine['center_B_T'], rtol=1e-13, atol=1e-15)
        portable = dict(evaluation_exact_match=True, source_runs_present=False,
                        native_center_B_exact_match=True, seconds=time.perf_counter()-start)
    after = {name:sha_file(run/name) for name in before}
    assert before == after
    report = dict(format='magnet-nmr-validation/1.0', status='passed', source_run=result_id,
        source_completed_at=json.loads((run/'worker_status.json').read_text(encoding='utf-8')).get('finished_at'),
        standard=standard, fine=fine, independent=independent,
        timings=dict(standard_seconds=standard_seconds, fine_seconds=fine_seconds),
        portable=portable, exported_bundle=str(bundle), bundle_bytes=bundle.stat().st_size,
        source_files_unchanged=len(before), source_sha256=before, new_FEM_solves=0,
        note='Timing includes cache if an identical assessment existed. Refinement differences are not certified FEM or RF-model error bounds.')
    target=root/'gui/validation/nmr_saved_result_20261129.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(dict(report=str(target), source=result_id, center_frequency_hz=fine['center_frequency_hz'],
        excitation=fine['excitation'], coil=fine['coil'], q_results=fine['q_results'],
        independent=independent, portable=portable, bundle=str(bundle), bundle_bytes=report['bundle_bytes'],
        source_files_unchanged=len(before)),ensure_ascii=False,indent=2))


if __name__ == '__main__':
    validate(Path(__file__).resolve().parents[2], 'gui_20261129_132523_f5bd074e')
