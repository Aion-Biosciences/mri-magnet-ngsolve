"""Handler contract checks without listening on a socket or starting a solver."""
import copy
from email.message import Message
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from urllib.parse import quote
import zipfile

from magnet_gui.server import App,Handler
from magnet_gui.result_bundle import BundleStore,MAX_BYTES


class SizedReads(io.BytesIO):
    def __init__(self,data):
        super().__init__(data)
        self.read_sizes=[]

    def read(self,size=-1):
        self.read_sizes.append(size)
        return super().read(size)


class ResultApiTests(unittest.TestCase):
    def setUp(self):
        self.bundle_id='bundle_'+'a'*64
        self.bundle_store=SimpleNamespace(import_file=Mock(),project=Mock(),find=Mock(),derived=Mock())
        self.archive=SimpleNamespace(ensure=Mock(),status=Mock())
        self.app=SimpleNamespace(repository=SimpleNamespace(bundles=self.bundle_store,results=Mock()),
            jobs=SimpleNamespace(result_archive=self.archive,_run=Mock(return_value=Path('managed-run'))))

    def handler(self,path,payload=b'',content_type='application/octet-stream',extra_headers=None):
        handler=Handler.__new__(Handler)
        handler.app=self.app
        handler.path=path
        handler.server=SimpleNamespace(server_port=8768)
        handler.headers=Message()
        for name,value in {'Host':'127.0.0.1:8768','Content-Type':content_type,'Content-Length':str(len(payload)),
                           **(extra_headers or {})}.items():
            handler.headers[name]=value
        handler.rfile=SizedReads(payload)
        handler.wfile=io.BytesIO()
        handler.connection=SimpleNamespace(gettimeout=Mock(return_value=None),settimeout=Mock())
        handler.send_response=Mock()
        handler.send_header=Mock()
        handler.end_headers=Mock()
        return handler

    @staticmethod
    def response(handler):
        return handler.send_response.call_args.args[0],json.loads(handler.wfile.getvalue())

    def test_binary_import_is_streamed_and_temp_file_is_removed(self):
        payload=b'zip-content'*(200_000)
        locations=[]
        def importing(path):
            locations.append(path)
            self.assertEqual(path.read_bytes(),payload)
            return {'id':self.bundle_id}
        self.bundle_store.import_file.side_effect=importing
        self.bundle_store.project.return_value={'name':'saved result'}
        handler=self.handler('/api/bundles/import',payload)
        handler._body=Mock(side_effect=AssertionError('Binary uploads must bypass JSON body parser'))
        handler.do_POST()
        status,result=self.response(handler)
        self.assertEqual(status,201)
        self.assertEqual(result,{'id':self.bundle_id,'project':{'name':'saved result'}})
        self.assertGreater(len(handler.rfile.read_sizes),1)
        self.assertLessEqual(max(handler.rfile.read_sizes),1024*1024)
        self.assertFalse(locations[0].exists())
        self.bundle_store.project.assert_called_once_with(self.bundle_id)
        self.assertIsNone(handler.connection.settimeout.call_args.args[0])

    def test_wrong_origin_cannot_import_bundle(self):
        handler=self.handler('/api/bundles/import',b'zip',extra_headers={'Origin':'https://untrusted.invalid'})
        handler.do_POST()
        self.assertEqual(self.response(handler)[0],403)
        self.bundle_store.import_file.assert_not_called()

    def test_size_mime_chunked_and_truncated_uploads_are_rejected(self):
        cases=[({'Content-Length':str(MAX_BYTES+1)},'application/octet-stream',b''),
               ({'Content-Length':'0'},'application/octet-stream',b''),
               ({'Content-Length':'3'},'application/json',b'zip'),
               ({'Transfer-Encoding':'chunked'},'application/octet-stream',b'zip'),
               ({'Content-Length':'4'},'application/octet-stream',b'zip')]
        for headers,mime,payload in cases:
            with self.subTest(headers=headers,mime=mime):
                handler=self.handler('/api/bundles/import',payload,mime,headers)
                handler.do_POST()
                self.assertEqual(self.response(handler)[0],400)
        self.bundle_store.import_file.assert_not_called()

    def test_invalid_zip_returns_user_error_and_removes_upload(self):
        locations=[]
        def invalid(path):
            locations.append(path)
            raise zipfile.BadZipFile('invalid archive')
        self.bundle_store.import_file.side_effect=invalid
        handler=self.handler('/api/bundles/import',b'not-a-zip')
        handler.do_POST()
        self.assertEqual(self.response(handler)[0],400)
        self.assertFalse(locations[0].exists())

    def test_download_routes_share_store_and_preserve_attachment_filename(self):
        with tempfile.TemporaryDirectory() as temporary:
            file=Path(temporary)/'磁石条件.magnetresult'
            file.write_bytes(b'portable-result')
            self.bundle_store.find.return_value=file
            self.archive.ensure.return_value={'id':self.bundle_id}
            paths=['/api/projects/'+self.bundle_id+'/download',
                   '/api/results/'+self.bundle_id+'/download',
                   '/api/results/gui_20261129_120000_12345678/download']
            for path in paths:
                with self.subTest(path=path):
                    handler=self.handler(path)
                    handler.do_GET()
                    self.assertEqual(handler.send_response.call_args.args[0],200)
                    self.assertEqual(handler.wfile.getvalue(),b'portable-result')
                    headers=dict(call.args for call in handler.send_header.call_args_list)
                    self.assertIn("filename*=UTF-8''"+quote(file.name,safe=''),headers['Content-Disposition'])
                    self.assertEqual(headers['Content-Length'],str(file.stat().st_size))
                    self.bundle_store.find.assert_called_with(self.bundle_id)
            self.archive.ensure.assert_called_once_with(Path('managed-run'),force=True)

    def test_unavailable_result_download_is_explicit_client_error(self):
        self.archive.ensure.return_value=None
        handler=self.handler('/api/results/gui_20261129_120000_12345678/download')
        handler.do_GET()
        self.assertEqual(self.response(handler)[0],400)
        self.bundle_store.find.assert_not_called()

    def test_bundle_results_use_repository_saved_record_without_archiving_again(self):
        self.app.repository.results.return_value={'saved_result':{'id':self.bundle_id},'metrics':{}}
        handler=self.handler('/api/results/'+self.bundle_id)
        handler.do_GET()
        self.assertEqual(self.response(handler),(200,self.app.repository.results.return_value))
        self.archive.status.assert_not_called()

    def test_fresh_gui_result_exposes_saved_derived_quantities(self):
        self.app.repository.results.return_value={'metrics':{'mean_mT':50.}}
        self.archive.status.return_value={'saved_result':{'id':self.bundle_id}}
        self.bundle_store.derived.return_value={'new_FEM_solves':0,'roi_samples':{'status':'available'}}
        handler=self.handler('/api/results/gui_20261129_120000_12345678')
        handler.do_GET()
        status,result=self.response(handler)
        self.assertEqual(status,200)
        self.assertEqual(result['derived_quantities'],self.bundle_store.derived.return_value)
        self.bundle_store.derived.assert_called_once_with(self.bundle_id)

    def test_derived_summary_does_not_mount_native_fields_and_checks_its_hash(self):
        from test_result_bundle import make_run,rewrite_zip
        from magnet_gui.result_archive import ResultArchive
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            run,_,_=make_run(root)
            metadata=ResultArchive(root).ensure(run,force=True)
            store=BundleStore(root)
            with patch.object(store,'mount',side_effect=AssertionError('Must not extract native fields')):
                summary=store.derived(metadata['id'])
            self.assertEqual(summary['new_FEM_solves'],0)
            self.assertEqual(summary['roi_samples']['status'],'available')
            self.assertFalse(store.cache.exists())
            source=store.find(metadata['id'])
            with zipfile.ZipFile(source) as bundle:
                original=bundle.read('output/derived_quantities.json')
            damaged=root/'damaged.magnetresult'
            rewrite_zip(source,damaged,replace={'output/derived_quantities.json':b'X'+original[1:]})
            with patch.object(store,'find',return_value=damaged),self.assertRaisesRegex(ValueError,'ハッシュ'):
                store.derived(metadata['id'])

    def test_derived_summary_limit_is_checked_before_opening_payload(self):
        store=BundleStore(Path('unused-root'))
        oversized={'files':{'output/derived_quantities.json':{'bytes':16*1024**2+1}}}
        with patch.object(store,'find',return_value=Path('unused.magnetresult')),\
                patch('magnet_gui.result_bundle.read_record',return_value=oversized),\
                patch('magnet_gui.result_bundle.zipfile.ZipFile',side_effect=AssertionError('Payload must not be opened')):
            with self.assertRaisesRegex(ValueError,'容量'):
                store.derived(self.bundle_id)

    def test_condition_name_is_derived_without_mutating_original_label(self):
        source={'name':'old name','metadata':{'original_label':'first label'},'bodies':[]}
        original=copy.deepcopy(source)
        identity={'title':'measured conditions','filename_slug':'M8_A4'}
        with patch('magnet_gui.server.validate_project',return_value=[]) as validate,\
                patch('magnet_gui.condition_identity.describe_condition',return_value=identity) as describe:
            handler=self.handler('/api/condition-name',json.dumps({'project':source}).encode(),'application/json')
            handler.do_POST()
            status,result=self.response(handler)
            self.assertEqual(status,200)
            self.assertEqual(result['project']['name'],'measured conditions')
            self.assertEqual(result['project']['metadata']['original_label'],'first label')
            self.assertEqual(result['filename'],'M8_A4.json')
            self.assertEqual(source,original)
            validate.assert_called_once_with(source)
            describe.assert_called_once_with(source)
        with patch('magnet_gui.server.validate_project',return_value=['invalid condition']):
            handler=self.handler('/api/condition-name',b'{"project":{}}','application/json')
            handler.do_POST()
            self.assertEqual(self.response(handler)[0],422)

    def test_app_passes_same_project_directory_and_root_to_both_stores(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary).resolve()
            directory=root/'library'
            with patch('magnet_gui.server.ProjectStore') as projects,\
                    patch('magnet_gui.server.Repository') as repository,\
                    patch('magnet_gui.jobs.JobManager'):
                projects.return_value.directory=directory
                App(root,directory)
                projects.assert_called_once_with(directory,root=root)
                repository.assert_called_once_with(root,project_directory=directory)


if __name__=='__main__':
    unittest.main()
