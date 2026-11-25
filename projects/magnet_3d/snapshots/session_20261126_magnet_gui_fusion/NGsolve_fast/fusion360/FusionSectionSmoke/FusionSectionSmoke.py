"""Native Fusion verification in a new, unsaved scratch document only.

Run through Fusion's Scripts and Add-Ins dialog. This script never modifies an
existing document, never writes an input result, and never runs a field solve.
Only occurrences created by a check in this new document are removed afterward.
The nominal latest result at Y=0 remains visible and is exported as a local F3D
artifact. The merged clearance-pocket check is temporary and is not exported.
"""
from datetime import datetime, timezone
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys
import traceback

import adsk.core
import adsk.fusion


HERE = Path(__file__).resolve().parent
FUSION_ROOT = HERE.parent
WORKSPACE = FUSION_ROOT.parent
OUTPUT = FUSION_ROOT / 'validation'
REPORT_PATH = OUTPUT / 'fusion_native_report.json'
ARCHIVE_PATH = OUTPUT / 'latest_result_Y0.f3d'


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def close_number(actual, expected, name, absolute=2e-5, relative=2e-7):
    require(math.isfinite(actual), name + ': nonfinite value')
    error = abs(actual - expected)
    require(error <= max(absolute, abs(expected) * relative),
            f'{name}: actual={actual:.17g}; expected={expected:.17g}; error={error:.6g}')
    return error


def rectangle(x1, z1, x2, z2):
    return dict(kind='polygon', points=[[x1, z1], [x2, z1], [x2, z2], [x1, z2]])


def plan_for(name, primitives, depth=7.25):
    return dict(depth_mm=depth, units='mm', source=dict(result_id='native_smoke_' + name),
                bodies=[dict(id=name, name=name, role='yoke', primitives=primitives)])


def scalar_report(created):
    return {key: created[key] for key in
            ('sketch_count', 'curve_count', 'depth_mm', 'body_reports', 'placement', 'import_id',
             'sketch_reports', 'clearance_mm', 'magnet_count', 'magnet_sketch_count')}


def primitive_area(primitive):
    """Analytic area in mm2, independent of Fusion profile construction."""
    if primitive['kind'] == 'circle':
        return math.pi * primitive['radius']**2
    require(primitive['kind'] == 'polygon', 'Pocket check needs a polygon or circle')
    points = primitive['points']
    x0, z0 = points[0]
    return abs(sum((a[0]-x0)*(b[1]-z0) - (b[0]-x0)*(a[1]-z0)
                   for a, b in zip(points, points[1:]+points[:1]))) / 2


