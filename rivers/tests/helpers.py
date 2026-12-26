"""
Общая обвязка тестов rivers: игра без окна и без звуковой карты.

Запуск всех тестов (из каталога rivers, в venv проекта, ~35 с):
    cd rivers && ../venv/bin/python -m pytest tests
Один файл или тест:
    cd rivers && ../venv/bin/python -m pytest tests/test_reverse.py
    cd rivers && ../venv/bin/python -m pytest tests/test_map_parts.py -k hospital
Без pytest тоже работают:
    cd rivers && ../venv/bin/python -m unittest discover -s tests -t .
"""
import os
import sys
import time
import random
import threading
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

RIVERS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_DIR = os.path.dirname(RIVERS_DIR)
# rivers.py должен находиться раньше пакета rivers/ из корня репозитория
if sys.path[0] != RIVERS_DIR:
    sys.path.insert(0, RIVERS_DIR)
if REPO_DIR not in sys.path:
    sys.path.append(REPO_DIR)
os.chdir(RIVERS_DIR)

import pygame  # noqa: E402

V2_ENGINE_FOLDER = os.path.join(RIVERS_DIR, 'assets/sounds/racing_v8_67cam')


class FakeEngine:
    """Простая модель двигателя вместо звука: скорость 1..limit, шаг 0.1 за tick()."""
    def __init__(self, log, folder, limit, sounds, *a, **k):
        self.limit = limit
        self.speed = 0
        self.dir = 0
        self.running = False

    def start_play_stream(self):
        self.running = True
        self.speed = 1
        self.dir = 0

    def stop_engine(self):
        self.running = False
        self.speed = 0

    def set_idling_state(self):
        self.speed = 1 if self.running else 0
        self.dir = 0

    def increase_speed(self):
        if self.dir != 1:
            self.dir = 1
            return True
        return False

    def decrease_speed(self):
        if self.dir != -1:
            self.dir = -1
            return True
        return False

    def get_current_speed(self):
        return round(self.speed, 2) if self.running else 0

    def update_speed(self):
        pass

    def tick(self):
        if self.running:
            self.speed = min(self.limit, max(1, self.speed + 0.1 * self.dir))


class FakeStream:
    """Вместо звуковой карты: поток не запускается, синтез вызывается из тестов (render()).
    Все созданные потоки собираются в FakeStream.created - так можно считать, сколько их играет."""
    created = []

    def __init__(self, parent, *a, **k):
        self.parent = parent
        self.stop = False
        self.buf = None
        FakeStream.created.append(self)

    def start_stream(self):
        pass

    def is_alive(self):
        return not self.stop

    def join(self, *a):
        pass

    def set_audio_buffer(self, b):
        self.buf = b

    def get_audio_buffer(self):
        return self.buf

    @staticmethod
    def alive_count():
        return sum(1 for s in FakeStream.created if not s.stop)


class GameTestCase:
    """Примесь к unittest.TestCase: создаёт игру без окна.
    engine='fake' - простая модель двигателя, 'v2' - настоящий синтез v2 с FakeStream."""
    engine = 'fake'

    def setUp(self):
        self._patches = [mock.patch('time.sleep', lambda x: None)]
        import pyaudio_wrapper
        import engine_sound
        import vehicles
        FakeStream.created = []
        self._patches += [mock.patch.object(pyaudio_wrapper, 'PyAudioRenderStream', FakeStream),
                          mock.patch.object(pyaudio_wrapper, 'PyAudioStreamWrapper', FakeStream),
                          mock.patch.object(engine_sound, 'PyAudioStreamWrapper', FakeStream)]
        if self.engine == 'fake':
            self._patches.append(mock.patch.object(vehicles, 'create_engine_sound', FakeEngine))
        for p in self._patches:
            p.start()
        pygame.display.init()
        pygame.font.init()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()

    def make_game(self, *extra_args, seed=0, silent=False):
        import rivers
        random.seed(seed)
        argv = ['rivers.py', '--width', '1900', '--height', '1000', '--car-sprite-folder', 'assets/sprites/gaz24',
                '--bridge-width', '900', '--max-car-speed-limit', '5', '--granny-heart-attack-probability', '0']
        if self.engine == 'v2':
            argv += ['--engine-audio-folder', V2_ENGINE_FOLDER]
        if silent:
            argv.append('--silent')
        with mock.patch.object(sys, 'argv', argv + list(extra_args)):
            args = rivers.parse_args()
        g = rivers.TRiverGame(args)
        g.draw_game_intro = lambda *a: None
        g.init_game_loop()
        return g

    # ---- один кадр игрового цикла (как в TRiverGame.game_loop, без clock.tick)
    def frames(self, g, n=1, collisions=True):
        for _ in range(n):
            g.process_wheel_events()
            g.process_keyboard_events()
            g.move_horizontally()
            if not g.game_paused:
                g.change_obstacle_positions()
            g.update_reverse_sound()
            g.update_roadside_sound()
            if collisions:
                g.check_all_collisions()
            g.redraw_all()
            self.render(g)

    def render(self, g):
        """50 мс звука двигателя (или шаг модели двигателя) на кадр."""
        es = g.my_car.engine_sound
        if isinstance(es, FakeEngine):
            es.tick()
        elif g.my_car.engine and hasattr(es, 'render_frames'):
            es.render_frames(2205)

    def key(self, g, k, up=False, scancode=0, n_frames=1):
        pygame.event.post(pygame.event.Event(pygame.KEYUP if up else pygame.KEYDOWN, key=k, mod=0,
                                             unicode='', scancode=scancode))
        self.frames(g, n_frames)

    @staticmethod
    def attach_fake_wheel(g):
        """Руль 'подключён': событий нет, руль по центру, педали отпущены."""
        w = g.racing_wheel
        w.device = object()
        w.read_wheel_events = lambda: None
        w.raw_angle = w.center
        return w

    @staticmethod
    def put_stop(g, part, generate):
        """Заменить остановку участка (generate(part) вызывает part.generate_*)."""
        part.remove_car_stop()
        generate(part)
        g.sprites.update_spites(part)

    @staticmethod
    def stand_at(g, part):
        g.my_car.sprite.rect.center = (int(part.car_stop.rect.centerx), int(part.car_stop.rect.centery))
