"""Команды с клавиатуры: обычный режим, --silent, с подключённым рулём, русская раскладка."""
import unittest

import pygame

from tests import helpers


class KeyboardChecks(helpers.GameTestCase):
    engine = 'v2'
    silent = False
    wheel = False

    def setUp(self):
        super().setUp()
        self.g = self.make_game(silent=self.silent)
        if self.wheel:
            self.attach_fake_wheel(self.g)

    def test_all_commands(self):
        g, car, dash = self.g, lambda: self.g.my_car, lambda: self.g.get_dashboard()
        self.key(g, pygame.K_e)
        self.assertTrue(car().engine, 'E: engine on')
        self.key(g, pygame.K_UP)
        self.frames(g, 40, collisions=False)
        sp = car().get_speed()
        self.assertGreater(sp, 0, 'UP held: speed > 0')
        self.key(g, pygame.K_UP, up=True)
        self.frames(g, 20, collisions=False)
        self.assertLess(car().get_speed(), sp, 'UP released: speed decreases')
        x0 = car().sprite.rect.left
        self.key(g, pygame.K_LEFT, n_frames=5)
        self.key(g, pygame.K_LEFT, up=True)
        self.assertLess(car().sprite.rect.left, x0, 'LEFT')
        x0 = car().sprite.rect.left
        self.key(g, pygame.K_RIGHT, n_frames=5)
        self.key(g, pygame.K_RIGHT, up=True)
        self.assertGreater(car().sprite.rect.left, x0, 'RIGHT')
        self.key(g, pygame.K_UP, n_frames=30)
        self.key(g, pygame.K_DOWN, n_frames=30)                     # тормоз при движении
        self.assertEqual(car().get_speed(), 0, 'DOWN: brakes to idle')
        self.key(g, pygame.K_UP, up=True)
        self.key(g, pygame.K_DOWN, up=True)
        self.key(g, pygame.K_s)
        self.assertTrue(dash().is_on_alarm, 'S: alarm on')
        self.key(g, pygame.K_f)
        self.assertFalse(dash().is_on_alarm, 'F: alarm off')
        self.key(g, pygame.K_h)
        self.assertTrue(dash().is_on_horn, 'H down: horn on')
        self.key(g, pygame.K_h, up=True)
        self.assertFalse(dash().is_on_horn, 'H up: horn off')
        self.key(g, pygame.K_SPACE)
        self.assertTrue(g.game_paused, 'SPACE: pause')
        self.key(g, pygame.K_SPACE)
        self.assertFalse(g.game_paused, 'SPACE: unpause')
        d0 = dash().door_open_count
        self.key(g, pygame.K_F2)
        self.assertEqual(dash().door_open_count, d0 + 1, 'F2: door open')
        self.key(g, pygame.K_F1)                                     # центр руля, без падения
        s0 = car().siren
        self.key(g, pygame.K_i)
        self.assertNotEqual(car().siren, s0, 'I: switch siren')
        self.key(g, pygame.K_o)                                      # основная кнопка, без падения
        self.key(g, pygame.K_e)
        self.assertFalse(car().engine, 'E: engine off')


class TestKeyboard(KeyboardChecks, unittest.TestCase):
    pass


class TestKeyboardSilent(KeyboardChecks, unittest.TestCase):
    silent = True


class TestKeyboardWithWheel(KeyboardChecks, unittest.TestCase):
    wheel = True

    def test_pedals_and_wheel_still_work(self):
        g, car = self.g, self.g.my_car
        w = g.racing_wheel
        self.key(g, pygame.K_e, n_frames=2)
        w.pressed_buttons.add(w.right_pedal)
        self.frames(g, 30, collisions=False)
        sp = car.get_speed()
        self.assertGreater(sp, 0, 'right pedal: gas')
        w.pressed_buttons.discard(w.right_pedal)
        self.frames(g, 20, collisions=False)
        self.assertLess(car.get_speed(), sp, 'pedal released: slows down')
        x0 = car.sprite.rect.left
        w.raw_angle = w.center - 300
        self.frames(g, 5, collisions=False)
        w.raw_angle = w.center
        self.assertLess(car.sprite.rect.left, x0, 'wheel turned left')

    def test_brake_pedal_reverse(self):
        g, car = self.g, self.g.my_car
        w = g.racing_wheel
        self.key(g, pygame.K_e, n_frames=2)
        w.pressed_buttons.add(w.left_pedal)
        self.frames(g, 3, collisions=False)
        self.assertTrue(g.reverse_mode, 'brake pressed when stopped -> reverse')
        w.pressed_buttons.discard(w.left_pedal)
        self.frames(g, 2, collisions=False)
        self.assertFalse(g.reverse_mode, 'brake released -> reverse off')
        w.pressed_buttons.add(w.right_pedal)
        self.frames(g, 30, collisions=False)
        w.pressed_buttons.discard(w.right_pedal)
        w.pressed_buttons.add(w.left_pedal)
        self.frames(g, 60, collisions=False)
        self.assertEqual(car.get_speed(), 0)
        self.assertFalse(g.reverse_mode, 'brake held while moving -> stops, no reverse')


class TestKeyboardLayout(helpers.GameTestCase, unittest.TestCase):
    """Буквы распознаются по физической клавише: в русской раскладке F даёт 'а'."""

    def check_layout(self, keys):
        g = self.make_game(silent=True)

        def press(k, scan):
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, scancode=scan, mod=0, unicode=''))
            g.process_keyboard_events()
        self.assertTrue(g.get_dashboard().is_on_alarm)
        press(keys['f'], pygame.KSCAN_F)
        self.assertFalse(g.get_dashboard().is_on_alarm, 'F -> alarm off')
        press(keys['e'], pygame.KSCAN_E)
        self.assertTrue(g.my_car.engine, 'E -> engine on')
        press(keys['s'], pygame.KSCAN_S)
        self.assertTrue(g.get_dashboard().is_on_alarm, 'S -> alarm on')
        x0 = g.my_car.sprite.rect.left
        press(pygame.K_LEFT, pygame.KSCAN_LEFT)
        g.move_horizontally()
        self.assertLess(g.my_car.sprite.rect.left, x0, 'arrows still work')

    def test_us_layout(self):
        self.check_layout({'f': pygame.K_f, 'e': pygame.K_e, 's': pygame.K_s})

    def test_ru_layout(self):
        self.check_layout({'f': ord('а'), 'e': ord('у'), 's': ord('ы')})


if __name__ == '__main__':
    unittest.main()
