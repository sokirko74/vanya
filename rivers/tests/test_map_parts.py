"""Участки карты: ровная прокрутка при дробной скорости, быстрая отрисовка,
перегенерация следующей остановки после действия в городе (тюрьма, бабушка, больница)."""
import random
import unittest

import pygame

from tests import helpers


class TestScrolling(helpers.GameTestCase, unittest.TestCase):
    def test_parts_keep_spacing_with_fractional_speed(self):
        g = self.make_game('--silent', seed=1)
        car = g.my_car
        car.start_warm_engine()
        random.seed(1)
        for _ in range(3000):
            car.engine_sound.speed = random.choice([1.37, 1.8, 2.45, 3.6, 5.3, 6.0])
            g.change_obstacle_positions()
            tops = [p.river.rect.top for p in g.map_parts]
            for a, b in zip(tops, tops[1:]):
                self.assertEqual(a - b, g.height, 'map parts one screen apart')
            for p in g.map_parts:
                c = p.road.get_car_stop_position()
                self.assertLessEqual(abs(p.car_stop.rect.centery - c[1]), 1, 'car stop stays on its road')

    def test_horizontal_shift_is_symmetric(self):
        g = self.make_game('--silent')
        car = g.my_car
        x0 = car.sprite.rect.left
        for _ in range(100):
            car.shift_horizontally(-0.7, g.width)
        left = x0 - car.sprite.rect.left
        x1 = car.sprite.rect.left
        for _ in range(100):
            car.shift_horizontally(0.7, g.width)
        self.assertEqual(left, car.sprite.rect.left - x1)
        self.assertAlmostEqual(left, 70, delta=1)


class TestSpritesAreConverted(helpers.GameTestCase, unittest.TestCase):
    """Картинки в формате экрана (иначе blit в ~10 раз медленнее и держит GIL - паузы в звуке)."""

    def test_converted_and_masks_cached(self):
        g = self.make_game('--silent')
        screen_masks = g.screen.get_masks()
        alpha_masks = g.screen.convert_alpha().get_masks()
        sprites = [s for grp in (g.sprites.rivers, g.sprites.bridges, g.sprites.roads, g.sprites.towns) for s in grp]
        sprites.append(g.my_car.sprite)
        for s in sprites:
            self.assertIn(s.image.get_masks(), (screen_masks, alpha_masks), type(s).__name__)
            self.assertTrue(hasattr(s, 'mask'), type(s).__name__)


class TestNextCarStopRegeneration(helpers.GameTestCase, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.g = self.make_game('--bank-prob', '0', '--gates-prob', '0', '--forest-prob', '0', seed=1)
        self.cur, self.nxt = self.g.map_parts[0], self.g.map_parts[1]

    def test_fresh_parts_centered_on_road(self):
        for p in self.g.map_parts:
            c = p.road.get_car_stop_position()
            self.assertLessEqual(abs(p.car_stop.rect.centerx - c[0]), 1)
            self.assertLessEqual(abs(p.car_stop.rect.centery - c[1]), 1)

    def test_no_second_prison(self):
        from river_sprites import TPrison, TRobberSprite
        g, cur, nxt = self.g, self.cur, self.nxt
        self.put_stop(g, cur, lambda p: p.generate_prison())
        self.put_stop(g, nxt, lambda p: p.generate_prison())
        g.scroll_map(137)                    # участки уехали с места создания
        self.stand_at(g, cur)
        river, bridge, road = nxt.river, nxt.bridge, nxt.road
        rects = (tuple(river.rect), tuple(bridge.rect), tuple(road.rect))
        old_stop = nxt.car_stop
        g.my_car.add_passenger(TRobberSprite(g.screen, 0, 0))
        g.on_press_main_user_button()
        self.assertIsNone(g.my_car.passenger, 'robber delivered')
        self.assertIsNot(nxt.car_stop, old_stop)
        self.assertNotIsInstance(nxt.car_stop, TPrison)
        self.assertFalse(old_stop.alive(), 'old stop removed from sprite groups')
        self.assertEqual((nxt.river, nxt.bridge, nxt.road), (river, bridge, road))
        self.assertEqual((tuple(river.rect), tuple(bridge.rect), tuple(road.rect)), rects, 'bridge did not move')
        c = nxt.road.get_car_stop_position()
        self.assertLessEqual(abs(nxt.car_stop.rect.centerx - c[0]), 1, 'new stop centered on the moved road')
        self.assertLessEqual(abs(nxt.car_stop.rect.centery - c[1]), 1)
        self.assertLessEqual(nxt.car_stop.rect.bottom, 0, 'new stop is above the screen')
        self.assertIn(nxt.car_stop, g.sprites.towns)

    def test_pickup_clears_next_passenger(self):
        g, cur, nxt = self.g, self.cur, self.nxt
        self.put_stop(g, cur, lambda p: p.generate_town(True))
        self.put_stop(g, nxt, lambda p: p.generate_town(True))
        self.stand_at(g, cur)
        waiting = nxt.car_stop.traveller
        g.on_press_main_user_button()
        self.assertIsNotNone(g.my_car.passenger)
        self.assertIsNone(nxt.car_stop.traveller, 'next town has no passenger while the car is occupied')
        self.assertFalse(waiting.alive())

    def test_no_second_hospital(self):
        from river_sprites import THospital, TGrannySprite
        g, cur, nxt = self.g, self.cur, self.nxt
        g.my_car.add_passenger(TGrannySprite(g.screen, 0, 0))
        g.my_car = g.create_ambulance()
        self.assertTrue(g.car_is_ambulance)
        self.put_stop(g, cur, lambda p: p.generate_hospital())
        self.put_stop(g, nxt, lambda p: p.generate_hospital())
        self.stand_at(g, cur)
        g.on_press_main_user_button()
        self.assertFalse(g.car_is_ambulance, 'granny delivered to the hospital')
        self.assertNotIsInstance(nxt.car_stop, THospital)

    def test_no_change_no_regeneration(self):
        g, cur, nxt = self.g, self.cur, self.nxt
        self.put_stop(g, cur, lambda p: p.generate_forest())
        self.stand_at(g, cur)
        old_stop = nxt.car_stop
        g.on_press_main_user_button()
        self.assertIs(nxt.car_stop, old_stop)


if __name__ == '__main__':
    unittest.main()
