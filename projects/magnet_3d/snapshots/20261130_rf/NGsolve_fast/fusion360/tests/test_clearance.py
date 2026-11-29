"""Mathematical pocket-clearance checks; no Fusion or field solve."""
from __future__ import annotations

import copy
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'fusion360' / 'MagnetSectionSketch'))
from clearance import ClearanceError, apply_clearance, find_pocket_conflicts
from section_data import load_result, build_section


def rectangle(width=5., height=5., center=(0., 0.), angle=0., mirrored=False):
    points = []
    for x, z in ((-width/2, -height/2), (width/2, -height/2), (width/2, height/2), (-width/2, height/2)):
        px, pz = x*math.cos(angle)-z*math.sin(angle), x*math.sin(angle)+z*math.cos(angle)
        points.append([center[0]+(-px if mirrored else px), center[1]+pz])
    return dict(kind='polygon', points=points)


def body(identifier, primitive, role='magnet'):
    return dict(id=identifier, role=role, name=identifier, primitives=[primitive])


def plan(*bodies):
    return dict(depth_mm=12.5, bodies=list(bodies), source=dict(result_id='example', metrics={'mean_mT':31.234}))


class ClearanceTests(unittest.TestCase):
    def test_rotated_mirrored_rectangles_gain_exact_per_side_clearance(self):
        for angle in (0., 0.37, math.pi/2, -2.1):
            for mirrored in (False, True):
                with self.subTest(angle=angle, mirrored=mirrored):
                    source = rectangle(5, 9, (8.3, -4.55), angle, mirrored)
                    result = apply_clearance(plan(body('a', source)), .05)
                    points = result['bodies'][0]['primitives'][0]['points']
                    lengths = [math.dist(a, b) for a, b in zip(points, points[1:]+points[:1])]
                    for actual, expected in zip(lengths, (5.1, 9.1, 5.1, 9.1)):
                        self.assertAlmostEqual(actual, expected, places=11)
                    self.assertAlmostEqual(sum(p[0] for p in points)/4, 8.3, places=12)
                    self.assertAlmostEqual(sum(p[1] for p in points)/4, -4.55, places=12)
                    original = source['points']
                    for i, a in enumerate(original):
                        b = original[(i+1)%4]
                        dx, dz = b[0]-a[0], b[1]-a[1]
                        for p in (points[i], points[(i+1)%4]):
                            distance = abs(dx*(p[1]-a[1])-dz*(p[0]-a[0]))/math.hypot(dx,dz)
                            self.assertAlmostEqual(distance,.05,places=12)

    def test_circle_radius_and_diameter_use_per_side_value(self):
        primitive = dict(kind='circle', center=[7.25,-2.5], radius=3.2)
        result = apply_clearance(plan(body('c',primitive)),.05)
        grown=result['bodies'][0]['primitives'][0]
        self.assertEqual(grown['center'],primitive['center'])
        self.assertEqual(grown['radius'],3.25)
        self.assertAlmostEqual(2*grown['radius']-2*primitive['radius'],.1)
        self.assertEqual(result['clearance_convention'],'per_side_outward')
        self.assertEqual(result['dimension_increase_mm'],.1)

    def test_input_source_yoke_and_nominal_geometry_are_preserved(self):
        original=plan(body('m',rectangle()),body('yoke',rectangle(80,8),role='yoke'))
        before=copy.deepcopy(original)
        result=apply_clearance(original,.05)
        self.assertEqual(original,before)
        self.assertEqual(result['source'],original['source'])
        self.assertEqual(result['bodies'][1],original['bodies'][1])
        self.assertEqual(result['bodies'][0]['nominal_primitives'],original['bodies'][0]['primitives'])
        result['source']['metrics']['mean_mT']=0
        self.assertEqual(original,before)

    def test_zero_clearance_preserves_all_shapes_without_offset(self):
        composite=body('a',dict(kind='arc_support', radius=20))
        composite['primitives'].append(rectangle())
        source=plan(composite)
        result=apply_clearance(source,0)
        self.assertEqual(result['bodies'],source['bodies'])
        self.assertEqual(result['source'],source['source'])
        self.assertEqual(result['clearance_applied_body_ids'],[])

    def test_invalid_clearance_is_rejected(self):
        for value in (-.01,float('inf'),float('-inf'),float('nan'),sys.float_info.max,True,'0.05',None):
            with self.subTest(value=value),self.assertRaises(ClearanceError):
                apply_clearance(plan(body('m',rectangle())),value)

    def test_unsupported_or_nonconvex_magnets_fail_without_modifying_input(self):
        concave=dict(kind='polygon',points=[[0,0],[3,0],[3,1],[1,1],[1,3],[0,3]])
        for primitive in (concave,dict(kind='arc_support',radius=20)):
            source=plan(body('m',primitive)); before=copy.deepcopy(source)
            with self.assertRaises(ClearanceError):apply_clearance(source,.05)
            self.assertEqual(source,before)
        union=body('m',rectangle());union['primitives'].append(rectangle(center=(6,0)))
        with self.assertRaises(ClearanceError):apply_clearance(plan(union),.05)

    def test_polygon_touch_and_overlap_are_reported_without_merging(self):
        source=plan(body('a',rectangle(center=(0,0))),body('b',rectangle(center=(5.1,0))))
        self.assertEqual(find_pocket_conflicts(source),[])
        self.assertEqual(find_pocket_conflicts(apply_clearance(source,.05)),[('a','b')])
        self.assertEqual(find_pocket_conflicts(apply_clearance(source,.1)),[('a','b')])
        self.assertEqual(len(source['bodies']),2)

    def test_circle_circle_and_circle_polygon_touch_and_corner_separation(self):
        circle=lambda x,z,r:dict(kind='circle',center=[x,z],radius=r)
        self.assertEqual(find_pocket_conflicts(plan(body('a',circle(0,0,1)),body('b',circle(2,0,1)))),[('a','b')])
        square=rectangle(2,2)
        self.assertEqual(find_pocket_conflicts(plan(body('s',square),body('c',circle(2,0,1)))),[('c','s')])
        self.assertEqual(find_pocket_conflicts(plan(body('s',square),body('c',circle(0,0,.1)))),[('c','s')])
        # Overlapping bounding boxes at a corner do not imply real overlap.
        self.assertEqual(find_pocket_conflicts(plan(body('s',square),body('c',circle(2,2,1)))),[])
        self.assertEqual(find_pocket_conflicts(plan(body('s',square),body('c',circle(2,2,math.sqrt(2))))),[('c','s')])

    def test_yoke_contacts_are_not_magnet_pocket_conflicts(self):
        source=plan(body('magnet',rectangle()),body('yoke',rectangle(80,10),role='yoke'))
        self.assertEqual(find_pocket_conflicts(apply_clearance(source,.05)),[])

    def test_latest_real_result_has_ten_separate_pockets_at_default_clearance(self):
        path=next((ROOT/'gui/projects').glob('result_20261113_004513_*.json'),None)
        if path is None:self.skipTest('Workspace latest-result fixture unavailable')
        before=(path.read_bytes(),path.stat().st_mtime_ns)
        source=build_section(load_result(path),0)
        result=apply_clearance(source,.05)
        self.assertEqual(result['magnet_outline_count'],10)
        self.assertEqual(find_pocket_conflicts(result),[])
        self.assertEqual((path.read_bytes(),path.stat().st_mtime_ns),before)
        widths=[]
        for item in result['bodies']:
            if item['role']=='magnet':
                points=item['primitives'][0]['points']
                widths.append(sorted([math.dist(a,b) for a,b in zip(points,points[1:]+points[:1])]))
        self.assertEqual(sum(all(abs(v-5.1)<1e-10 for v in edges) for edges in widths),8)
        self.assertEqual(sum(abs(edges[0]-10.1)<1e-10 and abs(edges[-1]-20.1)<1e-10 for edges in widths),2)


if __name__=='__main__':
    unittest.main()
