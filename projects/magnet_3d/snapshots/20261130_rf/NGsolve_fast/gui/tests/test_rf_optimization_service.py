"""Optimization API/snapshot/archive boundaries. No numerical solves."""
import copy
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from magnet_gui.jobs import read,write
from magnet_gui.rf_device_results import RESULT_PATH, seal, load
from magnet_gui.rf_device_service import publish_result
from magnet_gui.rf_optimization_service import (SUMMARY_PATH,CHECKPOINT_PATH,
    remaining_wall_seconds, _verify_environment)
from magnet_gui.rf_results import digest
from magnet_gui.rf_resources import worker_environment, resource_settings
from magnet_gui.rf_runtime_worker import runtime_record
from magnet_gui.result_bundle import read_record,sha_file
import test_rf_device_storage as fixtures
import test_rf_api as api_fixtures


class RFOptimizationServiceTests(unittest.TestCase):
    setUp = fixtures.RFDeviceStorageTests.setUp
    accepted_fixture = fixtures.RFDeviceStorageTests.accepted_fixture

    def mock_core(self):
        def validate(project,design):
            return dict(format='rf-optimization-spec/fixture',design=copy.deepcopy(design),
                        variables=[],max_seconds=design['optimization']['max_seconds'],
                        max_evaluations=design['optimization']['max_evaluations'])
        return dict(
            **{'magnet_gui.rf_optimization':SimpleNamespace(validate_optimization=validate,
                    validate_resume=Mock(return_value={}))},
            **{'magnet_gui.rf_optimization_worker':SimpleNamespace(validate_resume_files=Mock(return_value=True))})

    def start(self):
        with patch.dict(sys.modules,self.mock_core()), \
             patch('magnet_gui.rf_device_service.threading.Thread') as thread:
            result = self.service.optimize(self.dc.name,self.design)
            thread.return_value.start.assert_called_once()
        return self.service.jobs._run(result['id'])

    def test_optimizer_has_immutable_inputs_and_explicit_action(self):
        run = self.start()
        job = self.service.jobs.get(run.name)
        self.assertEqual(job['action'],'optimize_device')
        self.assertEqual(job['mode'],'rf_optimize')
        self.assertIsNone(job['new_FEM_solves'])
        self.assertNotEqual(job['numerical_progress'].get('status'),'not_run')
        manifest = read(run/'validation/rf_input_manifest.json')
        self.assertIn('config/rf_optimization_request.json',manifest)
        self.assertIn('source_dc/output/field_state/potential.sol',manifest)
        self.assertTrue(all(sha_file(run/name)==expected for name,expected in manifest.items()))
        self.assertEqual(read(run/'rf_design.json')['design'],self.design)
        self.assertEqual(remaining_wall_seconds(run,self.design),self.design['optimization']['max_seconds'])

    def test_partial_best_is_provisional_and_never_a_completed_field_result(self):
        run = self.start()
        summary = dict(status='cancelled',baseline={'snr':1.},best={'snr':2.,'design':self.design},
                       history=[],validated_final=False,elapsed_s=10.,evaluations=2,resume_available=True)
        summary['digest'] = digest(summary)
        (run/Path(SUMMARY_PATH).parent).mkdir(parents=True)
        write(run/SUMMARY_PATH,summary)
        write(run/CHECKPOINT_PATH,dict(budget=dict(elapsed_s=10.,max_seconds=self.design['optimization']['max_seconds'])))
        write(run/'rf_status.json',dict(status='cancelled',result_id=None))
        result = self.service.optimization_report(run.name)
        self.assertTrue(result['provisional'])
        self.assertFalse(result['validated_final'])
        self.assertTrue(result['resume_available'])
        self.assertEqual(result['best']['snr'],2.)
        with self.assertRaises(ValueError):
            self.service.device_report(run.name)
        summary['best']['snr']=3.
        write(run/SUMMARY_PATH,summary)
        with self.assertRaisesRegex(ValueError,'ハッシュ'):
            self.service.optimization_report(run.name)

    def test_queued_summary_does_not_claim_evaluation_or_resume(self):
        run=self.start()
        result=self.service.optimization_report(run.name)
        self.assertIsNone(result['best'])
        self.assertFalse(result['resume_available'])
        self.assertEqual(result['evaluations'],0)

    def test_archive_selects_best_condition_without_modifying_initial_snapshot(self):
        run=self.start()
        initial=(run/'rf_design.json').read_bytes()
        initial_source=(run/'source_dc/output/rf_design.json').read_bytes()
        value=self.accepted_fixture(run)
        best=copy.deepcopy(value['design']);best['coil']['inner_diameter_m']+=.001
        summary=dict(status='completed',validated_final=True,baseline={'snr':1.},best={'snr':2.,'design':best},
                     history=[],elapsed_s=10.,evaluations=4,resume_available=False)
        value.update(design=best,design_id='rfdesign_'+digest(best),optimization=summary)
        for phase in ('baseline','best','baseline_refined','best_refined'):
            path=run/'output/rf_device/optimization'/phase/'native/solution.sol'
            path.parent.mkdir(parents=True)
            path.write_bytes(b'accepted opaque fixture; no FEM')
            value['files'][path.relative_to(run).as_posix()]=dict(bytes=path.stat().st_size,sha256=sha_file(path))
        value=seal(value);write(run/RESULT_PATH,value)
        (run/Path(SUMMARY_PATH).parent).mkdir(parents=True)
        write(run/SUMMARY_PATH,summary)
        write(run/'rf_status.json',dict(status='completed',result_id=value['id']))
        archive=publish_result(self.service,run)
        self.assertTrue(archive['filename'].startswith('RFOPT_'))
        restored=self.service.repository.bundles.mount(archive['id'])
        self.assertEqual(read(restored/'output/rf_design.json')['design'],best)
        self.assertEqual(load(restored),value)
        record=read_record(self.service.repository.bundles.find(archive['id']))
        self.assertEqual(record['rf_design_id'],value['design_id'])
        self.assertEqual(record['rf']['design_id'],value['design_id'])
        self.assertEqual((run/'rf_design.json').read_bytes(),initial)
        self.assertEqual((run/'source_dc/output/rf_design.json').read_bytes(),initial_source)
        self.assertEqual(self.service.optimization_report(archive['id'])['best']['design'],best)
        self.assertEqual(self.service.device_results(self.dc.name)['results'][0]['optimization'],summary)

    def test_completed_but_refinement_uncertified_archive_is_explicit(self):
        run=self.start();value=self.accepted_fixture(run)
        value['optimization']=dict(status='completed',validated_final=False,validation={'status':'mesh_not_certified'})
        value=seal(value);write(run/RESULT_PATH,value)
        result=publish_result(self.service,run)
        self.assertTrue(result['filename'].startswith('RFOPT_UNVERIFIED_'))
        bundle=read_record(self.service.repository.bundles.find(result['id']))
        self.assertFalse(bundle['result_archive']['rf_summary']['optimization_validated_final'])
        value['optimization']['status']='cancelled'
        write(run/RESULT_PATH,seal(value))
        with self.assertRaisesRegex(ValueError,'中断'):
            publish_result(self.service,run)

    def resume_fixture(self):
        run=self.start()
        budget=dict(max_seconds=self.design['optimization']['max_seconds'],elapsed_s=11.,
                    max_evaluations=self.design['optimization']['max_evaluations'],evaluations=2)
        write(run/CHECKPOINT_PATH,dict(budget=budget))
        write(run/'validation/rf_worker_runtime.json',{'fixture':True})
        (run/'optimization_work/eval_00001').mkdir(parents=True)
        (run/'optimization_work/eval_00001/proof.json').write_text('{}')
        write(run/'rf_status.json',dict(status='cancelled'))
        write(run/'rf_host.json',dict(owned_processes_stopped=True,external_cleanup_confirmed=True,elapsed_wall_seconds=41.))
        return run

    def test_resume_copies_accepted_state_to_new_run_and_keeps_original_budget(self):
        old=self.resume_fixture();before=(old/'rf_design.json').read_bytes()
        with patch.dict(sys.modules,self.mock_core()), \
             patch('magnet_gui.rf_optimization_service._verify_environment'), \
             patch('magnet_gui.rf_device_service.threading.Thread'):
            result=self.service.resume_optimization(old.name)
        run=self.service.jobs._run(result['id'])
        self.assertNotEqual(run,old)
        self.assertEqual((old/'rf_design.json').read_bytes(),before)
        self.assertEqual((run/'rf_design.json').read_bytes(),before)
        self.assertEqual(remaining_wall_seconds(run,self.design),self.design['optimization']['max_seconds']-41.)
        request=read(run/'config/rf_optimization_request.json')
        self.assertEqual(request['parent_job_id'],old.name)
        self.assertEqual(request['resume_directory'],'resume_source')
        self.assertEqual(request['resume_elapsed_s'],41.)
        self.assertEqual(read(old/CHECKPOINT_PATH)['budget']['elapsed_s'],11.)
        self.assertTrue((run/'resume_source/optimization_work/eval_00001/proof.json').is_file())
        manifest=read(run/'validation/rf_input_manifest.json')
        self.assertIn('resume_source/'+CHECKPOINT_PATH,manifest)
        self.assertTrue(all(sha_file(run/name)==sha for name,sha in manifest.items()))

    def test_native_time_after_checkpoint_cannot_reset_resume_budget(self):
        old=self.resume_fixture()
        host=read(old/'rf_host.json');host['elapsed_wall_seconds']=self.design['optimization']['max_seconds']+1.
        write(old/'rf_host.json',host)
        with patch.dict(sys.modules,self.mock_core()), \
             patch('magnet_gui.rf_optimization_service._verify_environment'), \
             patch('magnet_gui.rf_device_service.threading.Thread') as thread:
            with self.assertRaisesRegex(ValueError,'予算'):
                self.service.resume_optimization(old.name)
            thread.assert_not_called()

    def test_resume_rejects_code_change_before_launch(self):
        old=self.resume_fixture()
        with (self.root/'gui/magnet_gui/rf_jobs.py').open('a') as stream:stream.write('\n# changed runtime\n')
        with patch.dict(sys.modules,self.mock_core()), patch('magnet_gui.rf_device_service.threading.Thread') as thread:
            with self.assertRaisesRegex(ValueError,'実装'):
                self.service.resume_optimization(old.name)
            thread.assert_not_called()

    def test_resume_environment_probe_compares_actual_selected_interpreter(self):
        run=self.start()
        env=worker_environment(os.environ,self.root,resource_settings(self.design),run=run)
        with patch.dict(os.environ,env,clear=True):
            record=runtime_record(self.design)
        write(run/'validation/rf_worker_runtime.json',record)
        _verify_environment(self.service,run,self.design)
        record['packages']['ngsolve']='changed'
        write(run/'validation/rf_worker_runtime.json',record)
        with self.assertRaisesRegex(ValueError,'ライブラリ'):
            _verify_environment(self.service,run,self.design)

    def test_managed_start_real_optimizer_mock_fields_and_archive_roundtrip(self):
        from magnet_gui.rf_optimization_worker import run_optimization_job
        from magnet_gui.rf_geometry import build_geometry
        from test_rf_optimization import fake_report
        self.design['coil']['turns']=1
        self.design['optimization'].update(max_evaluations=6,max_seconds=60.)
        for item in self.design['optimization']['parameters']:
            item['enabled']=item['path']=='coil.inner_diameter_m'
            if item['enabled']:item.update(lower=.01,upper=.014)
        with patch('magnet_gui.rf_device_service.threading.Thread'):
            job=self.service.optimize(self.dc.name,self.design)
        run=self.service.jobs._run(job['id'])
        original=(run/'rf_design.json').read_bytes()
        def evaluate(candidate,progress,cancel):
            cancel()
            design=read(candidate/'rf_design.json')['design']
            project=read(candidate/'rf_project.json')
            return fake_report(design,build_geometry(project,design),candidate)
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline',side_effect=evaluate) as numerical:
            self.assertEqual(run_optimization_job(run),0)
        self.assertEqual(numerical.call_count,6)
        summary=self.service.optimization_report(run.name)
        self.assertFalse(summary['provisional'])
        self.assertTrue(summary['validated_final'])
        self.assertGreater(summary['best']['snr'],summary['baseline']['snr'])
        archive=publish_result(self.service,run)
        mounted=self.service.repository.bundles.mount(archive['id'])
        final=load(mounted)
        self.assertEqual(final['design'],summary['selected_final']['design'])
        self.assertEqual(read(mounted/'output/rf_design.json')['design'],final['design'])
        self.assertEqual((run/'rf_design.json').read_bytes(),original)

    def test_gpu_resume_requires_proven_identical_wsl_libraries(self):
        run=self.start()
        design=copy.deepcopy(self.design);design['numerics'].update(backend='gpu',linear_backend='cudss')
        fingerprint={'environment':'/env1','cudss_sha256':'a'*64}
        fake=SimpleNamespace(runtime_fingerprint=lambda *a,**k:fingerprint)
        with patch.dict(sys.modules,{'magnet_gui.rf_gpu_backend':fake}):
            original=runtime_record(design)
        write(run/'validation/rf_worker_runtime.json',original)
        def probe(value):
            return patch('magnet_gui.rf_optimization_service.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=json.dumps(value)))
        with probe(original):_verify_environment(self.service,run,design)
        changed=copy.deepcopy(original)
        changed['requested_gpu_runtime']['fingerprint']['cudss_sha256']='b'*64
        with probe(changed),self.assertRaisesRegex(ValueError,'ライブラリ'):
            _verify_environment(self.service,run,design)
        original['requested_gpu_runtime']={'available':False,'error':'unavailable'}
        write(run/'validation/rf_worker_runtime.json',original)
        with probe(original),self.assertRaisesRegex(ValueError,'WSL/CUDA'):
            _verify_environment(self.service,run,design)


class RFOptimizationApiTests(unittest.TestCase):
    handler=api_fixtures.RfApiTests.handler
    response=api_fixtures.RfApiTests.response
    def setUp(self):
        api_fixtures.RfApiTests.setUp(self)
        for name in ('optimize','resume_optimization','optimization_report'):
            setattr(self.rf,name,Mock(return_value={'operation':name}))

    def test_explicit_start_resume_and_summary(self):
        cases=[('POST','/api/rf/optimize',dict(result_id=self.source,design=self.design),self.rf.optimize,(self.source,self.design),202),
               ('POST','/api/rf/optimization/resume',dict(job_id=self.job_id),self.rf.resume_optimization,(self.job_id,),202),
               ('GET','/api/rf/optimization?id='+self.job_id,{},self.rf.optimization_report,(self.job_id,),200)]
        for method,path,data,function,args,status in cases:
            handler=self.handler(path,data);getattr(handler,'do_'+method)()
            self.assertEqual(self.response(handler)[0],status)
            function.assert_called_once_with(*args)
        self.jobs.prepare.assert_not_called()

    def test_resume_cannot_override_design_or_budget_and_rejects_cross_origin(self):
        for data in ({'job_id':self.job_id,'design':{}},{'job_id':self.job_id,'max_seconds':99999},{}):
            handler=self.handler('/api/rf/optimization/resume',data);handler.do_POST()
            self.assertEqual(self.response(handler)[0],400)
        handler=self.handler('/api/rf/optimize',dict(result_id=self.source,design=self.design),headers={'Origin':'https://foreign.invalid'})
        handler.do_POST();self.assertEqual(self.response(handler)[0],403)
        self.rf.resume_optimization.assert_not_called();self.rf.optimize.assert_not_called()


if __name__=='__main__':unittest.main()