def verify_merged_pockets(created, nominal, expanded):
    """Verify one native sketch with all independently selectable pockets."""
    require(created['sketch_count'] == 1 and len(created['sketches']) == 1,
            'All magnet pockets must be in exactly one sketch')
    require(created['magnet_sketch_count'] == 1, 'Merged magnet sketch count is not one')
    sketch = created['sketches'][0]
    count = len(expanded['bodies'])
    require(all(body['role'] == 'magnet' for body in expanded['bodies']), 'Unexpected yoke in hole sketch')
    require(sketch.isValid and sketch.profiles.count == count,
            'Magnet pockets are not independent closed profiles')
    require(created['magnet_count'] == count, 'Reported magnet count does not match section')
    close_number(created['clearance_mm'], 0.05, 'Per-side clearance', absolute=1e-12)
    expected_areas = []
    expected_curves = 0
    for source_body, body in zip(nominal['bodies'], expanded['bodies']):
        require(source_body['id'] == body['id'], 'Clearance changed body order or identity')
        require(len(body['primitives']) == 1, 'Pocket area check needs a single primitive per magnet')
        primitive = body['primitives'][0]
        area = primitive_area(primitive)
        expected_areas.append(area)
        expected_curves += 1 if primitive['kind'] == 'circle' else len(primitive['points'])
        source = source_body['primitives'][0]
        if source['kind'] == 'circle':
            close_number(area, math.pi * (source['radius'] + 0.05)**2,
                         body['id'] + ' circle clearance area')
        elif source['kind'] == 'polygon' and len(source['points']) == 4:
            # For rectangular magnets, derive nominal side lengths from their
            # rotated vertices. A 5x5 mm section must become 5.1x5.1 mm.
            p = source['points']
            u, v = [p[1][i]-p[0][i] for i in (0, 1)], [p[3][i]-p[0][i] for i in (0, 1)]
            width, height = math.hypot(*u), math.hypot(*v)
            if abs(u[0]*v[0]+u[1]*v[1]) <= width*height*1e-9:
                close_number(area, (width+0.1)*(height+0.1), body['id'] + ' rectangular clearance area')
    require(sketch.sketchCurves.count == expected_curves,
            'Merged sketch has missing, extra, or duplicated native curves')
    actual_areas = sorted(profile.areaProperties(adsk.fusion.CalculationAccuracy.HighCalculationAccuracy).area*100
                          for profile in sketch.profiles)
    for index, (actual, expected) in enumerate(zip(actual_areas, sorted(expected_areas))):
        close_number(actual, expected, f'Merged pocket area {index}')
    world_y = []
    for curve in sketch.sketchCurves:
        evaluator = curve.worldGeometry.evaluator
        ok, lo, hi = evaluator.getParameterExtents()
        require(ok, 'Cannot read merged native world-curve interval')
        for parameter in (lo, (lo+hi)/2, hi):
            ok, point = evaluator.getPointAtParameter(parameter)
            require(ok and point is not None, 'Cannot read merged native world-curve position')
            world_y.append(point.y*10)
    require(bool(world_y), 'Merged sketch has no native world geometry')
    close_number(min(world_y), expanded['depth_mm'], 'Merged minimum model Y', absolute=1e-5)
    close_number(max(world_y), expanded['depth_mm'], 'Merged maximum model Y', absolute=1e-5)
    for body in created['body_reports']:
        require(body['max_position_error_mm'] <= 1e-6, body['body_id'] + ': pocket model coordinates changed')
        require(body['max_curve_length_error_mm'] <= 1e-5, body['body_id'] + ': pocket curve length changed')
    output = scalar_report(created)
    output.update(profile_areas_mm2=actual_areas, expected_profile_areas_mm2=sorted(expected_areas),
                  total_pocket_area_mm2=sum(actual_areas), native_curve_count=sketch.sketchCurves.count,
                  y_bounds_mm=[min(world_y), max(world_y)])
    return output


def verify_sketches(created, expected_areas=None, expected_curves=None):
    """Independently inspect Fusion profiles and their world-space depth."""
    output = scalar_report(created)
    profile_results = []
    for sketch, body_report in zip(created['sketches'], created['body_reports']):
        require(sketch.isValid, 'Sketch object is invalid')
        # Inspect explicit world geometry, avoiding any ambiguity about the
        # coordinate system of a Sketch.boundingBox.
        world_y = []
        for curve in sketch.sketchCurves:
            evaluator = curve.worldGeometry.evaluator
            ok, lo, hi = evaluator.getParameterExtents()
            require(ok, 'Cannot read native world-curve interval')
            for parameter in (lo, (lo + hi) / 2, hi):
                ok, point = evaluator.getPointAtParameter(parameter)
                require(ok and point is not None, 'Cannot read native world-curve position')
                world_y.append(point.y * 10)
        require(bool(world_y), 'Sketch has no world geometry')
        close_number(min(world_y), created['depth_mm'], 'Minimum model Y', absolute=1e-5)
        close_number(max(world_y), created['depth_mm'], 'Maximum model Y', absolute=1e-5)
        actual_areas = sorted(
            profile.areaProperties(adsk.fusion.CalculationAccuracy.HighCalculationAccuracy).area * 100
            for profile in sketch.profiles)
        require(actual_areas, 'Sketch has no closed profiles')
        expected = (expected_areas or {}).get(body_report['body_id'])
        if expected is not None:
            require(len(actual_areas) == len(expected),
                    f"{body_report['body_id']}: profile count {len(actual_areas)} != {len(expected)}")
            for index, (actual, wanted) in enumerate(zip(actual_areas, sorted(expected))):
                close_number(actual, wanted, body_report['body_id'] + f' profile area {index}')
        else:
            # Current real geometry has no holes, so native closed-profile area
            # must equal the union's independently calculated planar-face area.
            close_number(sum(actual_areas), body_report['source_area_mm2'],
                         body_report['body_id'] + ' total profile area')
        expected_count = (expected_curves or {}).get(body_report['body_id'])
        if expected_count is not None:
            require(sketch.sketchCurves.count == expected_count,
                    f"{body_report['body_id']}: expected {expected_count} exact boundary curves, got {sketch.sketchCurves.count}")
        require(body_report['max_position_error_mm'] <= 1e-6,
                body_report['body_id'] + ': model coordinates changed')
        require(body_report['max_curve_length_error_mm'] <= 1e-5,
                body_report['body_id'] + ': curve lengths changed')
        profile_results.append(dict(body_id=body_report['body_id'], profile_areas_mm2=actual_areas,
                                    curve_count=sketch.sketchCurves.count,
                                    y_bounds_mm=[min(world_y), max(world_y)]))
    output['profile_verification'] = profile_results
    return output


