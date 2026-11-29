"""Read a verified saved H1 solution in nonmagnetic sample space.

This reader never imports source code from a result, remeshes, calls Curve(),
assembles a form, or solves a PDE. The original model used MU0=4*pi*1e-7;
retain that exact constant rather than changing its constitutive relation.
Thread-count policy is owned by the caller, not changed process-wide here.
"""
from __future__ import annotations

import copy
import math
from pathlib import Path
import threading

import numpy as np

from .job_results import completed
from .result_bundle import read_json, sha_file
from .schema import project_digest, validate_project

MU0 = 4*math.pi*1e-7
AIR_MATERIALS = frozenset(('air', 'air_far', 'air_near', 'air_column', 'air_roi', 'air_axis'))
NATIVE_FILES = ('mesh.vol', 'potential.sol', 'metadata.json', 'project.json', 'case3d.json', 'result.json')
MAX_POINTS = 2_000_000


def _finite(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


class NativeFieldReader:
    """A single native solution, safe to reuse for batched air-only evaluations."""

    def __init__(self, run):
        self.run = Path(run).resolve()
        self._lock = threading.RLock()
        self._closed = False
        if not completed(self.run):
            raise ValueError('NMR評価には収束して保存された完了場が必要です。')
        output = self.run/'output'
        state = output/'field_state'
        manifest_path = output/'field_manifest.json'
        manifest = read_json(manifest_path)
        if (not isinstance(manifest, dict) or manifest.get('format') != 'magnet-field-export/1.0'
                or manifest.get('complete') is not True
                or manifest.get('verification', {}).get('status') != 'passed'):
            raise ValueError('保存3D場の検証記録がありません。')
        indexed = {}
        for entry in manifest.get('files', []):
            if not isinstance(entry, dict) or not isinstance(entry.get('path'), str) or entry['path'] in indexed:
                raise ValueError('保存3D場のファイル目録が不正です。')
            indexed[entry['path']] = entry
        hashes = {}
        for name in NATIVE_FILES:
            relative = 'output/field_state/'+name
            path = state/name
            entry = indexed.get(relative)
            if (entry is None or not path.is_file() or path.is_symlink()
                    or not path.resolve().is_relative_to(self.run)):
                raise ValueError('保存3D場の必須ファイルがありません: '+name)
            if name.endswith('.json') and path.stat().st_size > 16*1024**2:
                raise ValueError('保存3D場のJSONが読込上限を超えています。')
            digest = sha_file(path)
            if digest != entry.get('sha256') or ('bytes' in entry and path.stat().st_size != entry['bytes']):
                raise ValueError('保存3D場のハッシュが一致しません: '+name)
            hashes[relative] = digest
        metadata = read_json(state/'metadata.json')
        project = read_json(state/'project.json')
        cfg = read_json(state/'case3d.json')
        result = read_json(state/'result.json')
        if validate_project(project):
            raise ValueError('保存3D場の条件が不正です。')
        if not all(isinstance(value, dict) for value in (metadata, cfg, result)):
            raise ValueError('保存3D場のメタデータが不正です。')
        if (metadata.get('format') != 'magnet-native-field/1.0'
                or metadata.get('representation') != 'full_3d_scalar_potential_H1'
                or metadata.get('native_field_complete') is not True
                or metadata.get('mesh_coordinates') != 'm' or metadata.get('B_units') != 'T'
                or metadata.get('verification', {}).get('status') != 'passed'):
            raise ValueError('未対応または未検証の3D場形式です。')
        expected_project_hash = project_digest(project)
        expected_cfg_hash = project_digest(cfg)
        if (metadata.get('project_sha256') != expected_project_hash
                or metadata.get('cfg_sha256') != expected_cfg_hash
                or manifest.get('project_sha256') != expected_project_hash
                or manifest.get('cfg_sha256') != expected_cfg_hash
                or project_digest(read_json(output/'project.json')) != expected_project_hash):
            raise ValueError('保存3D場と計算条件が一致しません。')
        residual = metadata.get('nonlinear_relative_residual')
        tolerance = project.get('numerics', {}).get('numerical_accuracy', {}).get('Newton_relative', 1e-12)
        if (not _finite(tolerance) or tolerance <= 0 or not _finite(residual)
                or not 0 <= residual < min(tolerance, 1e-12)
                or result.get('complete') is not True
                or result.get('nonlinear_relative_residual') != residual):
            raise ValueError('保存3D場の非線形残差が受入基準を満たしていません。')
        space = metadata.get('space', {})
        order, ndof = space.get('order'), space.get('ndof')
        if (space.get('type') != 'H1' or space.get('dirichlet') != 'outer'
                or isinstance(order, bool) or not isinstance(order, int) or not 1 <= order <= 20
                or isinstance(ndof, bool) or not isinstance(ndof, int) or ndof <= 0):
            raise ValueError('保存3D場の有限要素空間が未対応です。')

        import ngsolve as ng
        self._mesh = ng.Mesh(str(state/'mesh.vol'))
        curve_order = self._mesh.GetCurveOrder()
        if curve_order != metadata.get('curve_order') or curve_order != manifest.get('curve_order'):
            raise ValueError('保存メッシュの曲面次数が検証時と異なります。')
        self._space = ng.H1(self._mesh, order=order, dirichlet='outer')
        if self._space.ndof != ndof or manifest.get('ndof') != ndof:
            raise ValueError('保存メッシュから復元した自由度数が一致しません。')
        self._phi = ng.GridFunction(self._space)
        self._phi.Load(str(state/'potential.sol'))
        if not np.isfinite(np.asarray(self._phi.vec.FV().NumPy())).all():
            raise ValueError('保存磁気ポテンシャルに非有限値があります。')
        materials = tuple(self._mesh.GetMaterials())
        known_air = AIR_MATERIALS.intersection(materials)-set(cfg.get('magnets', {}))
        if not known_air:
            raise ValueError('保存メッシュに既知の非磁性試料空間がありません。')
        self._air = self._mesh.MaterialCF({name:1. for name in known_air}, default=0.)
        self._gradient = ng.grad(self._phi)
        self.project = copy.deepcopy(project)
        self.metadata = copy.deepcopy(metadata)
        self.provenance = dict(format='magnet-native-reader/1.0', project_sha256=expected_project_hash,
            cfg_sha256=expected_cfg_hash, file_sha256=hashes,
            manifest_sha256=sha_file(manifest_path), ndof=ndof, order=order,
            curve_order=curve_order, materials=list(materials), air_materials=sorted(known_air),
            field_law='B=-mu0*grad(phi), existing nonmagnetic air regions only', mu0_H_m=MU0,
            new_FEM_solves=0, remeshed=False, recurved=False)

    def evaluate_air(self, points_mm):
        """Return B in tesla. Reject solids, nonfinite points and outside-domain points."""
        points = np.asarray(points_mm, dtype=np.float64)
        if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
            raise ValueError('磁場評価点は有限な [N,3] のmm座標で指定してください。')
        if len(points) > MAX_POINTS:
            raise ValueError('1回の磁場評価点数が上限を超えています。分割して評価してください。')
        with self._lock:
            if self._closed:
                raise ValueError('保存3D場のリーダーは既に閉じられています。')
            if not len(points):
                return np.empty((0,3), dtype=np.float64)
            scaled = points*.001
            mapped = self._mesh(scaled[:,0], scaled[:,1], scaled[:,2])
            if np.any(mapped['nr'] < 0):
                raise ValueError('磁場評価点が保存FEM領域の外です。')
            air = np.asarray(self._air(mapped)).reshape(-1)
            if air.shape != (len(points),) or not np.all(air == 1.):
                raise ValueError('ROIの評価点が磁石・ヨークなどの固体領域に入っています。')
            values = -MU0*np.asarray(self._gradient(mapped), dtype=np.float64)
            if values.shape != points.shape or not np.isfinite(values).all():
                raise ValueError('保存場から有限な3D磁場を復元できません。')
            return values

    def close(self):
        with self._lock:
            self._closed = True
            self._gradient = self._air = self._phi = self._space = self._mesh = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
