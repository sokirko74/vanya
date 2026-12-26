"""Звук обочины: громче с удалением от дороги (начиная с полмоста) и со скоростью; на месте - тишина."""
import unittest

from tests import helpers


class TestRoadside(helpers.GameTestCase, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.g = self.make_game(seed=0)
        self.car = self.g.my_car
        self.car.start_warm_engine()
        road = self.g.map_part_next.road
        self.g.scroll_map(self.car.sprite.rect.centery - road.rect.centery)
        row = self.car.sprite.rect.centery - road.rect.top
        self.road_x = road.rect.left + (road.road_row_min[row] + road.road_row_max[row]) // 2

    def level_at(self, offset, speed=3):
        g = self.g
        x = self.road_x + offset if self.road_x + offset < g.width else self.road_x - offset
        self.car.sprite.rect.centerx = x
        self.car.engine_sound.speed = speed + 1
        g.update_roadside_sound()
        return g.roadside_level

    def test_grows_with_distance_from_half_bridge(self):
        levels = [self.level_at(off) for off in (0, 100, 300, 430, 460, 600, 760)]
        self.assertEqual(levels[:4], [0, 0, 0, 0], 'up to half a bridge (450 px) - silence')
        self.assertTrue(0 < levels[4] < 0.2, 'just over the bridge edge - starts')
        self.assertEqual(levels, sorted(levels))
        self.assertEqual(levels[-1], 1.0)
        self.assertTrue(self.g.sounds.this_sound_is_playing("roadside"))

    def test_depends_on_speed(self):
        by_speed = [self.level_at(800, speed) for speed in (0, 0.5, 1, 2, 5)]
        self.assertEqual(by_speed[0], 0, 'silent when the car stands')
        self.assertTrue(0 < by_speed[1] < by_speed[2] < by_speed[3])
        self.assertEqual(by_speed[3], by_speed[4])
        self.assertFalse(self.g.sounds.this_sound_is_playing("roadside") and by_speed[0] > 0)

    def test_on_bridge_silent(self):
        g = self.g
        b = g.map_part.bridge.rect
        g.scroll_map(self.car.sprite.rect.centery - (g.map_part.river.rect.top + 80))
        self.car.sprite.rect.centerx = b.centerx
        self.car.engine_sound.speed = 4
        g.update_roadside_sound()
        self.assertEqual(g.roadside_level, 0)

    def test_button_action_stops_it(self):
        self.level_at(800)
        self.assertTrue(self.g.sounds.this_sound_is_playing("roadside"))
        self.g.on_press_main_user_button()
        self.assertFalse(self.g.sounds.this_sound_is_playing("roadside"))


if __name__ == '__main__':
    unittest.main()
