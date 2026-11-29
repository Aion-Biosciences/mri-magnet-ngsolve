"""Explicit, bounded Chapter 3 integration run through the real GUI job service.

This is a numerical solve, never part of default dry-run/test discovery.
Each invocation obtains its own tools/manage.py local-profile run.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'gui'))
for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', default='gui_20261129_132523_f5bd074e')
    parser.add_argument('--kind', choices=('pcb', 'litz'), required=True)
    parser.add_argument('--material-scenario', default='nominal_assumed',
                        choices=('nominal_assumed', 'low_mu_assumed', 'high_mu_assumed'))
    parser.add_argument('--inner-mm', type=float, default=10.)
    parser.add_argument('--lead-mm', type=float, default=None)
    parser.add_argument('--strands', type=int, default=20)
    parser.add_argument('--bundle-mm', type=float, default=.3)
    parser.add_argument('--cu-um', type=float, default=0.)
    parser.add_argument('--coverage', choices=('all', 'top'), default='all')
    parser.add_argument('--maxh-mm', type=float, default=12.)
    parser.add_argument('--body-maxh-mm', type=float, default=2.)
    parser.add_argument('--observation-maxh-mm', type=float, default=.5)
    parser.add_argument('--padding-mm', type=float, default=57.)
    parser.add_argument('--max-dofs', type=int, default=160000)
    parser.add_argument('--max-wall-minutes', type=float, default=120.)
    args = parser.parse_args()
    from magnet_gui.repository import Repository
    from magnet_gui.rf_service import RfService
    from magnet_gui.rf_scenarios import apply_scenario
    from magnet_gui.result_bundle import sha_file
    from magnet_gui.jobs import write
    service = RfService(ROOT, Repository(ROOT))
    source = ROOT/'runs'/args.source
    before = {p.relative_to(source).as_posix(): sha_file(p)
              for p in sorted((source/'output').rglob('*')) if p.is_file()}
    context = service.context(args.source)
    design = apply_scenario(context['design'], args.material_scenario)
    design['label'] = f'第3章通し検証 {args.kind.upper()} 1巻 Cu{args.cu_um:g}µm {args.material_scenario}'
    design['coil'].update(kind=args.kind, turns=1, inner_diameter_m=args.inner_mm*.001)
    if args.lead_mm is not None:
        design['coil']['lead_length_m'] = args.lead_mm*.001
    design['pcb'].update(layers=1, nominal_oz=1, copper_thickness_m=35e-6,
                         trace_width_m=.0005, connection='series')
    design['litz'].update(strands=args.strands, bare_diameter_m=40e-6,
                          bundle_diameter_m=args.bundle_mm*.001, product_id=f'unconfirmed_40um_{args.strands}')
    design['coatings'].update(contact='conductive', contact_resistance_ohm=0.)
    design['coatings']['additional_cu'].update(target='both' if args.cu_um else 'none',
        thickness_m=args.cu_um*1e-6, coverage=args.coverage)
    design['numerics'].update(order=1, backend='cpu', frequency_hz=None, frequencies_hz=[],
        maxh_m=args.maxh_mm*.001, body_maxh_m=args.body_maxh_mm*.001,
        domain_padding_m=args.padding_mm*.001, conductor_maxh_m=None,
        observation_maxh_m=args.observation_maxh_mm*.001,
        max_complex_dofs=args.max_dofs, max_wall_seconds=args.max_wall_minutes*60.)
    design['storage']['full_field_frequencies_hz'] = []
    # A zero-ESR ideal capacitor is explicit in this benchmark, not a product claim.
    design['circuit'].update(tuning_capacitance_F=None, capacitor_esr_ohm=0.,
        capacitor_esl_H=0., external_coupling='unspecified', external_coupling_beta=None)
    readiness = service.preview(args.source, design)['execution_readiness']
    if not readiness['ready']:
        raise ValueError(json.dumps(readiness, ensure_ascii=False))
    job = service.solve(args.source, design)
    run = ROOT/'runs'/job['id']
    print(json.dumps(dict(job=job['id'], source=args.source), ensure_ascii=False), flush=True)
    previous = None
    while True:
        state = service.jobs.get(job['id'])
        numerical = state.get('numerical_progress') or {}
        key = (state['status'], state.get('stage'), state.get('message'),
               numerical.get('new_FEM_solves'), numerical.get('accepted_frequency_count'),
               numerical.get('frequency_hz'))
        if key != previous:
            print(json.dumps(dict(zip(('status','stage','message','new_FEM_solves',
                                       'accepted_frequency_count','frequency_hz'), key)),
                             ensure_ascii=False), flush=True)
            previous = key
        if state['status'] in ('failed','cancelled','completed','interrupted'):
            break
        time.sleep(2)
    after = {p.relative_to(source).as_posix(): sha_file(p)
             for p in sorted((source/'output').rglob('*')) if p.is_file()}
    if before != after:
        raise AssertionError('The source DC output changed.')
    if state['status'] != 'completed':
        raise RuntimeError(state.get('error') or state.get('message', state['status']))
    # Parent finishes archive validation after the worker marks its field complete.
    while (ROOT/'gui/solver.active').is_file():
        time.sleep(1)
    result = service.device_report(job['id'])
    archive = service.export_device_result(job['id'])
    restored = service.device_report(archive['id'])
    if restored != result:
        raise AssertionError('Portable RF report differs after reload.')
    report = dict(job=job['id'], archive=archive, source_dc_unchanged=True,
        source_dc_file_count=len(before), portable_report_exact=True,
        em=result['em'], circuit=result['circuit'], nmr=result['nmr'],
        runtime_manifest=result.get('runtime_manifest'), elapsed_seconds=result.get('elapsed_s'))
    write(run/'validation/integration.json', report)
    print(json.dumps(dict(job=job['id'], archive=archive, Qinternal=result['circuit'].get('Qinternal'),
        snr=result['nmr'].get('snr_terminal_ideal_t0'), roi_percent=result['nmr']['excitation']['roi_percent'],
        source_dc_unchanged=True, portable_report_exact=True), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
