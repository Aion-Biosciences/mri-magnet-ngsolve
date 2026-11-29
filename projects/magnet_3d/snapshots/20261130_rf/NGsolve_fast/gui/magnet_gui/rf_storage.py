"""Pure RF result size arithmetic. No allocations, files, meshes, or solves.

Counts are user estimates until a solver supplies actual DOF/grid counts.
The bundle limit is on uncompressed contents as well as the archive file.
"""
from __future__ import annotations

from .rf_schema import normalize_design

BUNDLE_LIMIT_BYTES = 2*1024**3


def _bytes(value, name, nullable=False):
    if nullable and value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 2**53-1:
        raise ValueError(name+': 0以上の安全な整数bytesで指定してください。')
    return value


def estimate_storage(design, base_bundle_bytes=None, *, bundle_limit_bytes=BUNDLE_LIMIT_BYTES):
    """Estimate uncompressed storage; unknown components never become zero.

    base_bundle_bytes includes the retained DC result and its source metadata.
    `other_bytes` is the proposed extra RF manifest, conditions, traces, etc.
    An empty full-field frequency list means one central-frequency state; its
    frequency may remain unknown. This does not invent a solver DOF count.
    """
    d = normalize_design(design)
    s = d['storage']
    limit = _bytes(bundle_limit_bytes, '結果一式上限')
    if limit == 0:
        raise ValueError('結果一式上限は0より大きい必要があります。')
    base = _bytes(base_bundle_bytes, '参照DCデータ容量', nullable=True)
    states = len(s['full_field_frequencies_hz']) or 1
    dofs_a, dofs_v = s['complex_dofs_a'], s['complex_dofs_v']
    native = None if dofs_a is None or dofs_v is None else 16*(dofs_a+dofs_v)*states
    points, fields = s['vector_grid_points'], s['save_vector_fields']
    grid = 0 if not fields else None if points is None else 48*points*len(fields)*states
    components = dict(source_dc_bytes=base, native_complex_av_bytes=native,
                      sampled_complex_vectors_bytes=grid, rf_mesh_bytes=s['mesh_bytes'],
                      other_rf_bytes=s['other_bytes'])
    known = sum(value for value in components.values() if value is not None)
    unknown = [key for key, value in components.items() if value is None]
    complete = not unknown
    total = known if complete else None
    fits = False if known > limit else (known <= limit if complete else None)
    notes = ['自由度・標本点数は入力した見積りです。RFソルバーの実測容量ではありません。',
             '圧縮前のデータ量です。圧縮率による削減を前提に上限判定しません。',
             '不明な項目は0として扱わず、容量が未確定であることを表示します。']
    if not s['full_field_frequencies_hz']:
        notes.append('完全場の保存周波数が未指定のため、中心周波数1状態として見積もります。')
    if fits is False:
        notes.append('既知分だけでも結果一式の上限を超えます。保存対象を明示的に見直してください。自動間引きはしません。')
    return dict(format='magnet-rf-storage-estimate/1.0',
                status='estimated' if complete else 'partial',
                precision='complex128', complex_scalar_bytes=16, complex_vector3_bytes=48,
                full_field_state_count=states, full_field_frequencies_hz=s['full_field_frequencies_hz'],
                vector_fields=fields, components=components, known_total_bytes=known,
                estimated_total_bytes=total, unknown_components=unknown,
                bundle_limit_bytes=limit, fits_bundle_limit=fits,
                automatically_omitted_data=False, solver_measured=False, notes=notes)
