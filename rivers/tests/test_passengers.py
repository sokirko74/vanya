"""Пассажиры: садятся и выходят у того города, где стоит машина; спрайты не теряются; частота появления."""
import collections
import random
import unittest
from unittest import mock

from tests import helpers


class TestPassengerBot(helpers.GameTestCase, unittest.TestCase):
    """Бот ездит, останавливается у городов, сажает и высаживает пассажиров и каждый кадр проверяет,
    что видимые пассажиры принадлежат какому-нибудь участку карты (иначе спрайт застывает на экране)."""

    def run_bot(self, seed, n_frames):
        from river_sprites import TPassenger, TTownSprite, TGrannySprite
        import vehicles
        g = self.make_game('--silent', '--bank-prob', '0', '--gates-prob', '0', '--forest-prob', '0', seed=seed)
        with mock.patch.object(vehicles.BaseCar, 'pass_map_part', lambda self: True):
            problems = collections.Counter()
            car = g.my_car
            car.start_warm_engine()
            car.engine_sound.increase_speed()
            stopped_for = None
            tasks = 0
            for frame in range(n_frames):
                car = g.my_car
                ps = sorted(g.map_parts, key=lambda p: abs(p.car_stop.rect.centery - car.sprite.rect.centery))
                car.sprite.rect.centerx = int(ps[0].car_stop.rect.centerx)
                g.change_obstacle_positions()
                g.check_all_collisions()
                car.engine_sound.tick()
                town = car.find_collision(g.sprites.towns)
                if isinstance(town, TTownSprite) and stopped_for is not town:
                    if (town.traveller is not None and car.passenger is None) or \
                            isinstance(car.passenger, TGrannySprite) or random.random() < 0.1:
                        stopped_for = town
                        car.engine_sound.set_idling_state()
                        before = car.passenger
                        g.on_press_main_user_button()
                        car = g.my_car
                        if isinstance(before, TGrannySprite):
                            if (town.color.color == before.color.color) != (car.passenger is None):
                                problems['granny leave decision does not match the town car stands at'] += 1
                            tasks += car.passenger is None
                        if before is None and town.traveller is not None:
                            problems['passenger was not picked up'] += 1
                        car.engine_sound.increase_speed()
                travellers = {id(p.car_stop.traveller) for p in g.map_parts if p.car_stop.traveller is not None}
                for s in g.sprites.towns:
                    if isinstance(s, TPassenger) and id(s) not in travellers:
                        problems['lost passenger sprite (frozen on screen)'] += 1
                if car.passenger is not None and id(car.passenger) in travellers:
                    problems['passenger in car is still a traveller of a map part'] += 1
                if car.passenger is not None and car.passenger in g.sprites.towns:
                    problems['passenger in car is also drawn at a car stop'] += 1
                for s in car.passengers_in_car:
                    if (s.rect.left, s.rect.top) != (g.width - s.rect.width, g.height - s.rect.height):
                        problems['in-car icon moved away from its corner'] += 1
        return problems, tasks

    def test_bot(self):
        total_tasks = 0
        for seed in (1, 3, 5):
            problems, tasks = self.run_bot(seed, 3000)
            self.assertEqual(dict(problems), {}, 'seed %d' % seed)
            total_tasks += tasks
        self.assertGreater(total_tasks, 0, 'bot delivered at least one granny')


class TestPassengerFrequency(helpers.GameTestCase, unittest.TestCase):
    """С пустой машиной пассажир есть примерно в passenger_at_stop_prob (0.7) городов:
    город впереди с пассажиром не мешает появиться следующему."""

    def test_frequency(self):
        from river_sprites import TTownSprite
        import vehicles
        g = self.make_game('--silent', seed=7)
        c = collections.Counter()
        with mock.patch.object(vehicles.BaseCar, 'pass_map_part', lambda self: True), \
                mock.patch.object(vehicles.BaseCar, 'should_generate_gas_station', lambda self: False):
            for _ in range(1500):
                g.go_to_next_map_part()
                p = g.map_part_next
                if isinstance(p.car_stop, TTownSprite):
                    c['towns'] += 1
                    c['passengers'] += p.car_stop.traveller is not None
        self.assertAlmostEqual(c['passengers'] / c['towns'], 0.7, delta=0.05)


if __name__ == '__main__':
    unittest.main()
