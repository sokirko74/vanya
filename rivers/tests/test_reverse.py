"""Задний ход: в пределах текущего и предыдущего участка карты, дальше остановка."""
import unittest

import pygame

from tests import helpers


class TestReverse(helpers.GameTestCase, unittest.TestCase):
    engine = 'v2'

    def setUp(self):
        super().setUp()
        self.g = self.make_game()
        self.bad_spacing = []

    def frames(self, g, n=1, collisions=False):
        for _ in range(n):
            super().frames(g, 1, collisions=collisions)
            tops = [p.river.rect.top for p in g.map_parts]
            self.bad_spacing += [(a, b) for a, b in zip(tops, tops[1:]) if a - b != g.height]

    def stop_car(self):
        g = self.g
        self.key(g, pygame.K_UP, up=True)
        self.key(g, pygame.K_DOWN)
        self.key(g, pygame.K_DOWN, up=True)
        for _ in range(200):
            if g.my_car.get_speed() == 0:
                break
            self.frames(g)

    def test_reverse(self):
        g, dash = self.g, self.g.get_dashboard()
        self.key(g, pygame.K_e, n_frames=5)
        top0 = g.map_part.river.rect.top
        self.key(g, pygame.K_DOWN, n_frames=20)
        self.assertTrue(g.reverse_mode, 'DOWN when stopped -> reverse')
        self.assertEqual(g.map_part.river.rect.top, top0, 'start of game: nowhere to go back')
        self.assertTrue(g.reverse_at_limit and not g.rear_sound_on)
        self.key(g, pygame.K_DOWN, up=True)
        self.assertFalse(g.reverse_mode)

        # вперёд через два участка
        self.key(g, pygame.K_UP)
        km0 = dash.map_parts_count
        while dash.map_parts_count < km0 + 2:
            self.frames(g)
        self.frames(g, 60)
        self.stop_car()
        self.assertEqual(g.my_car.get_speed(), 0)
        km1, bridges1 = dash.map_parts_count, dash.bridge_passing_count
        cur_before, next_before = g.map_part, g.map_part_next
        prev_before = g.map_parts[g.cur_part_index - 1]
        self.assertEqual(g.cur_part_index, 1, 'previous part is kept')

        # назад до упора
        self.key(g, pygame.K_DOWN, n_frames=3)
        self.assertTrue(g.is_reversing() and g.rear_sound_on)
        self.assertTrue(dash.is_reverse)
        top = cur_before.river.rect.top
        self.frames(g, 10)
        self.assertLess(cur_before.river.rect.top, top, 'map scrolls back')
        n = 0
        while not g.reverse_at_limit and n < 2000:
            self.frames(g)
            n += 1
        self.assertTrue(g.reverse_at_limit)
        self.assertIs(g.map_part, prev_before, 'back in previous part')
        self.assertEqual(prev_before.river.rect.top, 0, 'limit: previous part bottom at screen bottom')
        self.assertFalse(g.rear_sound_on)
        t = prev_before.river.rect.top
        self.frames(g, 10)
        self.assertEqual(prev_before.river.rect.top, t, 'at limit the map does not move')
        self.assertEqual((dash.map_parts_count, dash.bridge_passing_count), (km1, bridges1))

        # газ выключает задний ход
        self.key(g, pygame.K_UP)
        self.assertFalse(g.reverse_mode or g.rear_sound_on)
        self.key(g, pygame.K_DOWN, up=True)

        # снова вперёд: те же участки, очки не начисляются дважды
        while g.map_part is not cur_before:
            self.frames(g)
        self.assertEqual(dash.map_parts_count, km1, 'previous part not counted twice')
        self.assertIs(g.map_part_next, next_before, 'parts are reused, not regenerated')
        while g.map_part is not next_before:
            self.frames(g)
        self.assertEqual(dash.map_parts_count, km1 + 1)
        self.assertEqual(self.bad_spacing, [], 'map parts always one screen apart')
        self.assertLessEqual(len(g.map_parts), 4)


if __name__ == '__main__':
    unittest.main()
