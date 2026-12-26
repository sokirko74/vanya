"""После ремонта и аварии не появляется второй звук того же двигателя."""
import unittest

from tests import helpers


class TestEngineRepair(helpers.GameTestCase, unittest.TestCase):
    engine = 'v2'

    def test_single_engine_sound(self):
        g = self.make_game(silent=True)
        car = g.my_car
        alive = helpers.FakeStream.alive_count
        car.start_cold_engine()
        self.assertEqual(alive(), 1, 'engine on')
        car.bad_collision()
        self.assertEqual(alive(), 1, 'after crash (broken engine sound)')
        car.stop_engine()
        self.assertEqual(alive(), 0, 'engine off')
        car.repair_car()
        self.assertEqual(alive(), 0, 'repair with engine off: still silent')
        car.start_cold_engine()
        self.assertEqual(alive(), 1, 'engine on after repair')
        car.repair_car()
        self.assertEqual(alive(), 1, 'repair with engine on')
        car.engine_sound.start_play_stream()
        self.assertEqual(alive(), 1, 'start_play_stream twice')


if __name__ == '__main__':
    unittest.main()
