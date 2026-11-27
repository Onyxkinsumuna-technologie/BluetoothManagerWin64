import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import bt_scanner  # noqa: E402
import sys_check  # noqa: E402


class SysCheckTests(unittest.TestCase):
    def test_driver_age(self):
        age = sys_check.driver_age_years("2019-06-15", today=date(2024, 6, 15))
        self.assertAlmostEqual(age, 5.0, delta=0.05)

    def test_driver_age_invalid(self):
        self.assertIsNone(sys_check.driver_age_years(None))
        self.assertIsNone(sys_check.driver_age_years("pas-une-date"))

    def test_is_adapter(self):
        self.assertTrue(sys_check.is_adapter({"Name": "Intel Wireless Bluetooth", "PNPDeviceID": "USB\\VID_8087&PID_0029\\5&1"}))
        self.assertFalse(sys_check.is_adapter({"Name": "Casque", "PNPDeviceID": "BTHENUM\\DEV_AABBCC"}))
        self.assertFalse(sys_check.is_adapter({"Name": "X", "PNPDeviceID": "BTHLE\\DEV_1"}))

    def test_problem_codes(self):
        self.assertIn(28, sys_check.PROBLEM_CODES)


class ScannerTests(unittest.TestCase):
    def test_bt_hwid(self):
        self.assertTrue(bt_scanner.is_bluetooth_hwid("BTHENUM\\{00001101-0000-1000-8000-00805F9B34FB}_LOCALMFG&0002"))
        self.assertFalse(bt_scanner.is_bluetooth_hwid("USB VID:PID=0403:6001"))

    def test_friendly_error(self):
        self.assertIn("désactivé", bt_scanner.friendly_error(Exception("Bluetooth device is turned off")))
        self.assertIn("Délai", bt_scanner.friendly_error(TimeoutError("timeout")))


if __name__ == "__main__":
    unittest.main()
