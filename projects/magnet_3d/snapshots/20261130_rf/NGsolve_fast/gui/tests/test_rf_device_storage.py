"""Stage-three provenance and archive checks; fixtures never deserialize FEM."""
import copy
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from magnet_gui.jobs import read,write
from magnet_gui.repository import Repository
from magnet_gui.result_bundle import read_record,sha_file
from magnet_gui.rf_service import RfService
from magnet_gui.rf_device_results import seal,validate,load,RESULT_PATH
from magnet_gui.rf_device_service import publish_result
from magnet_gui.rf_scenarios import apply_scenario
from test_result_bundle import make_run,hashes


class RFDeviceStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='rf-device-storage-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.dc,_,_=make_run(self.root)
        self.service=RfService(self.root,Repository(self.root));self.design=self.service.context(self.dc.name)['design']
        self.design=apply_scenario(self.design)
        self.design['coatings'].update(contact='conductive',contact_resistance_ohm=0.)
        (self.root/'tools').mkdir()
        (self.root/'tools/manage.py').write_text("from pathlib import Path\ndef prepare(name,profile):\n assert profile=='local'\n r=Path(__file__).resolve().parents[1]/'runs'/name\n for p in ('config','output','validation','logs'): (r/p).mkdir(parents=True)\n return {'run':str(r)}\n",encoding='utf-8')
        shutil.copytree(Path(__file__).resolve().parents[1]/'magnet_gui',self.root/'gui/magnet_gui',ignore=shutil.ignore_patterns('__pycache__'))

    def snapshot(self):
        with patch('magnet_gui.rf_device_service.threading.Thread') as thread:
            job=self.service.solve(self.dc.name,self.design)
            thread.return_value.start.assert_called_once()
        return self.service.jobs._run(job['id'])

    def accepted_fixture(self,run):
        relative='output/rf_device/field_preview.json';(run/relative).parent.mkdir(parents=True,exist_ok=True)
        write(run/relative,dict(test_fixture_only=True))
        files={relative:dict(bytes=(run/relative).stat().st_size,sha256=sha_file(run/relative))}
        for name in ('roi_samples.npz','plane_samples.npz','native/metadata.json','native/mesh.native.json','native/solution.sol','native/eqs_potential.sol'):
            path=run/'output/rf_device'/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b'opaque fixture; never deserialized')
            files[path.relative_to(run).as_posix()]=dict(bytes=path.stat().st_size,sha256=sha_file(path))
        record=read(run/'rf_design.json',{})
        reports=[]
        for frequency in (0.75e6, 1e6, 1.25e6):
            reports.append(dict(accepted=True,frequency_hz=frequency,impedance_ohm=dict(real=1.,imag=frequency*1e-6),
                true_relative_residual=1e-12,power_balance_relative=1e-10,
                field_normalization='1 A rms terminal current',
                dielectric=dict(accepted=True,frequency_hz=frequency,relative_residual=1e-12,
                    power_balance_relative=1e-12,floating_charge_balance_relative=1e-12,
                    quadrature_refinement_relative=1e-8)))
        value=seal(dict(created_at='2026-11-29T12:00:00+00:00',source_dc=record['source_dc'],
            design=record['design'],design_id=record['id'],em=reports[1],
            frequency_reports=reports,frequency_solutions=len(reports),
            circuit=dict(target_frequency_hz=1e6,samples=dict(
                frequencies_hz=[row['frequency_hz'] for row in reports],
                winding_impedance_ohm=[[row['impedance_ohm']['real'],row['impedance_ohm']['imag']] for row in reports])),
            verification=dict(measurement='not_verified'),
            files=files))
        write(run/RESULT_PATH,value)
        return value

    def test_explicit_scenario_is_recorded_and_original_unchanged(self):
        initial=self.service.context(self.dc.name)['design'];before=copy.deepcopy(initial)
        value=apply_scenario(initial)
        self.assertEqual(initial,before)
        self.assertFalse(initial['numerics']['allow_assumed_materials'])
        self.assertTrue(value['numerics']['allow_assumed_materials'])
        self.assertEqual(value['materials']['SS400']['status'],'assumed')
        self.assertEqual(value['materials']['SS400']['magnetic_loss_model'],'intrinsic')
        self.assertIsNone(value['materials']['SS400']['uncertainty']['mu_r_real'])

    def test_job_copies_verified_source_and_snapshots_cpu_single_thread(self):
        before=hashes(self.dc);run=self.snapshot();job=read(run/'rf_job.json',{})
        self.assertEqual(job['action'],'solve_device');self.assertEqual(job['threads'],1)
        self.assertEqual(job['backend'],'cpu');self.assertEqual(hashes(self.dc),before)
        manifest=read(run/'validation/rf_input_manifest.json',{})
        self.assertIn('source_dc/output/field_state/potential.sol',manifest)
        self.assertTrue(all(sha_file(run/name)==value for name,value in manifest.items()))
        state=self.service.jobs.get(run.name)
        self.assertIsNone(state.get('new_FEM_solves'))
        self.assertNotEqual(state['numerical_progress'].get('status'),'not_run')

    def test_self_contained_result_roundtrip_and_changed_native_rejected(self):
        before=hashes(self.dc);run=self.snapshot();value=self.accepted_fixture(run)
        archive=publish_result(self.service,run)
        self.assertEqual(publish_result(self.service,run),archive)
        path=self.service.repository.bundles.find(archive['id'])
        record=read_record(path)
        self.assertEqual(record['rf_simulation']['id'],value['id'])
        mounted=self.service.repository.bundles.mount(archive['id'])
        self.assertEqual(load(mounted),value)
        self.assertEqual(hashes(self.dc),before)
        (run/'output/rf_device/field_preview.json').write_text('changed',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'ハッシュ'):
            load(run)

    def test_failed_fields_wrong_source_and_path_escape_are_rejected(self):
        run=self.snapshot();value=self.accepted_fixture(run)
        bad=copy.deepcopy(value);bad['em']['accepted']=False
        with self.assertRaises(ValueError):seal(bad)
        source=copy.deepcopy(value['source_dc']);source['geometry_sha256']='a'*64
        with self.assertRaisesRegex(ValueError,'別の静磁場'):validate(value,source)
        bad=copy.deepcopy(value);bad['files']={'output/rf_device/../../reference/test':next(iter(value['files'].values()))}
        with self.assertRaises(ValueError):seal(bad)

    def test_gpu_device_request_fails_before_job_creation(self):
        design=copy.deepcopy(self.design);design['numerics']['backend']='gpu'
        with self.assertRaisesRegex(ValueError,'CPU'):self.service.solve(self.dc.name,design)
        self.assertFalse((self.root/'gui/solver.active').exists())

    def test_resealed_unconverged_or_mismatched_sweep_is_rejected(self):
        run=self.snapshot();value=self.accepted_fixture(run)
        mutations=[
            lambda bad:bad['em']['dielectric'].update(quadrature_refinement_relative=2e-5),
            lambda bad:bad['frequency_reports'][0].update(accepted=False),
            lambda bad:bad['frequency_reports'][2]['dielectric'].update(quadrature_refinement_relative=2e-5),
            lambda bad:bad['frequency_reports'][0].update(impedance_ohm=[-1.,1.]),
            lambda bad:bad['frequency_reports'][0].update(frequency_hz=True),
            lambda bad:bad['frequency_reports'][0]['dielectric'].update(frequency_hz=123.),
            lambda bad:bad['circuit']['samples']['winding_impedance_ohm'].__setitem__(0,[9.,9.]),
            lambda bad:bad['circuit'].update(target_frequency_hz=0.75e6),
            lambda bad:bad.update(frequency_solutions=2),
            lambda bad:bad['frequency_reports'].__setitem__(0,copy.deepcopy(bad['frequency_reports'][1])),
        ]
        for index,mutate in enumerate(mutations):
            with self.subTest(index=index):
                bad=copy.deepcopy(value);mutate(bad)
                with self.assertRaises(ValueError):seal(bad)

    def test_catalog_preserves_original_and_effective_postprocessing_provenance(self):
        run=self.snapshot();value=self.accepted_fixture(run)
        original={'gui/magnet_gui/rf_device_solver.py':'a'*64,'gui/magnet_gui/rf_nmr.py':'b'*64}
        effective={**original,'gui/magnet_gui/rf_nmr.py':'c'*64,'validation/reprocess_driver.py':'d'*64}
        value.update(runtime_manifest=original,postprocessing_runtime_manifest=effective,
                     field_origin=dict(field_runtime_manifest=original),evaluation_kind='postprocess_saved_fields')
        value=seal(value);write(run/RESULT_PATH,value)
        write(run/'rf_status.json',dict(status='completed'))
        rows=self.service.device_results(self.dc.name)['results']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['runtime_manifest'],original)
        self.assertEqual(rows[0]['postprocessing_runtime_manifest'],effective)
        self.assertEqual(rows[0]['field_origin']['field_runtime_manifest'],original)
        self.assertEqual(rows[0]['evaluation_kind'],'postprocess_saved_fields')


if __name__=='__main__':unittest.main()
