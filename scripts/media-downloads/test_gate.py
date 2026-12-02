import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

import gate


class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.incoming = self.root / 'downloads/incoming/movies'
        self.incoming.mkdir(parents=True)
        self.state = self.root / 'state'
        self.state.mkdir()
        self.g = gate.Gate.__new__(gate.Gate)
        self.g.root = self.state
        self.g.downloads = self.root / 'downloads'
        self.g.database = self.root / 'database'
        self.calls = []
        self.files = []
        def qbit(endpoint, params=None):
            self.calls.append((endpoint, params))
            return self.files if endpoint.startswith('torrents/files') else None
        self.g.qbit = qbit
        self.g.api = lambda app, endpoint, data: self.calls.append(('import', data)) or {'id': 42}
        self.torrent = {'hash': 'a'*40, 'category': 'movies', 'save_path': '/inbox/movies'}

    def file(self, name, body=b'video bytes'):
        path = self.incoming / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(body)
        self.files.append({'name': name, 'priority': 1, 'progress': 1, 'size': len(body)})
        return path

    def inspect(self):
        with patch.object(gate, 'RESERVE', 0):
            self.g.inspect(self.torrent, {'status': 'checking'})

    def test_reject_paths_and_executables(self):
        for name in ('../movie.mp4', '/movie.mp4', 'movie/../../x.mkv', 'movie\\x.mkv',
                     'movie.exe', 'movie.mp4.exe', 'movie.zip', 'run.sh', 'x\u202eexe.mp4'):
            with self.subTest(name=name), self.assertRaises(gate.Held):
                gate.relative_file(name)

    def test_reject_symlink_before_scanning(self):
        outside = self.root / 'outside.mp4'
        outside.write_bytes(b'not a video')
        (self.incoming / 'movie.mp4').symlink_to(outside)
        self.files = [{'name': 'movie.mp4', 'priority': 1, 'progress': 1, 'size': 11}]
        with self.assertRaises(gate.Held):
            self.inspect()
        self.assertFalse(any(c[0] == 'import' for c in self.calls))

    def test_detection_never_publishes_or_imports(self):
        self.file('movie.mp4')
        with patch.object(gate, 'scan_file', side_effect=gate.Held('Detected')), self.assertRaises(gate.Held):
            self.inspect()
        self.assertFalse((self.g.downloads / 'approved' / ('a'*40)).exists())
        self.assertFalse(any(c[0] == 'import' for c in self.calls))

    def test_bad_video_never_imports(self):
        self.file('movie.mp4')
        with patch.object(gate, 'scan_file', return_value='whole-file'), \
             patch.object(gate, 'probe', side_effect=gate.Held('Invalid video')), self.assertRaises(gate.Held):
            self.inspect()
        self.assertFalse(any(c[0] == 'import' for c in self.calls))

    def test_success_imports_independent_checked_copy(self):
        original = self.file('Movie/movie.mp4')
        self.file('Movie/readme.txt', b'ignored')
        with patch.object(gate, 'scan_file', return_value='whole-file'), patch.object(gate, 'probe'):
            self.inspect()
        approved = self.g.downloads / 'approved' / ('a'*40) / 'Movie'
        original.write_bytes(b'changed after scan')
        self.assertEqual((approved / 'movie.mp4').read_bytes(), b'video bytes')
        self.assertFalse((approved / 'readme.txt').exists())
        imported = next(c[1] for c in self.calls if c[0] == 'import')
        self.assertEqual(imported['importMode'], 'copy')
        self.assertEqual(imported['downloadClientId'], 'A'*40)
        report = json.loads((self.state / ('a'*40 + '.json')).read_text())
        self.assertEqual(report['status'], 'checked')

    def test_antivirus_error_and_scan_limit_fail_closed(self):
        path = self.file('movie.mp4')
        for returncode in (1, 2):
            with patch.object(gate, 'command') as command, self.assertRaises(gate.Held):
                command.return_value.returncode = returncode
                gate.scan_file(path, self.root)

    def test_large_file_scans_all_overlapping_bytes(self):
        path = self.file('movie.mp4', b'0123456789ABCDEFGHIJ')
        pieces = []
        def record(args, timeout=600):
            pieces.append(Path(args[-1]).read_bytes())
            return type('Result', (), {'returncode': 0})()
        with patch.object(gate, 'CHUNK', 8), patch.object(gate, 'OVERLAP', 2), patch.object(gate, 'command', record):
            coverage = gate.scan_file(path, self.root)
        self.assertEqual(pieces, [b'01234567', b'6789ABCD', b'CDEFGHIJ', b'IJ'])
        self.assertIn('limited', coverage)

    def test_expired_command_is_held_for_review(self):
        def api(app, endpoint, data=None):
            if endpoint.startswith('history'):
                return {'records': []}
            raise urllib.error.HTTPError('http://radarr/command/1', 404, 'Not found', {}, None)
        self.g.api = api
        report = {'app': 'radarr', 'commandId': 1, 'status': 'import-submitted'}
        self.g.track_import('a'*40, report)
        self.assertEqual(report['status'], 'import-review')

    def test_completed_unsuccessful_command_is_not_an_import(self):
        self.g.api = lambda app, endpoint: {'records': []} if endpoint.startswith('history') else {
            'status': 'completed', 'result': 'unsuccessful'}
        report = {'app': 'radarr', 'commandId': 1, 'status': 'import-submitted'}
        self.g.track_import('a'*40, report)
        self.assertEqual(report['status'], 'import-review')
        self.assertEqual(report['commandResult'], 'unsuccessful')

    def test_import_history_recovers_expired_commands_case_insensitively(self):
        def api(app, endpoint):
            self.assertTrue(endpoint.startswith('history'))
            return {'records': [
                {'downloadId': 'A'*40, 'eventType': 'grabbed'},
                {'downloadId': 'B'*40, 'eventType': 'downloadFolderImported'},
                {'downloadId': 'A'*40, 'eventType': 'downloadFolderImported',
                 'data': {'droppedPath': '/approved/Movie.mp4'}}]}
        self.g.api = api
        report = {'app': 'radarr', 'commandId': 1, 'files': [{'videoValidated': True}]}
        self.g.track_import('a'*40, report)
        self.assertEqual(report['status'], 'imported')
        self.assertEqual(report['importedFileCount'], 1)


if __name__ == '__main__':
    unittest.main()
