import unittest
from unittest.mock import patch, Mock

import supervisor


class SupervisorTests(unittest.TestCase):
    def test_missing_drive_never_starts_downloads(self):
        with patch.object(supervisor, 'drive_ready', return_value=False), patch.object(supervisor, 'run') as run:
            supervisor.reconcile()
        run.assert_called_once_with('docker', 'compose', 'stop')

    def test_stale_mounts_are_stopped_before_start(self):
        with patch.object(supervisor, 'drive_ready', return_value=True), \
             patch.object(supervisor, 'stale', return_value=True), \
             patch.object(supervisor.shutil, 'disk_usage', return_value=Mock(free=100*1024**3)), \
             patch.object(supervisor, 'run', return_value=Mock(returncode=0)) as run:
            supervisor.reconcile()
        self.assertEqual(run.call_args_list[0].args, ('docker', 'compose', 'stop'))
        self.assertEqual(run.call_args_list[1].args, ('docker', 'compose', 'up', '-d', '--no-build'))

    def test_low_space_keeps_request_page_but_stops_downloads(self):
        with patch.object(supervisor, 'drive_ready', return_value=True), \
             patch.object(supervisor, 'stale', return_value=False), \
             patch.object(supervisor.shutil, 'disk_usage', return_value=Mock(free=1024**3)), \
             patch.object(supervisor, 'run') as run:
            supervisor.reconcile()
        self.assertEqual(run.call_args_list[0].args, ('docker', 'compose', 'stop', 'qbittorrent', 'gate'))
        self.assertNotIn('qbittorrent', run.call_args_list[1].args)


if __name__ == '__main__':
    unittest.main()
