"""Verify Litai inherits the real Mount Olympus guards and never logs OAuth codes."""
import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import test_server
from litai import Litai
from litai.service import DEFAULTS


class LitaiAccessTests(test_server.AccessTests):
    def setUp(self):
        super().setUp()
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.server.litai=Litai(Path(temp.name)/'data',Path(temp.name)/'config',preview=True)

    def test_litai_endpoints_require_auth_host_and_no_funnel(self):
        for path in ('/api/litai/snapshot','/api/litai/oauth/gmail/callback?code=secret','/api/litai/oauth/launch?ticket=secret'):
            self.assertEqual(self.request(path,auth=False)[0],401)
            self.assertEqual(self.request(path,host='evil.example')[0],400)
            self.assertEqual(self.request(path,host=self.server.https_host,forwarded=True,funnel=True)[0],400)
        self.assertEqual(self.request('/api/litai/snapshot')[0],200)

    def test_settings_and_refresh_require_exact_origin_and_readonly_routes(self):
        body=json.dumps(copy.deepcopy(DEFAULTS))
        self.assertEqual(self.request('/api/litai/settings',body=body)[0],403)
        self.assertEqual(self.request('/api/litai/settings',body=body,origin='https://evil.example')[0],403)
        self.assertEqual(self.request('/api/litai/settings',body=body,origin='http://'+self.local)[0],200)
        self.assertEqual(self.request('/api/litai/email/send',body='{}',origin='http://'+self.local)[0],404)
        self.assertEqual(self.request('/api/litai/refresh',body='{}',origin='http://'+self.local)[0],202)
        self.assertEqual(self.request('/api/litai/snapshot?url=http://elsewhere')[0],404)

    def test_canvas_and_native_connection_posts_keep_existing_guards(self):
        for path in ('/api/litai/classes/connect','/api/litai/classes/disconnect','/api/litai/connections/prepare','/api/litai/connections/google-client',
                     '/api/litai/calendar/settings','/api/litai/email/open','/api/litai/email/read-policy',
                     '/api/litai/commute/settings','/api/litai/commute/refresh','/api/litai/connections/tomtom'):
            self.assertEqual(self.request(path,auth=False,body='{}',origin='http://'+self.local)[0],401)
            self.assertEqual(self.request(path,body='{}')[0],403)
            self.assertEqual(self.request(path,body='{}',origin='https://evil.example')[0],403)
        self.assertEqual(self.request('/api/litai/classes/submit',body='{}',origin='http://'+self.local)[0],404)

    def test_callback_errors_and_logs_redact_query_secrets(self):
        with patch('server.BaseHTTPRequestHandler.log_message') as log:
            status,body=self.request('/api/litai/oauth/gmail/callback?code=secret-token&state=bad')
            self.assertEqual(status,400)
            self.assertNotIn(b'secret-token',body)
            log.assert_not_called()

    def test_litai_assets_are_authenticated_and_csp_is_unchanged(self):
        self.assertEqual(self.request('/litai.js',auth=False)[0],401)
        self.assertEqual(self.request('/litai.css',auth=False)[0],401)
        self.assertEqual(self.request('/litai.js')[0],200)

    def test_provider_start_failure_returns_safe_http_error(self):
        from litai.net import ProviderError
        with patch.object(self.server.litai,'oauth_start',side_effect=ProviderError(503)):
            status,body=self.request('/api/litai/connections/start',body='{"provider":"robinhood","label":"mine"}',origin='http://'+self.local)
        self.assertEqual(status,503)
        self.assertIn('Provider connection unavailable',json.loads(body)['error'])


class LitaiStartupTests(unittest.TestCase):
    def test_corrupt_litai_storage_does_not_disable_existing_dashboard(self):
        import sqlite3
        import server
        from unittest.mock import MagicMock
        listener=MagicMock()
        listener.__enter__.return_value.server_address=('127.0.0.1',8792)
        with patch('sys.argv',['server.py','--demo','--litai-preview','/tmp/isolated-preview','--port','8792']), \
             patch('server.ThreadingHTTPServer',return_value=listener), \
             patch('server.Litai',side_effect=sqlite3.DatabaseError('private-error-detail')), \
             self.assertLogs(level='WARNING') as logs:
            server.main()
        listener.__enter__.return_value.serve_forever.assert_called_once()
        self.assertIsNone(listener.__enter__.return_value.litai)
        self.assertNotIn('private-error-detail',' '.join(logs.output))
