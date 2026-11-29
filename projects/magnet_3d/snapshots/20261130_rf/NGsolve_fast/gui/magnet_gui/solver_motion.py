"""GUI-consistent semi-analytic ALE velocities, without perturbed FEM solves.

The GUI generator is differentiated by small geometry-only differences.  The
FEM residual is differentiated analytically by the adjoint module.  Physical
surfaces, including the circular yoke envelope, retain their exact geometry;
no polygon approximation is introduced here.  Non-smooth generator branches
are reported explicitly instead of silently providing a central derivative.
"""
from __future__ import annotations

import copy
import math

import numpy as np

from .solver_adapter import active_variables, candidate_project


class NonDifferentiableGeometry(ValueError):
    """This column needs an explicit, independently checked fallback."""


def _leaves(g):
    if g.get("kind", "prism") == "union":
        result = []
        for part in g["parts"]:
            result.extend(_leaves(part))
        return result
    return [g]


def _signature(g):
    kind = g.get("kind", "prism")
    if kind == "union":
        return kind, tuple((p.get("name"), _signature(p)) for p in g["parts"])
    if kind == "prism":
        return kind, len(g["vertices_mm"])
    if kind == "arc_support":
        return kind, g["side"], g["thickness_mm"] >= g["radius_mm"]
    if kind == "cylinder":
        return (kind,)
    raise NonDifferentiableGeometry(f"未対応の形状微分: {kind}")


def _physical_geometry(g):
    kind = g.get("kind", "prism")
    if kind == "union":
        return kind, tuple(_physical_geometry(p) for p in g["parts"])
    fields = {"prism": ("vertices_mm", "y_interval_mm"),
              "cylinder": ("center_xz_mm", "radius_mm", "y_interval_mm"),
              "arc_support": ("side", "pivot_x_mm", "z_offset_mm", "radius_mm", "thickness_mm", "alpha_rad", "y_interval_mm")}[kind]
    return kind, tuple(g.get(k, 0.) for k in fields)


