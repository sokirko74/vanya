"""Маппинг руля из utils/joystick_configs/racing_wheel.json совпадает с прежними константами."""
import logging
import os
import unittest
from unittest import mock

from tests import helpers  # noqa: F401  (пути и SDL)
import utils.racing_wheel as rw


class TestJoystickConfig(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(rw, 'list_devices', lambda: [])
        p.start()
        self.addCleanup(p.stop)

    def test_default_config_matches_old_constants(self):
        w = rw.TRacingWheel(logging.getLogger())
        for attr in ['right_button', 'left_button', 'right_under_wheel_button', 'right_pedal', 'left_pedal',
                     'left_hat_button_x', 'left_hat_button_y', 'right_hat_button_x', 'right_hat_button_y']:
            self.assertEqual(getattr(w, attr), getattr(rw.TRacingWheel, attr), attr)
        self.assertEqual((w.center, w.angle_level_ratio, w.left_level, w.right_level), (300, 30, 140, 70))
        self.assertEqual(w.steering_code, rw.ecodes.ABS_WHEEL)

    def test_constructor_args_override_config(self):
        w = rw.TRacingWheel(logging.getLogger(), 1000, left_level=30, angle_level_ratio=5)
        self.assertEqual((w.center, w.left_level, w.angle_level_ratio), (1000, 30, 5))

    def test_config_by_name_and_path(self):
        by_name = rw.resolve_joystick_config_path('racing_wheel')
        self.assertTrue(os.path.exists(by_name))
        self.assertEqual(rw.resolve_joystick_config_path(by_name), by_name)
        with self.assertRaises(FileNotFoundError):
            rw.resolve_joystick_config_path('no_such_joystick')


if __name__ == '__main__':
    unittest.main()
