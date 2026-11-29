"""Deterministic RF optimization contracts, using sealed data-only fake fields."""
import copy
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from magnet_gui.jobs import read, write
from magnet_gui.result_bundle import sha_file
from magnet_gui.rf_geometry import build_geometry
from magnet_gui.rf_results import digest, make_record, SOURCE_HASHES
from magnet_gui.rf_schema import default_design
from magnet_gui.rf_scenarios import apply_scenario
from magnet_gui.rf_device_results import seal, load
from magnet_gui.rf_optimization import (OptimizationSession, accepted_metrics, candidate_design,
    validate_optimization, validate_resume, refinement_validation, CandidateEvaluationTimeout, MAX_CHECKPOINT_BYTES)
from magnet_gui.rf_optimization_worker import run_optimization_job, validate_resume_files, CHECKPOINT, SUMMARY
from test_rf_domain import project


def inputs():
    p = project()
    source = {k:'a'*64 for k in SOURCE_HASHES}
    source.update(result_id='fixture', dc_model_version='test/1')
    d = apply_scenario(default_design(p, source))
    d['coatings'].update(contact='conductive', contact_resistance_ohm=0.)
    d['coil']['turns'] = 1
    d['optimization'].update(max_evaluations=6, max_seconds=60.)
    for variable in d['optimization']['parameters']:
        if variable['path'] == 'coil.inner_diameter_m':
            variable.update(enabled=True, lower=.01, upper=.014)
    return p, d


def fake_report(design, geometry, directory=None, *, snr=None, refined_factor=1.001):
    """Opaque numerical fixtures never import or deserialize an FEM field."""
    fine = design['numerics']['maxh_m'] is not None
    snr = design['coil']['inner_diameter_m']*1000 if snr is None else snr
    factor = refined_factor if fine else 1.
    snr *= factor
    names = ['field_preview.json','roi_samples.npz','plane_samples.npz','native/metadata.json',
             'native/mesh.native.json','native/solution.sol','native/eqs_potential.sol']
    if design['coil']['kind'] == 'litz':
        names += ['native/template.sol','native/recovered_potential.sol']
    files = {}
    for name in names:
        relative='output/rf_device/'+name
        if directory:
            path=directory/relative; path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'opaque test fixture; never deserialize')
            files[relative]=dict(bytes=path.stat().st_size,sha256=sha_file(path))
        else:
            files[relative]=dict(bytes=1,sha256='a'*64)
    reports=[]
    for f in (.75e6,1e6,1.25e6):
        reports.append(dict(accepted=True,frequency_hz=f,impedance_ohm=dict(real=1.,imag=f/1e6),
            true_relative_residual=1e-12,power_balance_relative=1e-10,
            field_normalization='1 A rms terminal current',new_FEM_solves=1,
            dielectric=dict(accepted=True,frequency_hz=f,relative_residual=1e-12,
                power_balance_relative=1e-12,floating_charge_balance_relative=1e-12,quadrature_refinement_relative=1e-8),
            mesh_controls={key:design['numerics'].get(key) or default for key,default in
                [('maxh_m',.003),('conductor_maxh_m',.00025),('body_maxh_m',.0015),
                 ('observation_maxh_m',.0002),('domain_padding_m',.009)]}))
    value=seal(dict(created_at='2026-11-29T00:00:00+00:00',job_id='test',source_dc=design['source_dc'],
        design=design,design_id='rfdesign_'+digest(design),em=reports[1],geometry=geometry,
        frequency_reports=reports,frequency_solutions=3,new_FEM_solves=3,files=files,
        nmr=dict(status='estimated',snr_terminal_ideal_t0=snr,
                 signal=dict(terminal_rms_V=snr*1e-9),excitation=dict(quadrature_convergence=dict(converged=True))),
        circuit=dict(target_frequency_hz=1e6,Qinternal=10.*factor,interpolation=dict(verified=True),
            target=dict(internal_resistance_ohm=1.*factor,inductance_H=1e-6*factor),
            samples=dict(frequencies_hz=[r['frequency_hz'] for r in reports],
                         winding_impedance_ohm=[[1.,r['frequency_hz']/1e6] for r in reports])),
        verification=dict(measurement='not_verified')))
    if directory:
        write(directory/'output/rf_device/result.json',value)
    return value


