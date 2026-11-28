import importlib.util
import json
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('media_reconnect', Path(__file__).with_name('media_reconnect.py'))
media = importlib.util.module_from_spec(spec)
spec.loader.exec_module(media)
FSTAB = f'UUID={media.UUID} /mnt/media ext4 defaults,nofail 0 2\n'


class RecoveryTests(unittest.TestCase):
    def test_fstab_requires_exact_known_volume_and_target(self):
        media.validate_fstab(FSTAB)
        for value in [FSTAB.replace(media.UUID, 'wrong'), FSTAB.replace('ext4', 'xfs'), FSTAB + FSTAB]:
            with self.assertRaises(ValueError):
                media.validate_fstab(value)

    def test_wrong_mounted_filesystem_is_never_replaced(self):
        with patch.object(media, 'run', return_value=SimpleNamespace(returncode=0, stdout='different-volume\n')):
            with self.assertRaises(ValueError):
                media.mounted_uuid()

    def test_missing_device_causes_no_mount_or_application_actions(self):
        with patch.object(Path, 'read_text', return_value=FSTAB), patch.object(Path, 'exists', return_value=False), \
                patch.object(media, 'run') as run, patch.object(media, 'docker') as docker:
            self.assertFalse(media.recover()['device_present'])
            run.assert_not_called(); docker.assert_not_called()

    def test_missing_mount_is_recovered_using_only_existing_fixed_mount_unit(self):
        with patch.object(Path, 'read_text', return_value=FSTAB), patch.object(Path, 'exists', return_value=True), \
                patch.object(Path, 'stat', return_value=SimpleNamespace(st_mode=stat.S_IFBLK)), \
                patch.object(media, 'mounted_uuid', side_effect=[None, media.UUID]), \
                patch.object(media, 'stale_app_mounts', return_value=False), patch.object(media, 'run') as run:
            self.assertTrue(media.recover()['remounted'])
            self.assertEqual(run.call_args.args, ('/usr/bin/systemctl', 'start', 'mnt-media.mount'))

    def test_healthy_mount_is_not_remounted(self):
        with patch.object(Path, 'read_text', return_value=FSTAB), patch.object(Path, 'exists', return_value=True), \
                patch.object(Path, 'stat', return_value=SimpleNamespace(st_mode=stat.S_IFBLK)), \
                patch.object(media, 'mounted_uuid', return_value=media.UUID), \
                patch.object(media, 'stale_app_mounts', return_value=False), patch.object(media, 'run') as run:
            result = media.recover()
            self.assertTrue(result['mounted'])
            self.assertFalse(result['remounted'])
            run.assert_not_called()

    def test_only_a_running_application_with_stale_mounts_is_restarted(self):
        with patch.object(Path, 'read_text', return_value=FSTAB), patch.object(Path, 'exists', return_value=True), \
                patch.object(Path, 'stat', return_value=SimpleNamespace(st_mode=stat.S_IFBLK)), \
                patch.object(media, 'mounted_uuid', return_value=media.UUID), \
                patch.object(media, 'stale_app_mounts', side_effect=[True, False, False]), \
                patch.object(media, 'docker') as docker:
            self.assertEqual(media.recover()['restarted'], ['jellyfin'])
            docker.assert_called_once_with('restart', '--timeout', '30', 'jellyfin')

    def test_intentionally_stopped_applications_are_preserved(self):
        response = SimpleNamespace(returncode=0, stdout=json.dumps([{'State': {'Running': False}}]))
        with patch.object(media, 'docker', return_value=response) as docker:
            self.assertFalse(media.stale_app_mounts('jellyfin'))
            docker.assert_called_once_with('inspect', 'jellyfin', check=False)

    def test_stale_device_identifiers_are_detected(self):
        info = [{'State': {'Running': True}, 'Mounts': [dict(Type='bind', Source='/mnt/media/music', Destination='/music')]}]
        responses = [SimpleNamespace(returncode=0, stdout=json.dumps(info)), SimpleNamespace(returncode=0, stdout='2065\n')]
        with patch.object(media, 'docker', side_effect=responses), patch.object(media.os, 'stat', return_value=SimpleNamespace(st_dev=2081)):
            self.assertTrue(media.stale_app_mounts('navidrome'))

    def test_matching_device_identifiers_do_not_restart_apps(self):
        info = [{'State': {'Running': True}, 'Mounts': [dict(Type='bind', Source='/mnt/media/music', Destination='/music')]}]
        responses = [SimpleNamespace(returncode=0, stdout=json.dumps(info)), SimpleNamespace(returncode=0, stdout='2081\n')]
        with patch.object(media, 'docker', side_effect=responses), patch.object(media.os, 'stat', return_value=SimpleNamespace(st_dev=2081)):
            self.assertFalse(media.stale_app_mounts('navidrome'))


if __name__ == '__main__':
    unittest.main()
