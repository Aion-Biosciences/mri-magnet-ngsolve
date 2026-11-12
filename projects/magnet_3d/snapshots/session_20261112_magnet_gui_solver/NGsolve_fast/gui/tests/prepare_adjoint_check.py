"""Prepare an isolated numerical check; this command never solves a field."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'gui'), str(ROOT/'gui/tests')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--project', type=Path)
    source.add_argument('--fixture', choices=('cylinder','prism','outer'))
    parser.add_argument('--threads', type=int, choices=(1,2,4), default=1)
    args = parser.parse_args()
    if not args.name.startswith('gui_adjoint_check_'):
        parser.error('Use a new gui_adjoint_check_... name (not a GUI job ID).')
    if args.project:
        project_path = args.project.resolve()
        project = json.loads(project_path.read_text(encoding='utf-8'))
        source_record = dict(path=str(project_path),sha256=hashlib.sha256(project_path.read_bytes()).hexdigest())
    else:
        from adjoint_test_projects import cylinder_two_variable_project, prism_two_variable_project, outer_circular_project
        project = dict(cylinder=cylinder_two_variable_project,prism=prism_two_variable_project,outer=outer_circular_project)[args.fixture]()
        source_record = dict(synthetic_fixture=args.fixture)
    from magnet_gui.server import App
    from magnet_gui.solver_adapter import export_case
    app = App(ROOT)
    exported = export_case(project)
    run = app.jobs._prepare(args.name, project, exported, 'optimize', 'gpu', 25,
                            gradient_method='adjoint',threads=args.threads)
    shutil.copy2(ROOT/'gui/tests/check_adjoint_numerics.py', run/'code/check_gui_adjoint_numerics.py')
    (run/'validation/check_scope.json').write_text(json.dumps(dict(source=source_record,
        purpose='Few representative adjoint/finite-difference checks; no exhaustive finite-difference production search',
        project_hash=exported['project_hash'],active_variables=len(exported['variables']),
        prepare_only=True),indent=2,ensure_ascii=False),encoding='utf-8')
    print(run)


if __name__ == '__main__':
    main()
