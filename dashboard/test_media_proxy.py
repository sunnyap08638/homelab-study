import json
import unittest
from http.client import HTTPConnection
from unittest.mock import patch
import test_server as fixtures

class MediaProxyTests(unittest.TestCase):
    setUp=fixtures.AccessTests.setUp
    request=fixtures.AccessTests.request

    def binary(self,origin=None,auth=True):
        c=HTTPConnection('127.0.0.1',self.port,timeout=2)
        h={'Host':self.local,'Origin':origin or 'http://'+self.local,'Content-Type':'application/octet-stream'}
        if auth:h['Authorization']=self.server.authorization.decode()
        try:
            c.request('POST','/api/clio/media/files/'+'a'*32+'/chunks/0',b'video bytes',h)
            r=c.getresponse();return r.status,r.read()
        finally:c.close()

    def test_binary_upload_requires_auth_and_exact_origin(self):
        self.assertEqual(self.binary(auth=False)[0],401)
        self.assertEqual(self.binary(origin='https://other.example')[0],403)
        self.server.dashboard=object()
        with patch('server.urlopen') as call:
            r=call.return_value.__enter__.return_value;r.status=200;r.read.return_value=b'{"received":11}'
            self.assertEqual(self.binary()[0],200)
            req=call.call_args.args[0]
            self.assertEqual(req.full_url,'http://127.0.0.1:8765/api/media/files/'+'a'*32+'/chunks/0')
            self.assertEqual(req.data,b'video bytes')
            self.assertEqual(req.get_header('Content-type'),'application/octet-stream')

    def test_json_routes_stay_fixed_and_protected(self):
        self.assertEqual(self.request('/api/clio/media',auth=False)[0],401)
        self.assertEqual(self.request('/api/clio/media/files',body='{}',origin='https://other.example')[0],403)
        self.server.dashboard=object()
        with patch('server.urlopen') as call:
            r=call.return_value.__enter__.return_value;r.status=202;r.read.return_value=b'{"job_ids":[]}'
            self.assertEqual(self.request('/api/clio/media/jobs',body='{}',origin='http://'+self.local)[0],202)
            self.assertEqual(call.call_args.args[0].full_url,'http://127.0.0.1:8765/api/media/jobs')
        self.assertEqual(self.request('/api/clio/media?target=elsewhere')[0],404)

if __name__=='__main__':unittest.main()
