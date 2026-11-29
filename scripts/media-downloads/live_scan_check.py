"""Container-only live check; never touches a real Jellyfin library."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, '/app')
import gate


with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch)
    clean = root / 'clean.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=64x64:d=1',
                    '-c:v', 'libx264', '-y', str(clean)], check=True)
    gate.probe(clean)
    coverage = gate.scan_file(clean, Path('/state/database'))
    # Standard harmless antivirus test string. Constructed only in temporary memory/files.
    eicar = b'X5O!P%@AP[4' + b'\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*'
    bad = root / 'bad.mp4'
    bad.write_bytes(eicar)
    try:
        gate.scan_file(bad, Path('/state/database'))
        raise AssertionError('Antivirus accepted its test signature')
    except gate.Held:
        pass
    try:
        gate.probe(bad)
        raise AssertionError('Probe accepted a renamed non-video')
    except gate.Held:
        pass
    g = gate.Gate.__new__(gate.Gate)
    g.root = root / 'state'
    g.root.mkdir()
    g.database = Path('/state/database')
    g.downloads = root / 'downloads'
    incoming = g.downloads / 'incoming/movies'
    incoming.mkdir(parents=True)
    (incoming / 'Test.mp4').write_bytes(clean.read_bytes())
    calls = []
    g.qbit = lambda endpoint, params=None: [{'name': 'Test.mp4', 'priority': 1, 'progress': 1,
        'size': clean.stat().st_size}] if endpoint.startswith('torrents/files') else None
    g.api = lambda app, endpoint, data: calls.append(data) or {'id': 123}
    report = {'status': 'checking'}
    with patch.object(gate, 'RESERVE', 0):
        g.inspect({'hash': 'b'*40, 'category': 'movies', 'save_path': '/inbox/movies'}, report)
    assert report['status'] == 'import-submitted'
    assert len(calls) == 1 and calls[0]['name'] == 'DownloadedMoviesScan'
    assert (g.downloads / 'approved' / ('b'*40) / 'Test.mp4').exists()
    print(json.dumps({'cleanVideo': 'passed', 'antivirusTestSignature': 'blocked',
                      'renamedNonVideo': 'blocked', 'quarantinePromotion': 'passed',
                      'actualLibraryWrites': 0, 'coverage': coverage}))
