"""Opt-in high-order trace correction for angle-only circular yoke motion.

This preserves the P1 harmonic extension in the bulk, lifts it into a conforming
high-order H1 space, and enforces stationary circle-normal motion on the curved
support. It is experimental until the numerical acceptance record enables it.
"""
import math

import numpy as np

from .solver_motion import GeometryMotion, NonDifferentiableGeometry, _leaves


class CurvedBoundaryMotion(GeometryMotion):
    def __init__(self, *args, interpolation_order=None, **kwargs):
        kwargs['allow_curved_motion'] = True  # Explicit experimental subclass.
        super().__init__(*args, **kwargs)
        self.interpolation_order = int(interpolation_order or max(3, self.mesh.GetCurveOrder()))
        self.high_space = None

    def _moving_arcs(self, j):
        column = self.sensitivity.column(j)
        arcs = []
        for name in column['geometry_changes']:
            base_parts = _leaves(self.sensitivity.bodies[name]['geometry'])
            for index, base in enumerate(base_parts):
                if base.get('kind') != 'arc_support':
                    continue
                targets = [_leaves(state[name]['geometry'])[index] for delta, state in column['states'].items() if delta]
                fields = ('side', 'pivot_x_mm', 'z_offset_mm', 'radius_mm', 'thickness_mm', 'y_interval_mm')
                for field in fields:
                    original = np.asarray(base.get(field, 0.), float)
                    if any(not np.allclose(original, target.get(field, 0.), rtol=0., atol=1e-9) for target in targets):
                        raise NonDifferentiableGeometry('高次円弧補正は半径・回転軸・厚み・奥行が固定の角度変化に対応します。')
                if any(abs(target['alpha_rad']-base['alpha_rad']) > 1e-12 for target in targets):
                    arcs.append(base)
        return arcs

    def _corrected_cf(self, velocity, arcs):
        ng = self.ng
        def step(value):
            bounded = ng.IfPos(value, ng.IfPos(1-value, value, 1.), 0.)
            return bounded*bounded*(3-2*bounded)
        x, y, z = ng.x*1000, ng.y*1000, ng.z*1000
        result = velocity
        for arc in arcs:
            radius, alpha = arc['radius_mm'], arc['alpha_rad']
            beta = math.asin(min(1., arc['thickness_mm']/radius))
            u = arc['side']*(x-arc['pivot_x_mm'])
            depth = arc.get('z_offset_mm', 0.)-z
            rho = ng.sqrt(u*u+depth*depth+1e-24)
            angle = ng.atan2(depth, u)
            normal = ng.CF((arc['side']*u/rho, 0., -depth/rho))
            # The correction is extended smoothly to neighboring air. Its
            # value is exactly the normal projection on the actual arc and
            # zero sufficiently far away; magnetic/ROI traces are reapplied.
            radial = step((rho-.5*radius)/(.5*radius))*step((1.5*radius-rho)/(.5*radius))
            angular = step((angle-alpha+.2)/.2)*step((beta+.2-angle)/.2)
            lo, hi = arc['y_interval_mm']
            axial = step((y-lo+.5*radius)/(.5*radius))*step((hi+.5*radius-y)/(.5*radius))
            result = result-radial*angular*axial*ng.InnerProduct(velocity, normal)*normal
        return result

    def make(self, j):
        base = super().make(j)
        arcs = self._moving_arcs(j)
        if not arcs:
            return base
        ng = self.ng
        if self.high_space is None:
            self.high_space = ng.VectorH1(self.mesh, order=self.interpolation_order)
        result = ng.GridFunction(self.high_space)
        corrected = self._corrected_cf(base, arcs)
        result.Set(corrected, bonus_intorder=4)
        scalar = result.components[0].space
        boundary = ng.GridFunction(self.high_space)
        boundary.Set(corrected, definedon=self.mesh.Boundaries('interface'), bonus_intorder=4)
        interface_dofs, outer_dofs, magnetic_dofs, roi_dofs = set(), set(), set(), set()
        for element in self.mesh.Elements(ng.BND):
            indices = {d for d in scalar.GetDofNrs(element) if d >= 0}
            if element.mat == 'interface':
                interface_dofs.update(indices)
            if element.mat == 'outer':
                outer_dofs.update(indices)
        magnetic_names = {name for name, body in self.sensitivity.bodies.items() if body['role'] == 'magnet'}
        # Every vertex of an ROI-containing tetrahedron was marked by the P1
        # extension. Constrain its complete high-order polynomial as well.
        for element in self.mesh.Elements(ng.VOL):
            indices = {d for d in scalar.GetDofNrs(element) if d >= 0}
            if element.mat in magnetic_names:
                magnetic_dofs.update(indices)
            if all(v.nr in self.roi_nodes for v in element.vertices):
                roi_dofs.update(indices)
        original = ng.GridFunction(self.high_space)
        original.Set(base, bonus_intorder=4)
        for axis in range(3):
            values = result.components[axis].vec.FV().NumPy()
            source = boundary.components[axis].vec.FV().NumPy()
            if interface_dofs:
                ii = np.fromiter(interface_dofs, int); values[ii] = source[ii]
            # A contact's straight magnetic trace is authoritative; this also
            # prevents a nearby arc correction from moving another magnet.
            if magnetic_dofs:
                ii = np.fromiter(magnetic_dofs, int)
                values[ii] = original.components[axis].vec.FV().NumPy()[ii]
            for constrained in (roi_dofs, outer_dofs):
                if constrained:
                    values[np.fromiter(constrained, int)] = 0.
        diagnostics = self.sample_normal_error(result, arcs)
        diagnostics.update(order=self.interpolation_order, method='high_order_stationary_circle_trace_projection',
                           conforming_vector_H1=True, complete_ROI_element_dofs_zero=True,
                           moving_arcs=len(arcs), enabled_by_default=False)
        self.diagnostics[j]['curved_trace'] = diagnostics
        return result

    def sample_normal_error(self, field, arcs):
        """Inspect native curved boundary integration points, without solves."""
        ng = self.ng
        coordinates = ng.CF((ng.x, ng.y, ng.z))
        rules = {}
        maximum, magnitude, samples = 0., 0., 0
        for element in self.mesh.Elements(ng.BND):
            if element.mat != 'interface':
                continue
            points = self.coords[[v.nr for v in element.vertices]]*1000
            if np.ptp(points[:,1]) < 1e-8:
                continue  # axial cap triangles are not the circular side
            candidates = []
            for arc in arcs:
                u = arc['side']*(points[:,0]-arc['pivot_x_mm'])
                depth = arc.get('z_offset_mm',0.)-points[:,2]
                radius = np.hypot(u,depth)
                lo, hi = arc['y_interval_mm']
                if np.all(np.abs(radius-arc['radius_mm']) < 2e-5) and np.all(points[:,1] >= lo-1e-6) and np.all(points[:,1] <= hi+1e-6):
                    candidates.append(arc)
            if not candidates:
                continue
            et = element.type
            if et not in rules:
                rules[et] = ng.IntegrationRule(et, 2*self.interpolation_order+2)
            trafo = self.mesh.GetTrafo(ng.ElementId(ng.BND, element.nr))
            for ip in rules[et]:
                mapped = trafo(ip)
                xyz = np.asarray(coordinates(mapped))*1000
                velocity = np.asarray(field(mapped))
                for arc in candidates:
                    normal = np.array([xyz[0]-arc['pivot_x_mm'], 0., xyz[2]-arc.get('z_offset_mm',0.)])
                    normal /= np.linalg.norm(normal)
                    maximum = max(maximum, abs(float(normal@velocity)))
                    magnitude = max(magnitude, float(np.linalg.norm(velocity)))
                    samples += 1
        if not samples:
            raise NonDifferentiableGeometry('高次円弧の境界サンプルを取得できません。')
        return dict(circle_normal_max_m_per_rad=maximum, boundary_velocity_max_m_per_rad=magnitude,
                    circle_normal_relative_max=maximum/max(magnitude,1e-30), circle_samples=samples)