class OptimizationCoreTests(unittest.TestCase):
    def setUp(self):
        self.project,self.design=inputs()
        self.runtime={'runtime/rf_optimization.py':'a'*64}
        self.saved=[]; self.calls=[]

    def evaluate(self,design,phase,index):
        self.calls.append((copy.deepcopy(design),phase,index))
        return fake_report(design,build_geometry(self.project,design))

    def session(self,**kwargs):
        return OptimizationSession(self.project,self.design,self.runtime,self.evaluate,
            persist=lambda state,summary:self.saved.append(copy.deepcopy(state)),**kwargs)

    def test_full_search_reserves_two_independent_refinements_and_keeps_fixed_physics(self):
        initial=copy.deepcopy(self.design)
        result=self.session().run()
        self.assertEqual(result['status'],'completed')
        self.assertEqual(result['termination_reason'],'budget_exhausted')
        self.assertEqual(result['evaluations'],6)
        self.assertTrue(result['validated_final'])
        self.assertEqual([x[1] for x in self.calls[-2:]],['refine_baseline','refine_best'])
        self.assertGreater(result['best']['snr'],result['baseline']['snr'])
        self.assertEqual(result['selected_final'],result['best_refined'])
        self.assertEqual(self.design,initial)
        for d,_,_ in self.calls:
            for key in ('source_dc','materials','receiver','coatings','litz'):
                self.assertEqual(d[key],initial[key])
        self.assertEqual(self.project,project())
        state=self.saved[-1]
        self.assertEqual(state['digest'],digest({k:v for k,v in state.items() if k!='digest'}))
        self.assertEqual(result['digest'],digest({k:v for k,v in result.items() if k!='digest'}))

    def test_unconverged_quadrature_or_unverified_circuit_never_enters_objective(self):
        report=self.evaluate(self.design,'baseline',1)
        for key in ('quadrature','circuit'):
            bad=copy.deepcopy(report)
            if key=='quadrature':bad['nmr']['excitation']['quadrature_convergence']['converged']=False
            else:bad['circuit']['interpolation']['verified']=False
            bad=seal(bad)
            with self.assertRaises(ValueError):accepted_metrics(bad,self.design)
        report['_candidate_directory']='optimization_work/eval_00001'
        self.assertEqual(accepted_metrics(report,self.design)['snr_terminal'],10.)

    def test_unsupported_litz_product_material_and_output_objectives_are_rejected(self):
        for path in ('litz.strands','litz.product_id','coil.kind','coatings.additional_cu.thickness_m'):
            d=copy.deepcopy(self.design)
            next(p for p in d['optimization']['parameters'] if p['path']==path)['enabled']=True
            with self.subTest(path=path),self.assertRaises(ValueError):validate_optimization(self.project,d)
        for objective in ('snr_output','q_internal'):
            d=copy.deepcopy(self.design);d['optimization']['objective']=objective
            with self.assertRaises(ValueError):validate_optimization(self.project,d)

    def test_pcb_oz_changes_physical_copper_and_rejects_unrelated_measured_stack(self):
        d=copy.deepcopy(self.design)
        next(p for p in d['optimization']['parameters'] if p['path']=='pcb.nominal_oz')['enabled']=True
        validate_optimization(self.project,d)
        changed=candidate_design(d,{'pcb.nominal_oz':4})
        self.assertAlmostEqual(changed['pcb']['copper_thickness_m'],140e-6)
        d['pcb']['copper_thickness_m']=40e-6
        with self.assertRaises(ValueError):validate_optimization(self.project,d)
        d['pcb']['copper_thickness_m']=35e-6;d['pcb']['layer_copper_thickness_m']=[35e-6]
        with self.assertRaises(ValueError):validate_optimization(self.project,d)

    def test_cancel_preserves_best_and_resume_charges_prior_evaluations(self):
        def cancel():
            if len(self.calls)>=2:raise InterruptedError('test cancel')
        result=self.session(cancel=cancel).run()
        self.assertEqual(result['status'],'cancelled')
        self.assertEqual(result['evaluations'],2)
        self.assertIsNotNone(result['best']);self.assertTrue(result['resume_available'])
        checkpoint=self.saved[-1]
        resumed=self.session(checkpoint=checkpoint).run()
        self.assertEqual(resumed['evaluations'],6)
        self.assertEqual(len(self.calls),6)
        self.assertEqual(sum(phase=='baseline' for _,phase,_ in self.calls),1)
        self.assertTrue(resumed['validated_final'])

    def test_resume_rejects_changed_runtime_receiver_bounds_and_checkpoint(self):
        session=self.session(cancel=lambda: (_ for _ in ()).throw(InterruptedError('stop')))
        session.run();checkpoint=self.saved[-1]
        for changed in ('runtime','receiver','budget','checkpoint'):
            d=copy.deepcopy(self.design);runtime=copy.deepcopy(self.runtime);state=copy.deepcopy(checkpoint)
            if changed=='runtime':runtime['runtime/rf_optimization.py']='b'*64
            if changed=='receiver':d['receiver']['nf_db']=2.
            if changed=='budget':d['optimization']['max_evaluations']=7
            if changed=='checkpoint':state['budget']['evaluations']=0;state['budget']['elapsed_s']=-1
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                validate_resume(self.project,d,state,runtime)

    def test_bad_refinement_does_not_claim_certified_optimization(self):
        def bad(design,phase,index):
            return fake_report(design,build_geometry(self.project,design),refined_factor=1.1)
        result=OptimizationSession(self.project,self.design,self.runtime,bad).run()
        self.assertEqual(result['status'],'completed')
        self.assertFalse(result['validated_final'])
        self.assertEqual(result['validation']['status'],'numerical_accuracy_unverified')
        self.assertEqual(result['selected_final']['phase'],'refine_best')

    def test_refinement_rank_reversal_is_explicit(self):
        row=lambda s:dict(status='accepted',snr=s,metrics=dict(snr_terminal=s,q_internal=10.,resistance_ohm=1.),design=dict(x=s))
        result=refinement_validation(row(10),row(10.01),row(10.005),row(10.004))
        self.assertTrue(result['rank_reversed'])
        self.assertFalse(result['improvement_exceeds_discretization_uncertainty'])
        self.assertEqual(result['status'],'numerical_accuracy_unverified')

    def test_budget_is_distinct_from_pattern_completion(self):
        d=copy.deepcopy(self.design);d['optimization']['max_evaluations']=20
        for p in d['optimization']['parameters']:
            p['enabled']=p['path']=='coil.turns'
            if p['enabled']:p.update(lower=1,upper=2)
        result=OptimizationSession(self.project,d,self.runtime,self.evaluate).run()
        self.assertEqual(result['termination_reason'],'local_pattern_complete')
        self.assertEqual(result['evaluations'],4)
        self.assertEqual(len(self.calls),4)

    def test_time_budget_retains_best_without_fabricating_final_validation(self):
        clock=[0.]
        def evaluate(d,phase,index):
            result=self.evaluate(d,phase,index);clock[0]=100.
            return result
        result=OptimizationSession(self.project,self.design,self.runtime,evaluate,clock=lambda:clock[0]).run()
        self.assertEqual(result['termination_reason'],'time_budget')
        self.assertFalse(result['validated_final'])
        self.assertIsNotNone(result['best'])
        self.assertEqual(result['evaluations'],1)

    def test_interrupted_refinement_consumes_budget_and_reports_evaluation_limit(self):
        def interrupted(design,phase,index):
            if phase=='refine_baseline':raise InterruptedError('native operation interrupted')
            return self.evaluate(design,phase,index)
        session=OptimizationSession(self.project,self.design,self.runtime,interrupted,
            persist=lambda state,summary:self.saved.append(copy.deepcopy(state)))
        result=session.run()
        self.assertEqual(result['evaluations'],5)
        resumed=self.session(checkpoint=self.saved[-1]).run()
        self.assertEqual(resumed['evaluations'],6)
        self.assertEqual(resumed['termination_reason'],'budget_exhausted')
        self.assertFalse(resumed['validated_final'])
        self.assertIsNotNone(resumed['best'])

    def test_timeout_before_any_accepted_baseline_is_failed_not_completed(self):
        def expired(*args):raise TimeoutError('total budget expired during baseline')
        result=OptimizationSession(self.project,self.design,self.runtime,expired).run()
        self.assertEqual(result['status'],'failed')
        self.assertIsNone(result['best']);self.assertFalse(result['validated_final'])

    def test_candidate_only_timeout_is_rejected_and_search_can_continue(self):
        def evaluate(design,phase,index):
            if index==2:raise CandidateEvaluationTimeout('candidate cap')
            return self.evaluate(design,phase,index)
        result=OptimizationSession(self.project,self.design,self.runtime,evaluate).run()
        self.assertEqual(result['status'],'completed')
        self.assertEqual(result['evaluations'],6)
        rejected=[row for row in result['history'] if row['status']=='rejected']
        self.assertEqual(rejected[0]['rejection_reason'],'candidate_timeout')
        self.assertEqual(result['termination_reason'],'budget_exhausted')

    def test_baseline_candidate_timeout_can_be_retried_on_resume(self):
        def expired(*args):raise CandidateEvaluationTimeout('candidate baseline cap')
        session=OptimizationSession(self.project,self.design,self.runtime,expired,
            persist=lambda state,summary:self.saved.append(copy.deepcopy(state)))
        with self.assertRaisesRegex(ValueError,'初期設計'):session.run()
        state=self.saved[-1]
        self.assertEqual(state['budget']['evaluations'],1)
        self.assertEqual(state['cache'],{})
        self.assertEqual(state['history'][0]['rejection_reason'],'candidate_timeout')
        resumed=self.session(checkpoint=state).run()
        self.assertEqual(resumed['status'],'completed')
        self.assertEqual(resumed['baseline']['evaluation_index'],2)
        self.assertEqual(resumed['evaluations'],6)
        self.assertTrue(resumed['validated_final'])

    def test_checkpoint_geometry_is_bounded_and_large_metadata_budget_rejected(self):
        d=copy.deepcopy(self.design);d['coil']['turns']=40;d['optimization']['max_evaluations']=50
        spec=validate_optimization(self.project,d)
        self.assertLess(spec['checkpoint_size_estimate_bytes'],MAX_CHECKPOINT_BYTES)
        session=OptimizationSession(self.project,d,self.runtime,self.evaluate)
        session.run()
        retained=[row for row in session.state['cache'].values() if 'geometry' in row]
        self.assertLessEqual(len(retained),5)
        self.assertGreater(len(session.state['cache']),len(retained))
        from magnet_gui.rf_results import encoded
        self.assertLess(len(encoded(session.state)),MAX_CHECKPOINT_BYTES)
        self.assertIn('geometry',session.state['summary']['selected_final'])
        d['optimization']['max_evaluations']=10000
        with self.assertRaisesRegex(ValueError,'16 MiB'):validate_optimization(self.project,d)


class OptimizationWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='rf-opt-contract-');self.addCleanup(self.temp.cleanup)
        self.run=Path(self.temp.name).resolve();self.project,self.design=inputs()
        for name in ('config','validation','output','runtime','source_dc'):(self.run/name).mkdir()
        write(self.run/'rf_project.json',self.project)
        write(self.run/'rf_design.json',make_record(self.design,build_geometry(self.project,self.design)))
        write(self.run/'config/rf_request.json',dict(action='optimize_device',source_directory='source_dc'))
        write(self.run/'config/rf_optimization_request.json',validate_optimization(self.project,self.design))
        (self.run/'runtime/code.py').write_text('# immutable fixture',encoding='utf8')
        write(self.run/'validation/rf_runtime_manifest.json',{'runtime/code.py':sha_file(self.run/'runtime/code.py')})
        self.manifest()

    def manifest(self):
        names=('rf_project.json','rf_design.json','config/rf_request.json','config/rf_optimization_request.json')
        write(self.run/'validation/rf_input_manifest.json',{n:sha_file(self.run/n) for n in names})

    def evaluate(self,run,progress,cancel):
        cancel()
        d=read(run/'rf_design.json',{})['design']
        progress(dict(stage='test',message='data-only fake pipeline'))
        return fake_report(d,build_geometry(self.project,d),run)

    def test_worker_seals_best_refined_and_archives_four_field_sets_without_source_mutation(self):
        before=sha_file(self.run/'rf_design.json')
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline',self.evaluate):
            self.assertEqual(run_optimization_job(self.run),0)
        report=load(self.run);summary=read(self.run/SUMMARY,{})
        self.assertEqual(report['optimization'],summary)
        self.assertEqual(report['design'],summary['selected_final']['design'])
        self.assertEqual(report['nmr']['snr_terminal_ideal_t0'],summary['selected_final']['snr'])
        self.assertEqual(set(report['optimization_storage']),{'baseline','best','baseline_refined','best_refined'})
        self.assertEqual(sha_file(self.run/'rf_design.json'),before)
        state=read(self.run/CHECKPOINT,{})
        self.assertTrue(validate_resume_files(self.run,state))
        candidate=self.run/state['cache'][state['best_key']]['directory']/'output/rf_device/native/solution.sol'
        candidate.write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError,'ハッシュ'):validate_resume_files(self.run,state)

    def test_input_tampering_is_rejected_before_pipeline(self):
        write(self.run/'rf_project.json',{})
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline') as mocked:
            self.assertEqual(run_optimization_job(self.run),1)
            mocked.assert_not_called()

    def test_baseline_timeout_returns_failure_with_no_fake_complete_report(self):
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline',side_effect=TimeoutError('baseline deadline')):
            self.assertEqual(run_optimization_job(self.run),1)
        status=read(self.run/'rf_status.json',{})
        self.assertEqual(status['status'],'failed')
        self.assertFalse(status['report_available'])
        self.assertIsNone(status['result_id'])

    def test_worker_resume_charges_host_wall_time_and_does_not_repeat_complete_candidates(self):
        calls=[]
        def first(run,progress,cancel):
            value=self.evaluate(run,progress,cancel)
            calls.append(run.name)
            if len(calls)==2:(self.run/'STOP').write_text('stop',encoding='utf8')
            return value
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline',first):
            self.assertEqual(run_optimization_job(self.run),0)
        self.assertEqual(read(self.run/'rf_status.json',{})['status'],'cancelled')
        old=self.run
        new=old/'resumed';new.mkdir()
        for name in ('config','validation','output','runtime','source_dc','resume_source'):(new/name).mkdir()
        for name in ('rf_design.json','rf_project.json','runtime/code.py','validation/rf_runtime_manifest.json','config/rf_request.json'):
            shutil.copy2(old/name,new/name)
        (new/'resume_source/validation').mkdir()
        shutil.copy2(old/CHECKPOINT,new/'resume_source'/CHECKPOINT)
        shutil.copytree(old/'optimization_work',new/'resume_source/optimization_work')
        spec=read(old/'config/rf_optimization_request.json',{})
        spec.update(resume_directory='resume_source',parent_job_id='fixture',resume_elapsed_s=5.)
        write(new/'config/rf_optimization_request.json',spec)
        self.run=new;self.manifest()
        def second(run,progress,cancel):
            calls.append(run.name)
            return self.evaluate(run,progress,cancel)
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline',second):
            self.assertEqual(run_optimization_job(new),0)
        summary=read(new/SUMMARY,{})
        self.assertTrue(summary['validated_final'])
        self.assertEqual(summary['evaluations'],6)
        self.assertEqual(len(calls),6)
        self.assertGreaterEqual(summary['elapsed_s'],5.)
        checkpoint=read(new/CHECKPOINT,{})
        self.assertEqual(checkpoint['digest'],digest({k:v for k,v in checkpoint.items() if k!='digest'}))
        self.assertTrue(validate_resume_files(new,checkpoint))

    def test_worker_can_resume_zero_evaluation_cancel_with_no_work_directory(self):
        (self.run/'STOP').write_text('stop before first evaluation',encoding='utf8')
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline') as numerical:
            self.assertEqual(run_optimization_job(self.run),0)
            numerical.assert_not_called()
        checkpoint=read(self.run/CHECKPOINT,{})
        self.assertEqual(checkpoint['budget']['evaluations'],0)
        self.assertFalse((self.run/'optimization_work').exists())
        old=self.run;new=old/'resume_empty';new.mkdir()
        for name in ('config','validation','output','runtime','source_dc','resume_source'):(new/name).mkdir()
        for name in ('rf_design.json','rf_project.json','runtime/code.py','validation/rf_runtime_manifest.json','config/rf_request.json'):
            shutil.copy2(old/name,new/name)
        (new/'resume_source/validation').mkdir()
        shutil.copy2(old/CHECKPOINT,new/'resume_source'/CHECKPOINT)
        spec=read(old/'config/rf_optimization_request.json',{})
        spec.update(resume_directory='resume_source',parent_job_id='fixture',resume_elapsed_s=1.)
        write(new/'config/rf_optimization_request.json',spec)
        self.run=new;self.manifest()
        with patch('magnet_gui.rf_device_worker.evaluate_pipeline',self.evaluate):
            self.assertEqual(run_optimization_job(new),0)
        self.assertTrue(read(new/SUMMARY,{})['validated_final'])
        self.assertEqual(read(new/SUMMARY,{})['evaluations'],6)


if __name__ == '__main__':
    unittest.main()
