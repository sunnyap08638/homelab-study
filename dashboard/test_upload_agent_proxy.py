import json,unittest
from unittest.mock import patch
import test_server as fixtures

class AgentProxyTests(unittest.TestCase):
    setUp=fixtures.AccessTests.setUp
    request=fixtures.AccessTests.request

    def test_agent_assets_and_api_require_login_and_fixed_routes(self):
        for path in ('/clio/upload-agent','/clio/upload-agent/static/upload_agent.js','/api/clio/upload-agent'):
            self.assertEqual(self.request(path,auth=False)[0],401)
        self.server.dashboard=object()
        with patch('server.urlopen') as call:
            reply=call.return_value.__enter__.return_value
            reply.status=200
            reply.read.return_value=b'<html>Agent</html>'
            self.assertEqual(self.request('/clio/upload-agent')[0],200)
            self.assertEqual(call.call_args.args[0].full_url,'http://127.0.0.1:8765/upload-agent?embedded=1')
            self.assertEqual(call.call_args.kwargs['timeout'],30)
        self.assertEqual(self.request('/clio/upload-agent/static/../../secret')[0],404)
        self.assertEqual(self.request('/api/clio/upload-agent?target=elsewhere')[0],404)

    def test_agent_updates_retain_exact_origin_checks(self):
        self.assertEqual(self.request('/api/clio/upload-agent',body='{}',origin='https://unrelated.example')[0],403)
        self.server.dashboard=object()
        with patch('server.urlopen') as call:
            reply=call.return_value.__enter__.return_value
            reply.status=200
            reply.read.return_value=b'{"settings":{"paused":true,"channels":{}}}'
            payload={'paused':True,'channels':{}}
            status,body=self.request('/api/clio/upload-agent',body=json.dumps(payload),origin='http://'+self.local)
            self.assertEqual(status,200)
            request=call.call_args.args[0]
            self.assertEqual(request.full_url,'http://127.0.0.1:8765/api/upload-agent')
            self.assertEqual(json.loads(request.data),payload)
            self.assertEqual(call.call_args.kwargs['timeout'],5)

    def test_read_only_snapshot_can_finish_during_capture_load(self):
        self.server.dashboard=object()
        with patch('server.urlopen') as call:
            reply=call.return_value.__enter__.return_value
            reply.status=200
            reply.read.return_value=b'{"settings":{"paused":false,"channels":{}}}'
            self.assertEqual(self.request('/api/clio/upload-agent')[0],200)
            self.assertIsNone(call.call_args.args[0].data)
            self.assertEqual(call.call_args.kwargs['timeout'],60)

if __name__=='__main__': unittest.main()
