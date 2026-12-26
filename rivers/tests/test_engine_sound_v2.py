"""Синтез звука двигателя v2 (racing V8): обороты, отсутствие клиппинга и щелчков, стоимость блока."""
import logging
import time
import unittest

import numpy as np

from tests import helpers
from engine_sound_v2 import TEngineSoundV2


class TestEngineSoundV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = TEngineSoundV2(logging.getLogger(), helpers.V2_ENGINE_FOLDER, 6, None)

    def setUp(self):
        e = self.engine
        e._running = True
        e._pos = 0.0
        e._direction = 0
        for layer in e._layers:
            layer.reset()

    def render(self, seconds, block=1024):
        e = self.engine
        return np.concatenate([e.render_frames(block) for _ in range(int(seconds * e.frame_rate / block))])

    def test_rise_and_fall(self):
        e = self.engine
        self.render(1)
        self.assertEqual(e.get_current_speed(), 1.0)
        e.increase_speed()
        self.render(12)
        self.assertAlmostEqual(e.get_current_rpm(), 3992, delta=1)     # верхние петли не играются
        self.assertEqual(e.get_current_speed(), 6.0)
        e.decrease_speed()
        self.render(7)
        self.assertEqual(e.get_current_speed(), 1.0)
        e.increase_speed()
        self.render(2)
        e.set_idling_state()                                            # тормоз: быстро, но не мгновенно
        self.assertGreater(e.get_current_speed(), 1.0)
        self.render(2)
        self.assertEqual(e.get_current_speed(), 1.0)

    def test_no_clipping_and_no_clicks(self):
        e = self.engine
        y = [self.render(2)]
        e.increase_speed()
        y.append(self.render(10))
        e.decrease_speed()
        y.append(self.render(6))
        y = np.concatenate(y)
        self.assertEqual(y.shape[1], 2)                                 # стерео
        self.assertLess(np.abs(y).max(), 0.999)
        # скачок между соседними отсчётами не больше, чем бывает в самих исходных петлях
        self.assertLess(np.abs(np.diff(y, axis=0)).max(), 0.6)

    def test_render_is_cheap(self):
        ts = []
        for _ in range(100):
            t = time.perf_counter()
            self.engine.render_frames(2048)
            ts.append(time.perf_counter() - t)
        # блок 2048 кадров = 46 мс звука; синтез должен занимать малую долю
        self.assertLess(np.median(ts), 0.010)


if __name__ == '__main__':
    unittest.main()
