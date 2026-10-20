"""Persist a synthetic failure example and verify historical artifacts unchanged."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,xml.etree.ElementTree as ET
import numpy as np
import axisym as a
from test_optimization_stop import FakeModel
from optimize_small import run
from shape_safety import ShapeSafetyError
from optimization_run import write_json

root=a.BASE/'verification'/('zero_stop_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'));root.mkdir(parents=True,exist_ok=False)
model=FakeModel();called_after_zero=[]
def sequence(fun,p,**kw):
    fun(np.full(10,.2));fun(np.full(10,.5));fun(np.full(10,-5.));called_after_zero.append(True)
try:
    run('adjoint',output_dir=root/'synthetic_failure',model_factory=lambda:model,optimizer=sequence)
except ShapeSafetyError as error:
    assert error.details['reason']=='ZERO_THICKNESS_TOPOLOGY_UNSUPPORTED'
else:raise AssertionError('Failure did not propagate')
assert len(model.solves)==2 and not called_after_zero
failure=json.loads((root/'synthetic_failure/failure.json').read_text());assert failure['status']=='FAILED'
assert failure['last_valid']['p_mm']==[.5]*10 and failure['best_valid']['p_mm']==[.2]*10
backup=a.BASE/'implementation_backups/zero_stop_20261019_121640/before_sha256.json'
before=json.loads(backup.read_text(encoding='utf-8-sig'));preserved=[]
for row in before['protected']:
    actual=hashlib.sha256(Path(row['Path']).read_bytes()).hexdigest()
    preserved.append({'path':row['Path'],'sha256':actual,'unchanged':actual.lower()==row['Hash'].lower()})
assert all(row['unchanged'] for row in preserved)
suite=ET.parse(a.BASE/'verification/zero_thickness_stop_tests.xml').getroot();s=suite if suite.tag=='testsuite' else suite.find('testsuite')
assert s.attrib['failures']=='0' and s.attrib['errors']=='0'
report={'scope':'Synthetic lifecycle example only; no new physical optimization or long search','tests':dict(s.attrib),'failure_example':str(root/'synthetic_failure'),'failure_status':failure['status'],'failure_reason':failure['reason'],'failed_p_mm':failure['failed_candidate']['p_mm'],'last_valid_p_mm':failure['last_valid']['p_mm'],'best_valid_p_mm':failure['best_valid']['p_mm'],'successful_synthetic_forward_calls_before_failure':len(model.solves),'callbacks_after_failure':len(called_after_zero),'historical_artifacts':preserved,'backup':str(backup.parent),'changed_files':['shape_safety.py','axisym.py','optimize_small.py','optimization_run.py','test_optimization_stop.py','REPRODUCE_NATIVE.md'],'positive_thickness_policy':'t_i > tau_i, tau_i=16*float64_eps*(5+sum(abs(M_ij*p_j))); <=tau within roundoff is fatal zero/ambiguous, < -tau is fatal negative. No clipping or positive manufacturing floor.','geometry_minimum':'49 vertices /48 straight segments and flat back: endpoint minima are exact on each segment.','timing_note':'Historical57.909/209.766 s results unchanged; both used adjoint constraint derivatives. New checkpoint code was not performance-benchmarked.'}
write_json(root/'verification.json',report);write_json(a.BASE/'verification/zero_thickness_stop_latest.json',{'verification_report':str(root/'verification.json'),'failure_example':str(root/'synthetic_failure')});print(json.dumps(report,indent=2))
