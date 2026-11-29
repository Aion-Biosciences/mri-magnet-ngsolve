"""Read-only real-data native field verification; no mesh modification or solve."""
from pathlib import Path
import json
import time

import numpy as np

from magnet_gui.native_field_reader import NativeFieldReader, NATIVE_FILES
from magnet_gui.result_bundle import sha_file


def validate(run):
    files=[run/'output/field_state'/name for name in NATIVE_FILES]
    files += [run/'output/field_manifest.json',run/'output/project.json',run/'output/roi_sections.npz']
    before={p:sha_file(p) for p in files}
    started=time.perf_counter()
    with NativeFieldReader(run) as reader:
        loaded_seconds=time.perf_counter()-started
        center=reader.evaluate_air([reader.project['roi']['center_mm']])[0]
        checks=[]
        with np.load(run/'output/roi_sections.npz',allow_pickle=False) as data:
            for plane in ('xz','yz','xy'):
                points=np.asarray(data[plane+'_points_mm']).reshape(-1,3)
                expected=np.asarray(data[plane+'_B_T']).reshape(-1,3)
                actual=reader.evaluate_air(points)
                delta=np.abs(actual-expected)
                maximum=float(delta.max())
                relative_norm=float(np.linalg.norm(actual-expected)/np.linalg.norm(expected))
                assert maximum < 1e-11, (plane,maximum)
                checks.append(dict(plane=plane,samples=len(points),max_component_error_T=maximum,
                                   relative_vector_norm_error=relative_norm))
        result=dict(source_run=run.name,status='passed',load_seconds=loaded_seconds,
                    elapsed_seconds=time.perf_counter()-started,ndof=reader.provenance['ndof'],
                    center_mm=reader.project['roi']['center_mm'],center_B_T=center.tolist(),
                    center_magnitude_T=float(np.linalg.norm(center)),saved_plane_checks=checks,
                    new_FEM_solves=0,remeshed=False,recurved=False)
    assert before=={p:sha_file(p) for p in files}
    result.update(source_files_unchanged=len(files),source_sha256={p.relative_to(run).as_posix():d for p,d in before.items()})
    return result


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    report=dict(format='native-field-reader-validation/1.0',tests=[validate(root/'runs'/name) for name in
                ('gui_20261128_223802_259c5d34','gui_20261129_132523_f5bd074e')])
    path=root/'gui/validation/native_field_reader_20261129.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({**report,'report_path':str(path)},ensure_ascii=False,indent=2))
