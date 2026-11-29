"""Shared RF evaluation contract for single, sweep, and optimization preparation.

Stage one produces geometry and reproducible problem keys only.  Numerical
results stay absent until a separately verified RF solver is connected.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from .rf_geometry import build_geometry
from .rf_schema import MODEL_VERSION, normalize_design
from .rf_results import SOURCE_HASHES, capabilities, digest

FORMAT = 'magnet-rf-evaluation/1.0'
MODES = ('rf_single', 'rf_sweep', 'rf_optimize')


def runtime_digest():
    """Content identity also works inside the immutable per-job code snapshot."""
    directory = Path(__file__).resolve().parent
    names = sorted({path.name for path in directory.glob('rf_*.py')} |
                   {'geometry.py','native_field_reader.py','nmr_physics.py'})
    return digest({name: hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in names})


def evaluation_keys(design, *, implementation_digest=None):
    """Separate EM, external-circuit, NMR and comparison identities.

    These are problem identities, not a claim that an EM field is cached.
    A circuit topology changing the conductor/port layout belongs to the EM
    geometry.  Only the external single-port circuit is separated here.
    """
    d = normalize_design(design)
    implementation_digest = implementation_digest or runtime_digest()
    if (not isinstance(implementation_digest, str) or len(implementation_digest) != 64 or
            any(c not in '0123456789abcdef' for c in implementation_digest)):
        raise ValueError('RF実装のSHA256が不正です。')
    source = {key: d['source_dc'].get(key) for key in SOURCE_HASHES}
    source['dc_model_version'] = d['source_dc'].get('dc_model_version')
    active_winding = d[d['coil']['kind']]
    # The receiver's sample and temperatures can affect the EM material model;
    # receive bandwidth/NF/observation do not change the underlying port solve.
    sample = {key: d['receiver'][key] for key in ('sample', 'temperature_K', 'coil_temperature_K')}
    em = digest(dict(model_version=MODEL_VERSION, implementation_digest=implementation_digest,
                     source=source, coil=d['coil'], winding=active_winding,
                     coatings=d['coatings'], materials=d['materials'],
                     numerics=d['numerics'], sample=sample))
    circuit = digest(dict(em=em, circuit=d['circuit']))
    nmr = digest(dict(circuit=circuit, receiver=d['receiver']))
    comparison = digest(dict(nmr=nmr, optimization=d['optimization']))
    return dict(em=em, circuit=circuit, nmr=nmr, comparison=comparison,
                implementation_digest=implementation_digest)


def evaluate_rf_design(project, design, *, mode='rf_single', execute=False,
                       implementation_digest=None):
    """Prepare a source-verified design supplied by RfService; never solve FEM."""
    if mode not in MODES:
        raise ValueError('RFジョブの種類が不正です。')
    if execute:
        raise ValueError('条件準備の評価関数は求解しません。CPU単発RFジョブを明示的に起動してください。')
    normalized = normalize_design(design)
    geometry = build_geometry(project, normalized)
    keys = evaluation_keys(normalized, implementation_digest=implementation_digest)
    return dict(format=FORMAT, mode=mode,
                status='prepared' if geometry['validation']['status'] == 'passed' else 'invalid',
                design=normalized, geometry=geometry, cache_keys=keys,
                model_version=MODEL_VERSION, implementation_digest=keys['implementation_digest'],
                capabilities=capabilities(),
                verification=dict(numerical='not_run', model='geometry_only', measurement='not_verified'),
                results=dict(Qcoil=None, Qinternal=None, Qloaded=None, snr=None),
                new_FEM_solves=0)
