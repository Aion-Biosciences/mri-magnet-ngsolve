"""NMR HTTP routing/origin tests without sockets, FEM, or numeric evaluation."""
from email.message import Message
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from magnet_gui.server import Handler


class NmrApiTests(unittest.TestCase):
    def setUp(self):
        self.result_id = 'gui_20261129_120000_abcde123'
        self.evaluation_id = 'nmr_'+'a'*64
        self.nmr = SimpleNamespace(get=Mock(return_value={'available': True}),
                                   preview=Mock(return_value={'coil': {'minimum_magnet_clearance_mm': 1.}}),
                                   evaluate=Mock(return_value={'evaluation': {'excitation': {'percent': 50.}}}),
                                   export=Mock(return_value={'id': 'bundle_'+'b'*64}))
        self.app = SimpleNamespace(nmr=self.nmr)

    def handler(self, path, data=None, headers=None, raw=None):
        payload = raw if raw is not None else json.dumps(data or {}).encode('utf-8')
        handler = Handler.__new__(Handler)
        handler.app, handler.path = self.app, path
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

    def assert_no_compute(self):
        self.nmr.preview.assert_not_called()
        self.nmr.evaluate.assert_not_called()
        self.nmr.export.assert_not_called()

    def test_get_only_reads_stored_assessment(self):
        handler = self.handler('/api/nmr/'+self.result_id)
        handler.do_GET()
        self.assertEqual(self.response(handler), (200, {'available': True}))
        self.nmr.get.assert_called_once_with(self.result_id)
        self.assert_no_compute()

    def test_post_routes_pass_settings_and_export_identifier(self):
        settings = {'accuracy': 'preview', 'coil': {'inner_diameter_mm': 24.}}
        payload = {'result_id': self.result_id, 'settings': settings, 'evaluation_id': self.evaluation_id}
        for operation, status in [('preview', 200), ('evaluate', 200), ('export', 201)]:
            with self.subTest(operation=operation):
                handler = self.handler('/api/nmr/'+operation, payload)
                handler.do_POST()
                method = getattr(self.nmr, operation)
                self.assertEqual(self.response(handler), (status, method.return_value))
                arguments = (self.result_id, settings, self.evaluation_id) if operation == 'export' else (self.result_id, settings)
                method.assert_called_once_with(*arguments)
        self.nmr.get.assert_not_called()

    def test_wrong_origin_host_and_cross_site_cannot_compute_or_read(self):
        cases = [('POST', {'Origin': 'https://foreign.invalid'}),
                 ('POST', {'Host': 'foreign.invalid:8768'}),
                 ('POST', {'Sec-Fetch-Site': 'cross-site'}),
                 ('GET', {'Origin': 'https://foreign.invalid'}),
                 ('GET', {'Host': 'foreign.invalid:8768'})]
        for method, headers in cases:
            with self.subTest(method=method, headers=headers):
                path = '/api/nmr/evaluate' if method == 'POST' else '/api/nmr/'+self.result_id
                handler = self.handler(path, {'result_id': self.result_id}, headers)
                getattr(handler, 'do_'+method)()
                self.assertEqual(self.response(handler)[0], 403)
        self.nmr.get.assert_not_called()
        self.assert_no_compute()

    def test_invalid_routes_do_not_trigger_evaluation(self):
        for method, path in [('POST', '/api/nmr'), ('POST', '/api/nmr/invalid'),
                             ('POST', '/api/nmr/evaluate/extra'), ('POST', '/api/nmr/'+self.result_id),
                             ('GET', '/api/nmr'), ('GET', '/api/nmr/'+self.result_id+'/extra')]:
            with self.subTest(method=method, path=path):
                handler = self.handler(path, {'result_id': self.result_id})
                getattr(handler, 'do_'+method)()
                self.assertEqual(self.response(handler)[0], 404)
        self.nmr.get.assert_not_called()
        self.assert_no_compute()

    def test_invalid_json_and_missing_required_keys_do_not_compute(self):
        cases = [('/api/nmr/evaluate', b'{'), ('/api/nmr/evaluate', b'[]'),
                 ('/api/nmr/evaluate', b'{}'), ('/api/nmr/evaluate', b'{"result_id": NaN}'),
                 ('/api/nmr/export', json.dumps({'result_id': self.result_id}).encode())]
        for path, raw in cases:
            with self.subTest(path=path, raw=raw):
                handler = self.handler(path, raw=raw)
                handler.do_POST()
                self.assertEqual(self.response(handler)[0], 400)
        self.assert_no_compute()

    def test_invalid_coil_settings_are_returned_as_client_error(self):
        self.nmr.preview.side_effect = ValueError('磁石からの最小隙間は1 mm以上です。')
        handler = self.handler('/api/nmr/preview', {'result_id': self.result_id, 'settings': {'coil': {'clearance_mm': .5}}})
        handler.do_POST()
        status, response = self.response(handler)
        self.assertEqual(status, 400)
        self.assertIn('1 mm', response['error'])
        self.nmr.evaluate.assert_not_called()
        self.nmr.export.assert_not_called()


if __name__ == '__main__':
    unittest.main()