def _polygon_weights(vertices, points):
    """Mean-value coordinates: affine exact and linear on every polygon edge."""
    vertices = np.asarray(vertices, float)
    points = np.asarray(points, float)
    delta = vertices[None, :, :]-points[:, None, :]
    radii = np.linalg.norm(delta, axis=2)
    n, nv = radii.shape
    result = np.zeros((n, nv))
    done = np.zeros(n, bool)
    for k in range(nv):
        close = radii[:, k] < 1e-9
        result[close, k] = 1.
        done |= close
    for k in range(nv):
        l = (k+1) % nv
        edge = vertices[l]-vertices[k]
        length2 = edge@edge
        if length2 <= 1e-20:
            raise NonDifferentiableGeometry("断面の辺が退化しています。")
        t = ((points-vertices[k])@edge)/length2
        dist = np.abs((points[:, 0]-vertices[k, 0])*edge[1]-(points[:, 1]-vertices[k, 1])*edge[0])/math.sqrt(length2)
        close = (~done) & (dist < 1e-8) & (t >= -1e-9) & (t <= 1+1e-9)
        result[close, k] = 1-t[close]
        result[close, l] = t[close]
        done |= close
    selected = np.flatnonzero(~done)
    if len(selected):
        a = delta[selected]
        b = np.roll(a, -1, axis=1)
        rr = radii[selected]
        denominator = rr*np.roll(rr, -1, axis=1)+np.sum(a*b, axis=2)
        cross = a[:, :, 0]*b[:, :, 1]-a[:, :, 1]*b[:, :, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            half = cross/denominator
            weights = (np.roll(half, 1, axis=1)+half)/rr
            weights /= weights.sum(axis=1)[:, None]
        if not np.all(np.isfinite(weights)):
            raise NonDifferentiableGeometry("断面の材料座標を安定に計算できません。")
        result[selected] = weights
    return result


def map_primitive(g, target, xyz_mm):
    """Map material coordinates between two corresponding exact primitives."""
    if _signature(g) != _signature(target):
        raise NonDifferentiableGeometry("形状の部品構成または円弧の位相が変化しています。")
    kind = g.get("kind", "prism")
    if kind == "union":
        raise NonDifferentiableGeometry("結合形状は露出面の法線条件で微分します。")
    xyz = np.asarray(xyz_mm, float).reshape(-1, 3)
    result = xyz.copy()
    lo, hi = g["y_interval_mm"]
    low, high = target["y_interval_mm"]
    result[:, 1] = low+(xyz[:, 1]-lo)*(high-low)/(hi-lo)
    xz = xyz[:, [0, 2]]
    if kind == "prism":
        result[:, [0, 2]] = _polygon_weights(g["vertices_mm"], xz)@np.asarray(target["vertices_mm"], float)
    elif kind == "cylinder":
        result[:, [0, 2]] = np.asarray(target["center_xz_mm"])+(xz-np.asarray(g["center_xz_mm"]))*target["radius_mm"]/g["radius_mm"]
    elif kind == "arc_support":
        side = g["side"]
        u = side*(xyz[:, 0]-g["pivot_x_mm"])
        depth = g.get("z_offset_mm", 0)-xyz[:, 2]
        rho = np.hypot(u, depth)
        angle = np.arctan2(depth, u)
        a, r, t = (g[k] for k in ("alpha_rad", "radius_mm", "thickness_mm"))
        aa, rr, tt = (target[k] for k in ("alpha_rad", "radius_mm", "thickness_mm"))
        beta, betaa = math.asin(min(1., t/r)), math.asin(min(1., tt/rr))
        if beta-a <= 1e-10 or betaa-aa <= 1e-10:
            raise NonDifferentiableGeometry("支持円弧が退化しています。")
        # Circle-side and bottom-side patches meet at the exact circle/base
        # intersection. The top radial edge follows the magnet's rigid pivot.
        first = angle <= beta+1e-10
        new_angle = aa+(angle-a)*(betaa-aa)/(beta-a)
        if beta < math.pi/2-1e-10:
            new_angle[~first] = betaa+(angle[~first]-beta)*(math.pi/2-betaa)/(math.pi/2-beta)
        old_limit = np.minimum(r, t/np.maximum(np.sin(angle), 1e-30))
        new_limit = np.minimum(rr, tt/np.maximum(np.sin(new_angle), 1e-30))
        new_rho = rho*new_limit/old_limit
        result[:, 0] = target["pivot_x_mm"]+side*new_rho*np.cos(new_angle)
        result[:, 2] = target.get("z_offset_mm", 0)-new_rho*np.sin(new_angle)
    else:
        raise NonDifferentiableGeometry(f"未対応の形状微分: {kind}")
    return result


def _inside(g, xyz, tolerance=1e-7):
    xyz = np.asarray(xyz, float).reshape(-1, 3)
    if g.get("kind") == "union":
        return np.logical_or.reduce([_inside(p, xyz, tolerance) for p in _leaves(g)])
    lo, hi = g["y_interval_mm"]
    inside = (xyz[:, 1] >= lo-tolerance) & (xyz[:, 1] <= hi+tolerance)
    kind = g.get("kind", "prism")
    if kind == "cylinder":
        return inside & (np.linalg.norm(xyz[:, [0, 2]]-g["center_xz_mm"], axis=1) <= g["radius_mm"]+tolerance)
    if kind == "arc_support":
        u = g["side"]*(xyz[:, 0]-g["pivot_x_mm"])
        d = g.get("z_offset_mm", 0)-xyz[:, 2]
        a = g["alpha_rad"]
        return inside & (u >= -tolerance) & (d <= g["thickness_mm"]+tolerance) & (d*math.cos(a)-u*math.sin(a) >= -tolerance) & (np.hypot(u, d) <= g["radius_mm"]+tolerance)
    p = np.asarray(g["vertices_mm"])
    xz = xyz[:, [0, 2]]
    cross = np.zeros(len(xyz), bool)
    edge_close = np.zeros(len(xyz), bool)
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        e = b-a
        ratio = np.clip(((xz-a)@e)/(e@e), 0., 1.)
        edge_close |= np.linalg.norm(xz-a-ratio[:, None]*e, axis=1) <= tolerance
        if abs(b[1]-a[1]) > 1e-15:
            cross ^= ((a[1] > xz[:, 1]) != (b[1] > xz[:, 1])) & (xz[:, 0] < (b[0]-a[0])*(xz[:, 1]-a[1])/(b[1]-a[1])+a[0])
    return inside & (cross | edge_close)


def _surface_normals(g, xyz, tol=2e-5):
    """All primitive surface normals incident on each point, in mm geometry."""
    xyz = np.asarray(xyz, float).reshape(-1, 3)
    inside = _inside(g, xyz, tol)
    lo, hi = g["y_interval_mm"]
    records = []
    for level, sign in ((lo, -1), (hi, 1)):
        indices = np.flatnonzero(inside & (np.abs(xyz[:, 1]-level) < tol))
        records.append((indices, np.tile([0., sign, 0.], (len(indices), 1))))
    kind = g.get("kind", "prism")
    if kind == "prism":
        vertices = np.asarray(g["vertices_mm"], float)
        area = np.sum(vertices[:, 0]*np.roll(vertices[:, 1], -1)-vertices[:, 1]*np.roll(vertices[:, 0], -1))
        for a, b in zip(vertices, np.roll(vertices, -1, axis=0)):
            edge = b-a
            normal = np.array([edge[1], -edge[0]])*np.sign(area)/np.linalg.norm(edge)
            distance = (xyz[:, [0, 2]]-a)@normal
            indices = np.flatnonzero(inside & (np.abs(distance) < tol))
            records.append((indices, np.tile([normal[0], 0., normal[1]], (len(indices), 1))))
    elif kind == "cylinder":
        delta = xyz[:, [0, 2]]-g["center_xz_mm"]
        rr = np.linalg.norm(delta, axis=1)
        indices = np.flatnonzero(inside & (np.abs(rr-g["radius_mm"]) < tol))
        normals = np.zeros((len(indices), 3))
        normals[:, [0, 2]] = delta[indices]/rr[indices, None]
        records.append((indices, normals))
    elif kind == "arc_support":
        side, a = g["side"], g["alpha_rad"]
        u = side*(xyz[:, 0]-g["pivot_x_mm"])
        d = g.get("z_offset_mm", 0)-xyz[:, 2]
        rr = np.hypot(u, d)
        for distance, normal in ((u, [-side, 0., 0.]),
                                 (d-g["thickness_mm"], [0., 0., -1.]),
                                 (d*math.cos(a)-u*math.sin(a), [side*math.sin(a), 0., math.cos(a)])):
            indices = np.flatnonzero(inside & (np.abs(distance) < tol))
            records.append((indices, np.tile(normal, (len(indices), 1))))
        indices = np.flatnonzero(inside & (np.abs(rr-g["radius_mm"]) < tol))
        normals = np.zeros((len(indices), 3))
        normals[:, 0] = side*u[indices]/rr[indices]
        normals[:, 2] = -d[indices]/rr[indices]
        records.append((indices, normals))
    return [(i, n) for i, n in records if len(i)]


def _probe_points(g):
    points = []
    for p in _leaves(g):
        kind = p.get("kind", "prism")
        if kind == "prism":
            xz = np.asarray(p["vertices_mm"], float)
            xz = np.concatenate((xz, (xz+np.roll(xz, -1, axis=0))/2, xz.mean(axis=0)[None]))
        elif kind == "cylinder":
            angles = np.linspace(0, 2*math.pi, 8, endpoint=False)
            xz = np.asarray(p["center_xz_mm"])+p["radius_mm"]*np.stack((np.cos(angles), np.sin(angles)), axis=1)
        else:
            beta = math.asin(min(1., p["thickness_mm"]/p["radius_mm"]))
            angles = np.linspace(p["alpha_rad"], beta, 7)
            xz = np.stack((p["pivot_x_mm"]+p["side"]*p["radius_mm"]*np.cos(angles), p.get("z_offset_mm", 0)-p["radius_mm"]*np.sin(angles)), axis=1)
            xz = np.concatenate((xz, [[p["pivot_x_mm"], p.get("z_offset_mm", 0)]]))
        for y in (*p["y_interval_mm"], sum(p["y_interval_mm"])/2):
            points.append(np.stack((xz[:, 0], np.full(len(xz), y), xz[:, 1]), axis=1))
    return np.concatenate(points)


class GeometrySensitivity:
    """Lazy geometry-only stencils of the exact GUI candidate generator."""
    def __init__(self, project, q_rad, *, step=1e-5, relative_tolerance=2e-4):
        self.project = project
        self.q = np.asarray(q_rad, float)
        self.variables = active_variables(project)
        if len(self.variables) != len(self.q):
            raise ValueError("角度ベクトルの長さが一致しません。")
        self.current = candidate_project(project, self.q.tolist())
        self.bodies = {("steel" if b["role"] == "yoke" else b["id"]): b for b in self.current["bodies"]}
        self.step = float(step)
        self.tolerance = relative_tolerance
        self.columns = {}
        self.diagnostics = {}
        self.fallback_columns = []

    def _state(self, j, delta):
        q = self.q.copy(); q[j] += delta
        try:
            p = candidate_project(self.project, q.tolist())
        except ValueError as exc:
            raise NonDifferentiableGeometry(f"{self.variables[j]['id']}: 微小な形状摂動を生成できません: {exc}") from exc
        bodies = {("steel" if b["role"] == "yoke" else b["id"]): b for b in p["bodies"]}
        if set(bodies) != set(self.bodies):
            raise NonDifferentiableGeometry("微小摂動で部品の所属が変化しました。")
        for name, body in bodies.items():
            if _signature(body["geometry"]) != _signature(self.bodies[name]["geometry"]):
                raise NonDifferentiableGeometry(f"{name}: 微小摂動で形状の位相が変化しました。")
            if body["material_id"] != self.bodies[name]["material_id"]:
                raise NonDifferentiableGeometry("微小摂動で材料が変化しました。")
        return bodies

    def column(self, j):
        if j in self.columns:
            return self.columns[j]
        try:
            result = self._column(j)
        except NonDifferentiableGeometry as exc:
            if j not in self.fallback_columns:
                self.fallback_columns.append(j)
            self.diagnostics[j] = dict(status="finite_difference_required", variable=self.variables[j]["id"], reason=str(exc))
            raise
        self.columns[j] = result
        return result

    def _column(self, j):
        lo, hi = self.variables[j]["bounds_rad"]
        left, right = self.q[j]-lo, hi-self.q[j]
        h = min(self.step, (hi-lo)/8)
        if left >= h and right >= h:
            offsets = (-h, -h/2, h/2, h)
            states = {d: self._state(j, d) for d in offsets}
            fine = [(-h/2, -1/h), (h/2, 1/h)]
            coarse = [(-h, -.5/h), (h, .5/h)]
            sides = ([(-h, 1/h), (-h/2, -4/h), (0., 3/h)],
                     [(0., -3/h), (h/2, 4/h), (h, -1/h)])
            scheme = "central_geometry_difference"
        else:
            sign = 1 if right >= left else -1
            h = min(h, max(left, right)/2)
            if h < 1e-9:
                raise NonDifferentiableGeometry("微分できる角度幅がありません。")
            offsets = (sign*h/2, sign*h, sign*2*h)
            states = {d: self._state(j, d) for d in offsets}
            fine = [(0., -3/(sign*h)), (sign*h/2, 4/(sign*h)), (sign*h, -1/(sign*h))]
            coarse = [(0., -1.5/(sign*h)), (sign*h, 2/(sign*h)), (sign*2*h, -.5/(sign*h))]
            sides = None
            scheme = "one_sided_second_order_geometry_difference"
        states[0.] = self.bodies
        result = dict(states=states, fine=fine, coarse=coarse, step=h)
        result["geometry_changes"] = [name for name, body in self.bodies.items()
            if any(_physical_geometry(state[name]["geometry"]) != _physical_geometry(body["geometry"])
                   for delta, state in states.items() if delta)]
        result["moving_curved_bodies"] = []
        for name in result["geometry_changes"]:
            for index, part in enumerate(_leaves(self.bodies[name]["geometry"])):
                if part.get("kind") in ("arc_support", "cylinder") and any(
                    _physical_geometry(_leaves(state[name]["geometry"])[index]) != _physical_geometry(part)
                    for delta, state in states.items() if delta):
                    result["moving_curved_bodies"].append(name)
                    break
        maximum = 0.
        for name, body in self.bodies.items():
            for index, g in enumerate(_leaves(body["geometry"])):
                points = _probe_points(g)
                def values(stencil):
                    # Difference displacements, not absolute positions: avoids
                    # cancellation of a large constant positional offset.
                    total = np.zeros_like(points)
                    for delta, coefficient in stencil:
                        if delta:
                            target = _leaves(states[delta][name]["geometry"])[index]
                            total += coefficient*(map_primitive(g, target, points)-points)
                    return total
                refined, rough = values(fine), values(coarse)
                scale = max(1., float(np.max(np.linalg.norm(refined, axis=1))))
                error = float(np.max(np.linalg.norm(refined-rough, axis=1)))/scale
                maximum = max(maximum, error)
                if error > self.tolerance:
                    raise NonDifferentiableGeometry(f"{name}: h と h/2 の形状微分が一致しません ({error:.3g})。")
                if sides:
                    difference = float(np.max(np.linalg.norm(values(sides[0])-values(sides[1]), axis=1)))/scale
                    maximum = max(maximum, difference)
                    if difference > self.tolerance:
                        raise NonDifferentiableGeometry(f"{name}: 自動ピッチ・支持形状の左右微分が一致しません ({difference:.3g})。")
        dbr = {}
        for name, body in self.bodies.items():
            if body["role"] != "magnet":
                continue
            base = np.asarray(body["magnetization"]["Br_T"], float)
            dbr[name] = sum((coefficient*(np.asarray(states[delta][name]["magnetization"]["Br_T"])-base)
                             for delta, coefficient in fine if delta), np.zeros(3))
        result["dbr"] = dbr
        self.diagnostics[j] = dict(status="available", variable=self.variables[j]["id"], method="semi_analytic_ALE_with_geometry_only_differences",
                                   geometry_stencil=scheme, geometry_step_rad=h, stencil_max_scaled_difference=maximum,
                                   perturbed_FEM_solves=0)
        return result

    def dbr(self, j):
        return self.column(j)["dbr"]

    def _primitive_velocity(self, column, name, index, xyz):
        g = _leaves(self.bodies[name]["geometry"])[index]
        values = np.zeros_like(xyz, dtype=float)
        for delta, coefficient in column["fine"]:
            if delta:
                target = _leaves(column["states"][delta][name]["geometry"])[index]
                values += coefficient*(map_primitive(g, target, xyz)-xyz)
        return values

    def normal_system(self, j, name, xyz_mm):
        """A v = b for exposed union surfaces; tangential motion is free."""
        column = self.column(j)
        xyz = np.asarray(xyz_mm, float).reshape(-1, 3)
        parts = _leaves(self.bodies[name]["geometry"])
        matrix = np.zeros((len(xyz), 3, 3)); rhs = np.zeros((len(xyz), 3))
        counts = np.zeros(len(xyz), int)
        for k, g in enumerate(parts):
            for indices, normals in _surface_normals(g, xyz):
                probe = xyz[indices]+normals*1e-4
                hidden = np.zeros(len(indices), bool)
                for l, other in enumerate(parts):
                    if l != k:
                        hidden |= _inside(other, probe, 1e-8)
                indices, normals = indices[~hidden], normals[~hidden]
                if not len(indices):
                    continue
                velocity = self._primitive_velocity(column, name, k, xyz[indices])
                value = np.sum(normals*velocity, axis=1)
                np.add.at(matrix, indices, normals[:, :, None]*normals[:, None, :])
                np.add.at(rhs, indices, normals*value[:, None])
                np.add.at(counts, indices, 1)
        return matrix, rhs, counts

    def values(self, j, name, xyz_mm):
        """Boundary velocity in mm/rad; no FEM import or solve in this class."""
        column = self.column(j)
        xyz = np.asarray(xyz_mm, float).reshape(-1, 3)
        g = self.bodies[name]["geometry"]
        if g.get("kind") != "union":
            return self._primitive_velocity(column, name, 0, xyz)
        matrix, rhs, counts = self.normal_system(j, name, xyz)
        if np.any(counts == 0):
            raise NonDifferentiableGeometry("ヨーク境界点を生成形状の露出面へ対応付けできません。")
        velocity = np.einsum("nij,nj->ni", np.linalg.pinv(matrix, rcond=1e-10), rhs)
        error = np.linalg.norm(np.einsum("nij,nj->ni", matrix, velocity)-rhs, axis=1)
        if np.max(error, initial=0) > 2e-5*max(1., float(np.max(np.linalg.norm(rhs, axis=1), initial=0))):
            raise NonDifferentiableGeometry("ヨーク境界の交点速度が整合しません。")
        return velocity


class GeometryMotion:
    """P1 harmonic ALE extension with material interfaces and ROI fixed data."""
    def __init__(self, mesh, base_project, q_rad, roi_elements, *, allow_curved_motion=False):
        import ngsolve as ng
        self.ng, self.mesh = ng, mesh
        self.allow_curved_motion = bool(allow_curved_motion)
        self.sensitivity = GeometrySensitivity(base_project, q_rad)
        self.diagnostics = self.sensitivity.diagnostics
        self.fallback_columns = self.sensitivity.fallback_columns
        self.coords = np.asarray([v.point for v in mesh.vertices], float)
        self.scalar = ng.H1(mesh, order=1, dirichlet="outer")
        self.vector = ng.VectorH1(mesh, order=1)
        self.vertex_dof = np.asarray([self.scalar.GetDofNrs(ng.NodeId(ng.VERTEX, v.nr))[0] for v in mesh.vertices], int)
        incident = [set() for _ in mesh.vertices]
        self.roi_nodes = set()
        roi_elements = set(int(i) for i in roi_elements)
        for el in mesh.Elements(ng.VOL):
            nodes = [v.nr for v in el.vertices]
            for n in nodes:
                incident[n].add(el.mat)
            if el.nr in roi_elements:
                self.roi_nodes.update(nodes)
        solids = set(self.sensitivity.bodies)
        if any(incident[n] & solids for n in self.roi_nodes):
            raise NonDifferentiableGeometry("ROIの補間要素が材料境界に接しています。")
        self.solid_nodes = {name: np.array([i for i, names in enumerate(incident) if name in names and len(names) > 1], int) for name in solids}
        self.free = ng.BitArray(self.scalar.FreeDofs())
        for nodes in [*self.solid_nodes.values(), self.roi_nodes]:
            for n in nodes:
                self.free[int(self.vertex_dof[n])] = False
        self.laplace = None
        self.inverse = None

    def _prepare_extension(self):
        if self.inverse is not None:
            return
        ng = self.ng
        u, v = self.scalar.TnT()
        self.laplace = ng.BilinearForm(self.scalar, symmetric=True)
        self.laplace += ng.grad(u)*ng.grad(v)*ng.dx
        self.laplace.Assemble()
        self.inverse = self.laplace.mat.Inverse(self.free, inverse="sparsecholesky")

    def dbr(self, j):
        return self.sensitivity.dbr(j)

    def check_column(self, j):
        column = self.sensitivity.column(j)
        if column["moving_curved_bodies"] and not self.allow_curved_motion:
            reason = ("移動する曲面の厳密な形状感度は未認証です。P1の頂点変位だけでは円弧境界の法線速度を保証できないため、"
                      "この変数だけ有限差分で評価します: "+", ".join(column["moving_curved_bodies"]))
            self.diagnostics[j].update(status="finite_difference_required", reason=reason,
                                       moving_curved_bodies=column["moving_curved_bodies"])
            if j not in self.fallback_columns:
                self.fallback_columns.append(j)
            raise NonDifferentiableGeometry(reason)
        return column

    def make(self, j):
        ng = self.ng
        if not self.check_column(j)["geometry_changes"]:
            zero = ng.CF((0., 0., 0.))
            zero.spacedim = 3
            return zero
        self._prepare_extension()
        prescribed = np.zeros((self.scalar.ndof, 3))
        done = {}
        names = sorted(self.solid_nodes, key=lambda name: name == "steel")
        for name in names:
            nodes = self.solid_nodes[name]
            if not len(nodes):
                continue
            xyz = self.coords[nodes]*1000
            values = self.sensitivity.values(j, name, xyz)
            overlap = np.array([i for i, n in enumerate(nodes) if int(n) in done], int)
            if len(overlap):
                previous = np.asarray([done[int(nodes[i])] for i in overlap])
                matrix, rhs, count = self.sensitivity.normal_system(j, name, xyz[overlap])
                errors = np.linalg.norm(np.einsum("nij,nj->ni", matrix, previous)-rhs, axis=1)
                if np.any(count == 0) or np.max(errors, initial=0) > 2e-5*max(1., float(np.max(np.linalg.norm(rhs, axis=1), initial=0))):
                    raise NonDifferentiableGeometry("接触面で磁石とヨークの法線速度が一致しません。")
                # The magnet supplies a compatible tangential parameterization
                # on the contact; the yoke's free tangential motion follows it.
                values[overlap] = previous
            for n, value in zip(nodes, values):
                done[int(n)] = value
            prescribed[self.vertex_dof[nodes]] = values*.001
        field = ng.GridFunction(self.vector)
        for axis in range(3):
            value = ng.GridFunction(self.scalar)
            value.vec.FV().NumPy()[:] = prescribed[:, axis]
            residual = value.vec.CreateVector(); residual.data = self.laplace.mat*value.vec
            value.vec.data -= self.inverse*residual
            field.components[axis].vec.data = value.vec
            if self.roi_nodes and np.max(np.abs(value.vec.FV().NumPy()[self.vertex_dof[list(self.roi_nodes)]])) > 1e-15:
                raise NonDifferentiableGeometry("固定ROIの変位がゼロではありません。")
        return field
