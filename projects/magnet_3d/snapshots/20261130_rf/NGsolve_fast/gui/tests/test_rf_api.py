"""RF HTTP boundaries: source identity, explicit preparation, and local writes."""
from email.message import Message
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from magnet_gui.server import Handler


class RfApiTests(unittest.TestCase):
    def setUp(self):
        self.source = 'gui_20261129_132523_f5bd074e'
        self.design_id = 'rf_design_' + 'a'*64
        self.job_id = 'rf_20261129_150000_1234abcd'
        self.design = {'format': 'test-contract-only'}
        self.jobs = SimpleNamespace(**{name: Mock(return_value={'operation': name})
                                      for name in ('prepare', 'list', 'get', 'cancel', 'start_validation')})
        self.rf = SimpleNamespace(jobs=self.jobs, **{
            name: Mock(return_value={'operation': name})
            for name in ('context', 'load', 'preview', 'save', 'export', 'import_design', 'validation_catalog', 'validation_report',
                         'solve','device_results','device_report','device_field','material_scenario')})

    def test_device_solve_and_result_routes_are_explicit(self):
        handler=self.handler('/api/rf/solve',dict(result_id=self.source,design=self.design))
        handler.do_POST()
        self.assertEqual(self.response(handler)[0],202)
        self.rf.solve.assert_called_once_with(self.source,self.design)
        self.jobs.prepare.assert_not_called()
        for path,method,args in [('/api/rf/results?result_id='+self.source,self.rf.device_results,(self.source,)),
                                 ('/api/rf/result?id='+self.job_id,self.rf.device_report,(self.job_id,)),
                                 ('/api/rf/field?id='+self.job_id,self.rf.device_field,(self.job_id,))]:
            handler=self.handler(path);handler.do_GET()
            self.assertEqual(self.response(handler)[0],200);method.assert_called_once_with(*args)

    def test_validation_routes_are_distinct_from_user_coil_execution(self):
        handler=self.handler('/api/rf/validation/jobs', {'suite':'smoke','result_id':self.source})
        handler.do_POST()
        self.assertEqual(self.response(handler)[0], 202)
        self.jobs.start_validation.assert_called_once_with(self.source, 'smoke')
        self.jobs.prepare.assert_not_called()
        handler=self.handler('/api/rf/validation')
        handler.do_GET()
        self.assertEqual(self.response(handler)[0], 200)
        self.rf.validation_catalog.assert_called_once_with()
        handler=self.handler('/api/rf/validation/report?id='+self.job_id)
        handler.do_GET()
        self.assertEqual(self.response(handler)[0], 200)
        self.rf.validation_report.assert_called_once_with(self.job_id)

    def handler(self, path, data=None, headers=None, raw=None):
        payload = raw if raw is not None else json.dumps(data or {}).encode()
        handler = Handler.__new__(Handler)
        handler.app = SimpleNamespace(rf=self.rf)
        handler.path = path
        handler.server = SimpleNamespace(server_port=8768)
        handler.headers = Message()
        for key, value in {'Host': '127.0.0.1:8768', 'Origin': 'http://127.0.0.1:8768',
                           'Content-Type': 'application/json', 'Content-Length': str(len(payload)),
                           **(headers or {})}.items():
            handler.headers[key] = value
        handler.rfile, handler.wfile = io.BytesIO(payload), io.BytesIO()
        handler.connection = SimpleNamespace(gettimeout=Mock(return_value=None), settimeout=Mock())
        handler.send_response, handler.send_header, handler.end_headers = Mock(), Mock(), Mock()
        return handler

    def response(self, handler):
        return handler.send_response.call_args.args[0], json.loads(handler.wfile.getvalue())

    def test_read_routes_preserve_explicit_source_and_design(self):
        requests = [('/api/rf/context?result_id='+self.source, self.rf.context, (self.source,)),
                    ('/api/rf/design?result_id='+self.source+'&id='+self.design_id,
                     self.rf.load, (self.source, self.design_id)),
                    ('/api/rf/jobs?result_id='+self.source, self.jobs.list, (self.source,)),
                    ('/api/rf/jobs/'+self.job_id, self.jobs.get, (self.job_id,))]
        for path, method, arguments in requests:
            with self.subTest(path=path):
                handler = self.handler(path)
                handler.do_GET()
                self.assertEqual(self.response(handler), (200, method.return_value))
                method.assert_called_once_with(*arguments)
        self.jobs.prepare.assert_not_called()
        self.rf.save.assert_not_called()

    def test_duplicate_or_missing_identity_is_not_silently_resolved(self):
        for path in ('/api/rf/context', '/api/rf/context?result_id=',
                     '/api/rf/context?result_id=a&result_id=b',
                     '/api/rf/design?result_id='+self.source,
                     '/api/rf/jobs?result_id=a&result_id=b'):
            with self.subTest(path=path):
                handler = self.handler(path)
                handler.do_GET()
                self.assertEqual(self.response(handler)[0], 400)
        self.rf.context.assert_not_called()
        self.rf.load.assert_not_called()
        self.jobs.list.assert_not_called()

    def test_write_routes_use_data_only_and_prepare_without_solving(self):
        record = {'format': 'test-portable-record'}
        requests = [('/api/rf/preview', {'result_id': self.source, 'design': self.design},
                     self.rf.preview, (self.source, self.design), 200),
                    ('/api/rf/designs', {'result_id': self.source, 'design': self.design},
                     self.rf.save, (self.source, self.design), 201),
                    ('/api/rf/import', {'result_id': self.source, 'record': record},
                     self.rf.import_design, (self.source, record), 201),
                    ('/api/rf/export', {'result_id': self.source, 'design_id': self.design_id},
                     self.rf.export, (self.source, self.design_id), 201),
                    ('/api/rf/jobs', {'result_id': self.source, 'design': self.design, 'mode': 'rf_optimize'},
                     self.jobs.prepare, (self.source, self.design, 'rf_optimize'), 202),
                    ('/api/rf/jobs/cancel', {'id': self.job_id}, self.jobs.cancel, (self.job_id,), 200)]
        for path, payload, method, arguments, status in requests:
            with self.subTest(path=path):
                handler = self.handler(path, payload)
                handler.do_POST()
                self.assertEqual(self.response(handler), (status, method.return_value))
                method.assert_called_once_with(*arguments)

    def test_solve_request_cannot_be_disguised_as_preparation(self):
        handler = self.handler('/api/rf/jobs', {'result_id': self.source, 'design': self.design, 'execute': True})
        handler.do_POST()
        self.assertEqual(self.response(handler)[0], 400)
        self.jobs.prepare.assert_not_called()

    def test_cross_origin_never_reads_or_writes_rf_conditions(self):
        for method, path in [('GET', '/api/rf/context?result_id='+self.source),
                             ('POST', '/api/rf/jobs'), ('POST', '/api/rf/designs')]:
            for headers in ({'Origin': 'https://foreign.invalid'}, {'Host': 'foreign.invalid:8768'}):
                handler = self.handler(path, {'result_id': self.source, 'design': self.design}, headers)
                getattr(handler, 'do_'+method)()
                self.assertEqual(self.response(handler)[0], 403)
        self.rf.context.assert_not_called()
        self.rf.save.assert_not_called()
        self.jobs.prepare.assert_not_called()

    def test_bad_json_missing_keys_and_unknown_routes_cannot_prepare(self):
        for raw in (b'{', b'[]', b'{}', b'{"result_id": NaN}', b'{"result_id": "a"}'):
            handler = self.handler('/api/rf/jobs', raw=raw)
            handler.do_POST()
            self.assertEqual(self.response(handler)[0], 400)
        for method, path in [('GET', '/api/rf/context/extra'), ('POST', '/api/rf/solve/extra'),
                             ('POST', '/api/rf/jobs/extra'), ('GET', '/api/rf/jobs/id/extra')]:
            handler = self.handler(path)
            getattr(handler, 'do_'+method)()
            self.assertEqual(self.response(handler)[0], 404)
        self.jobs.prepare.assert_not_called()


if __name__ == '__main__':
    unittest.main()
