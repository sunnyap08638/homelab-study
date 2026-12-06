from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from public import byte_range, server
from store import Store
from manager import library_source


class SharingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root / 'shares.sqlite')
        self.share, self.token = self.store.create('A movie', hours=48)
        self.other, self.other_token = self.store.create('Another movie', hours=48)
        self.store.update(self.share, status='ready')
        self.store.update(self.other, status='ready')
        (self.root / (self.share + '.mp4')).write_bytes(b'0123456789')
        (self.root / (self.other + '.mp4')).write_bytes(b'private other movie')
        self.server = server(('127.0.0.1', 0), self.root/'shares.sqlite', self.root, 'https://movies.example')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def request(self, method, path, body=None, headers=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=5)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        result = (response.status, dict(response.headers), response.read())
        connection.close()
        return result

    def open(self, token=None):
        return self.request('POST', '/api/open', json.dumps({'token': token or self.token}),
                            {'Origin': 'https://movies.example', 'Content-Type': 'application/json'})

    def cookie(self):
        status, headers, _ = self.open()
        self.assertEqual(status, 200)
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('Secure', headers['Set-Cookie'])
        return headers['Set-Cookie'].split(';')[0]

    def test_player_does_not_list_library_or_expose_admin(self):
        for path in ('/', '/api/shares', '/Items', '/web/', '/movie-shares/', '/watch/../../store.py', '/registry/shares.sqlite'):
            with self.subTest(path=path):
                self.assertEqual(self.request('GET', path)[0], 404)
        status, _, body = self.request('GET', '/watch/')
        self.assertEqual(status, 200)
        self.assertNotIn(self.token.encode(), body)

    def test_movie_cannot_be_opened_without_the_bearer_token(self):
        status, _, _ = self.open('x'*43)
        self.assertEqual(status, 404)
        self.assertEqual(self.request('GET', '/media/'+self.share+'/video.mp4')[0], 404)

    def test_a_link_grants_no_access_to_other_movies(self):
        cookie = self.cookie()
        self.assertEqual(self.request('GET', '/media/'+self.other+'/video.mp4', headers={'Cookie':cookie})[0], 404)
        status, headers, body = self.request('GET', '/media/'+self.share+'/video.mp4',
                                           headers={'Cookie':cookie, 'Range':'bytes=2-5'})
        self.assertEqual((status, body), (206, b'2345'))
        self.assertEqual(headers['Content-Range'], 'bytes 2-5/10')

    def test_revocation_invalidates_existing_playback_cookie(self):
        cookie = self.cookie()
        self.store.update(self.share, revoked=1)
        self.assertEqual(self.open()[0], 404)
        self.assertEqual(self.request('GET', '/media/'+self.share+'/video.mp4', headers={'Cookie':cookie})[0], 404)

    def test_expired_link_cannot_start_or_continue(self):
        cookie = self.cookie()
        with patch('store.time.time', return_value=time.time()+49*3600):
            self.assertEqual(self.open()[0], 404)
            self.assertEqual(self.request('GET', '/media/'+self.share+'/video.mp4', headers={'Cookie':cookie})[0], 404)

    def test_cross_origin_open_and_cookie_tampering_are_rejected(self):
        status, _, _ = self.request('POST', '/api/open', json.dumps({'token':self.token}),
                    {'Origin':'https://elsewhere.example', 'Content-Type':'application/json'})
        self.assertEqual(status, 404)
        cookie = self.cookie() + 'changed'
        self.assertEqual(self.request('GET', '/media/'+self.share+'/video.mp4', headers={'Cookie':cookie})[0], 404)

    def test_movie_ranges_support_seeking_and_reject_multiple_ranges(self):
        self.assertEqual(byte_range('bytes=-3', 10), (7,9,True))
        self.assertEqual(byte_range('bytes=7-', 10), (7,9,True))
        for value in ('bytes=1-2,3-4','bytes=10-','bytes=8-2','bytes=-0','garbage'):
            with self.assertRaises(ValueError):
                byte_range(value, 10)

    def test_pending_copy_does_not_expose_a_stream(self):
        self.store.update(self.share, status='preparing', progress=42)
        status, headers, body = self.open()
        self.assertEqual(status, 200)
        self.assertNotIn('stream', json.loads(body))
        self.assertNotIn('Set-Cookie', headers)

    def test_registry_stores_only_token_hashes(self):
        self.assertNotIn(self.token.encode(), (self.root/'shares.sqlite').read_bytes())

    def test_library_paths_outside_movies_are_rejected(self):
        for item in ({'Type':'Movie','Path':'/etc/passwd'}, {'Type':'Movie','Path':'/media/movies/../../etc/passwd'},
                     {'Type':'Series','Path':'/media/movies/movie.mkv'}):
            with self.assertRaises(ValueError):
                library_source(item)


if __name__ == '__main__':
    unittest.main()
