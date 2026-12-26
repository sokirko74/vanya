"""Грабитель выезжает из банка и в следующем участке карты, и только один раз на банк."""
import unittest
from unittest import mock

from tests import helpers


class TestRobber(helpers.GameTestCase, unittest.TestCase):
    def test_robber_from_bank_in_next_part(self):
        from river_sprites import TBank
        import vehicles
        g = self.make_game('--silent', '--bank-prob', '1', '--gates-prob', '0', '--forest-prob', '0', seed=1)
        with mock.patch.object(vehicles.BaseCar, 'pass_map_part', lambda self: True):
            car = g.my_car
            car.sprite.rect.top = 550            # машина поднялась по экрану после нескольких мостов
            bank_part = g.map_part_next
            self.assertIsInstance(bank_part.car_stop, TBank)
            car.start_warm_engine()
            car.engine_sound.increase_speed()
            created = None
            for frame in range(1000):
                g.change_obstacle_positions()
                car.engine_sound.tick()
                if frame % 10 == 0:
                    g.init_robber_car()
                    if g.robber_car is not None:
                        created = (g.map_part is bank_part, car.sprite.rect.top - bank_part.car_stop.rect.top)
                        break
            self.assertIsNotNone(created, 'robber created')
            self.assertFalse(created[0], 'robber starts while the bank part is still the next one')
            self.assertGreater(created[1], 300, 'robber starts before the car reaches the bank')

            g.destroy_robber_car(False)
            car = g.my_car
            car.engine_sound.increase_speed()
            for frame in range(300):
                g.change_obstacle_positions()
                car.engine_sound.tick()
                if frame % 10 == 0:
                    source = g.find_bank_with_robber()
                    g.init_robber_car()
                    if g.robber_car is not None:
                        self.assertIsNot(source, bank_part, 'chase repeated at the same bank')
                        g.destroy_robber_car(False)
                        car = g.my_car
                        car.engine_sound.increase_speed()


if __name__ == '__main__':
    unittest.main()