def synthetic_cases():
    # The independent analytic areas expose unit, arc-direction and union errors.
    yield ('circle', plan_for('circle', [dict(kind='circle', center=[3.25, 4.5], radius=3.2)]),
           {'circle': [math.pi * 3.2**2]}, {'circle': 1})
    for side in (-1, 1):
        for thickness in (8.0, 25.0):
            radius, alpha = 20.0, 0.15
            beta = math.asin(min(1.0, thickness / radius))
            area = 0.5 * (radius**2 * (beta - alpha) +
                          (radius * thickness * math.cos(beta) if thickness < radius else 0.0))
            name = 'arc_' + ('L' if side < 0 else 'R') + ('_thin' if thickness < radius else '_sector')
            primitive = dict(kind='arc_support', pivot=[side * 25.0, 2.5], side=side,
                             radius=radius, thickness=thickness, alpha_rad=alpha)
            yield name, plan_for(name, [primitive], depth=-7.25), {name: [area]}, {name: 4 if thickness < radius else 3}
    yield ('adjoining_union', plan_for('adjoining_union', [rectangle(0, 0, 10, 4), rectangle(10, 0, 20, 4)]),
           {'adjoining_union': [80.0]}, None)
    yield ('overlap_union', plan_for('overlap_union', [rectangle(0, 0, 10, 4), rectangle(5, 0, 15, 4)]),
           {'overlap_union': [60.0]}, None)
    yield ('disjoint_union', plan_for('disjoint_union', [rectangle(0, 0, 2, 4), rectangle(5, 0, 8, 4)]),
           {'disjoint_union': [8.0, 12.0]}, {'disjoint_union': 8})
    # The frame should retain its internal hole. Fusion also exposes the central
    # hole as a separate selectable profile: areas are 64 mm2 (frame), 36 (hole).
    yield ('hole_frame', plan_for('hole_frame', [rectangle(0, 0, 10, 2), rectangle(0, 8, 10, 10),
                                               rectangle(0, 2, 2, 8), rectangle(8, 2, 10, 8)]),
           {'hole_frame': [36.0, 64.0]}, None)


