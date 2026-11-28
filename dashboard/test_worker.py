import unittest
from unittest.mock import patch
from wake import Worker
from worker import summary


class WorkerSummaryTests(unittest.TestCase):

    @patch('worker.get')
    def test_model_missing(self, mock_get):
        mock_get.side_effect = [{"models": [{"name": "other:latest", "size": 1000}]}, None, None]
        worker = Worker("http://192.168.1.20:11434", "wanted:latest", mac="02:00:00:00:00:01",
                        broadcast="192.168.1.255")
        result = summary(worker)
        self.assertEqual(result["state"], "Model missing")
        self.assertFalse(result["chat"])
        self.assertFalse(result["power_on"])

    @patch('worker.get')
    def test_unreachable(self, mock_get):
        with self.subTest("with wake address"):
            mock_get.return_value = None
            worker = Worker("http://192.168.1.20:11434", "wanted:latest", mac="02:00:00:00:00:01",
                            broadcast="192.168.1.255")
            result = summary(worker)
            self.assertEqual(result["state"], "Unreachable")
            self.assertTrue(result["chat"])
            self.assertTrue(result["power_on"])

        with self.subTest("without wake address"):
            mock_get.return_value = None
            worker = Worker("http://192.168.1.20:11434", "wanted:latest")
            result = summary(worker)
            self.assertEqual(result["state"], "Unreachable")
            self.assertFalse(result["chat"])
            self.assertFalse(result["power_on"])


if __name__ == '__main__':
    unittest.main()
