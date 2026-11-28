import unittest
from unittest.mock import patch

import collect


class HealthTests(unittest.TestCase):
    def row(self, state='running', one_off=False, health=None):
        return dict(state=state, health=health or state, one_off=one_off)

    def test_stopped_one_off_jobs_do_not_degrade_running_services(self):
        self.assertEqual(collect.project_state([self.row(), self.row('exited', True)]), 'Running')

    def test_a_stopped_required_service_remains_degraded(self):
        self.assertEqual(collect.project_state([self.row(), self.row('exited')]), 'Degraded')

    def test_unhealthy_required_service_remains_degraded(self):
        self.assertEqual(collect.project_state([self.row(health='unhealthy')]), 'Degraded')

    def test_a_running_job_does_not_mask_stopped_required_services(self):
        self.assertEqual(collect.project_state([self.row('exited'), self.row(one_off=True)]), 'Stopped')

    def test_missing_required_services_are_unknown(self):
        self.assertEqual(collect.project_state([self.row('exited', True)]), 'Unknown')

    def test_legacy_rows_without_job_flag_still_count_as_services(self):
        self.assertEqual(collect.project_state([dict(state='exited', health='exited')]), 'Stopped')

    def test_docker_labels_distinguish_jobs_from_required_services(self):
        output = 'abc\tclio\trunning\tUp 1 hour\tproject-clio\tFalse\ndef\tjob\texited\tExited (0)\tproject-clio\tTrue\n'
        with patch.object(collect, 'run', return_value=output):
            rows = collect.docker_rows()['project-clio']
        self.assertEqual([r['one_off'] for r in rows], [False, True])
        self.assertEqual(collect.project_state(rows), 'Running')


class StorageTests(unittest.TestCase):
    def test_shared_volume_uses_one_successful_container_measurement(self):
        spec = collect.DOCKER_VOLUMES['hestia-files']
        with patch.object(collect, 'run', side_effect=['web worker', '2356\t/data/private\n']) as command:
            self.assertEqual(collect.docker_volume_bytes(spec), 2356 * 1024)
        self.assertEqual(command.call_count, 2)
        self.assertIn('volume=rental-tracker_private_data', command.call_args_list[0].args)

    def test_container_restart_during_scan_tries_another_mounting_container(self):
        with patch.object(collect, 'run', side_effect=['web worker', OSError('container stopped'), '12\t/data/private\n']):
            self.assertEqual(collect.docker_volume_bytes(collect.DOCKER_VOLUMES['hestia-files']), 12 * 1024)

    def test_stopped_volume_is_unavailable_instead_of_zero(self):
        with patch.object(collect, 'run', return_value=''):
            self.assertIsNone(collect.docker_volume_bytes(collect.DOCKER_VOLUMES['hestia-db']))


if __name__ == '__main__':
    unittest.main()