def run(context):
    app = adsk.core.Application.get()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = dict(status='running', started_at=datetime.now(timezone.utc).isoformat(),
                  fusion_version=app.version, source_results_modified=False, checks=[])
    document = None
    main_created = None
    source_path = None
    source_before = None

    def write_report():
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf8')

    try:
        # Reload on every script run so debugging a checked-out adapter does not
        # accidentally test the prior copy cached by Fusion's Python interpreter.
        if str(FUSION_ROOT) not in sys.path:
            sys.path.insert(0, str(FUSION_ROOT))
        data = importlib.import_module('MagnetSectionSketch.section_data')
        drawing = importlib.import_module('MagnetSectionSketch.fusion_drawing')
        clearance = importlib.import_module('MagnetSectionSketch.clearance')
        data = importlib.reload(data)
        drawing = importlib.reload(drawing)
        clearance = importlib.reload(clearance)
        results = data.discover_results(WORKSPACE / 'gui' / 'projects')
        if not results:
            results = data.discover_results(FUSION_ROOT / 'MagnetSectionSketch' / 'examples')
        require(bool(results), 'No saved optimization result was found')
        result = results[0]
        source_path = Path(result['path'])
        source_before = (source_path.read_bytes(), source_path.stat().st_mtime_ns)
        report['source_file'] = str(source_path)
        report['source_sha256'] = hashlib.sha256(source_before[0]).hexdigest()
        report['result_id'] = result['result_id']
        # All operations below are isolated in this new document.
        document = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        require(design is not None, 'New scratch document has no Fusion Design')
        report['scratch_document_name'] = document.name
        write_report()

        def check(name, plan, expected_areas=None, expected_curves=None, keep=False):
            created = None
            item = dict(name=name, status='running')
            report['checks'].append(item)
            try:
                created = drawing.build_section(design, plan, fixed=True)
                item.update(verify_sketches(created, expected_areas, expected_curves))
                item['status'] = 'passed'
                return created if keep else None
            except Exception:
                item['status'] = 'failed'
                item['traceback'] = traceback.format_exc()
                return None
            finally:
                if created is not None and (not keep or item['status'] != 'passed'):
                    drawing.cleanup_section(created)
                write_report()

        main_plan = data.build_section(result, 0)
        main_created = check('latest_result_Y0', main_plan, keep=True)
        for depth in (-12.5, 12.5):
            check(f'latest_result_Y{depth:g}', data.build_section(result, depth))
        for name, plan, areas, curves in synthetic_cases():
            check(name, plan, areas, curves)

        # The holder workflow: all offset magnet holes share ONE sketch. Yoke
        # geometry is omitted so it cannot partition or overlap pocket profiles.
        merged_created = None
        merged_item = dict(name='latest_merged_magnet_pockets_clearance_0p05', status='running')
        report['checks'].append(merged_item)
        baseline_occurrences = design.rootComponent.occurrences.count
        try:
            nominal = data.build_section(result, 0, include_magnets=True, include_yoke=False)
            expanded = clearance.apply_clearance(nominal, 0.05)
            require(not clearance.find_pocket_conflicts(expanded), 'Expanded magnet pockets touch or overlap')
            merged_created = drawing.build_section(design, expanded, separate=False, fixed=True)
            merged_item.update(verify_merged_pockets(merged_created, nominal, expanded))
            merged_item['status'] = 'passed'
        except Exception:
            merged_item['status'] = 'failed'
            merged_item['traceback'] = traceback.format_exc()
        finally:
            if merged_created is not None:
                drawing.cleanup_section(merged_created)
            require(design.rootComponent.occurrences.count == baseline_occurrences,
                    'Merged pocket cleanup retained or removed the wrong occurrence')
            write_report()

        # Documents.add creates a hybrid document. Explicitly create a second,
        # disposable part document to cover the single-component restriction.
        # The user's existing document and the retained Y=0 hybrid result are
        # never converted between design intents.
        part_document = None
        part_item = dict(name='part_document_root_sketches', status='running', sections=[])
        report['checks'].append(part_item)
        try:
            require(hasattr(adsk.fusion, 'DesignIntentTypes'), 'Part design intent is unavailable in this Fusion release')
            part_document = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
            part_design = adsk.fusion.Design.cast(app.activeProduct)
            require(part_design is not None, 'Scratch part document has no Fusion Design')
            part_design.designIntent = adsk.fusion.DesignIntentTypes.PartDesignIntentType
            part_root = part_design.rootComponent
            original_name = part_root.name
            # These stand in for pre-existing user geometry and metadata, but
            # belong exclusively to this scratch document.
            sentinel = part_root.sketches.add(part_root.xYConstructionPlane)
            sentinel.name = 'Existing sketch — must survive section cleanup'
            sentinel.sketchCurves.sketchLines.addByTwoPoints(
                adsk.core.Point3D.create(0, 0, 0), adsk.core.Point3D.create(1, 0, 0))
            part_root.attributes.add('FusionSectionSmoke', 'sentinel', 'keep')
            baseline_sketches = part_root.sketches.count
            baseline_planes = part_root.constructionPlanes.count
            for depth in (0, 12.5):
                created = None
                try:
                    plan = data.build_section(result, depth)
                    created = drawing.build_section(part_design, plan, fixed=True)
                    item = verify_sketches(created)
                    require(created['placement'] == 'part_root', 'Part section was not placed in root')
                    require(created['occurrence'] is None, 'Part section attempted to create an occurrence')
                    require(part_root.occurrences.count == 0, 'Part document contains child occurrences')
                    require(part_root.name == original_name, 'Existing root name changed')
                    require(sentinel.isValid and sentinel.sketchCurves.count == 1, 'Existing sketch changed')
                    require(part_root.attributes.itemByName('FusionSectionSmoke', 'sentinel').value == 'keep',
                            'Existing root attribute changed')
                    require(part_root.sketches.count == baseline_sketches + created['sketch_count'],
                            'Unexpected sketch count in part document')
                    part_item['sections'].append(item)
                finally:
                    if created is not None:
                        drawing.cleanup_section(created)
                require(part_root.sketches.count == baseline_sketches, 'Section cleanup removed or retained wrong sketches')
                require(part_root.constructionPlanes.count == baseline_planes, 'Section cleanup retained its offset plane')
                require(sentinel.isValid and sentinel.sketchCurves.count == 1, 'Cleanup changed existing sketch')
                require(part_root.name == original_name, 'Cleanup changed existing root name')
                require(part_root.attributes.itemByName('FusionSectionSmoke', 'sentinel').value == 'keep',
                        'Cleanup changed existing root attribute')
            part_item['status'] = 'passed'
        except Exception:
            part_item['status'] = 'failed'
            part_item['traceback'] = traceback.format_exc()
        finally:
            # This is only the new disposable part document created above;
            # discard it without saving or affecting the user's documents.
            if part_document is not None and part_document.isValid:
                part_document.close(False)
            document.activate()
            write_report()

        require(main_created is not None, 'Latest result at Y=0 could not be created; see per-check traceback')
        require(design.rootComponent.occurrences.count == 1, 'Temporary test occurrences remain in scratch document')
        source_after = (source_path.read_bytes(), source_path.stat().st_mtime_ns)
        report['source_results_modified'] = source_after != source_before
        require(not report['source_results_modified'], 'Source result was modified')
        export_options = design.exportManager.createFusionArchiveExportOptions(str(ARCHIVE_PATH))
        require(design.exportManager.execute(export_options), 'Local F3D export failed')
        require(ARCHIVE_PATH.is_file() and ARCHIVE_PATH.stat().st_size > 0, 'Local F3D artifact is absent/empty')
        report['native_f3d'] = str(ARCHIVE_PATH)
        report['native_f3d_bytes'] = ARCHIVE_PATH.stat().st_size
        report['native_f3d_sha256'] = hashlib.sha256(ARCHIVE_PATH.read_bytes()).hexdigest()
        report['status'] = 'passed' if all(item['status'] == 'passed' for item in report['checks']) else 'failed'
        # Leave the real result visible; test geometry was removed above.
        document.activate()
        app.activeViewport.fit()
    except Exception:
        report['status'] = 'failed'
        report['traceback'] = traceback.format_exc()
    finally:
        if source_path is not None and source_before is not None:
            report['source_results_modified'] = (source_path.read_bytes(), source_path.stat().st_mtime_ns) != source_before
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        report['passed_checks'] = sum(item['status'] == 'passed' for item in report['checks'])
        report['failed_checks'] = sum(item['status'] == 'failed' for item in report['checks'])
        write_report()
        app.userInterface.messageBox(
            f"Native Fusion section smoke: {report['status']}\n"
            f"Passed: {report['passed_checks']} / Failed: {report['failed_checks']}\n"
            f"Report: {REPORT_PATH}\n"
            + (f"F3D: {ARCHIVE_PATH}" if report.get('native_f3d') else 'No verified native F3D was exported.'),
            'Magnet Section — native verification')

