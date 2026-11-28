from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from http.client import HTTPConnection
import unittest
import test_server
import server
from server import hestia_destination

class HestiaLauncherTests(test_server.AccessTests):
    def request_with_headers(self,path,auth=True):
        conn=HTTPConnection('127.0.0.1',self.port,timeout=2)
        try:
            headers={'Host':self.local}
            if auth:headers['Authorization']=self.server.authorization.decode()
            conn.request('GET',path,headers=headers)
            r=conn.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:conn.close()
    def test_personal_launcher_preserves_mount_auth_and_does_not_proxy_credentials(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'access-url.txt';path.write_text('https://family-portal.example/\n')
            with patch('server.HESTIA_URL_FILE',path):
                status,headers,body=self.request_with_headers('/hestia',auth=False)
                self.assertEqual(status,401);self.assertNotIn('Location',headers)
                status,headers,body=self.request_with_headers('/hestia')
                self.assertEqual(status,303);self.assertEqual(headers['Location'],'https://family-portal.example/personal/olympus/')
                self.assertEqual(headers['Cache-Control'],'no-store');self.assertEqual(headers['Referrer-Policy'],'no-referrer')
                self.assertEqual(body,b'');self.assertNotIn('Authorization',headers)
                self.assertEqual(self.request('/hestia?next=https://elsewhere.example')[0],404)
                self.assertEqual(self.request('/hestia',host=self.server.https_host,forwarded=True,funnel=True)[0],400)
                path.write_text('https://new-family-portal.example/\n')
                self.assertEqual(self.request_with_headers('/hestia')[1]['Location'],'https://new-family-portal.example/personal/olympus/')
    def test_unconfigured_or_unsafe_portal_fails_closed(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'access-url.txt'
            with patch('server.HESTIA_URL_FILE',path):
                self.assertEqual(self.request('/hestia')[0],503)
                for value in ['javascript:alert(1)','http://portal.example/','https://name:password@portal.example/','https://portal.example/?token=secret','https://portal.example/\r\nHeader: secret']:
                    path.write_text(value)
                    with self.subTest(value=value):self.assertEqual(self.request('/hestia')[0],503)

if __name__=='__main__':unittest.main()
