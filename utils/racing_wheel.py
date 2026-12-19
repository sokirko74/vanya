from evdev import list_devices, InputDevice, ecodes, InputEvent, KeyEvent
from utils.logging_wrapper import setup_logging
import json
import os
import pygame
import time
from collections import  defaultdict

JOYSTICK_CONFIGS_DIR = os.path.join(os.path.dirname(__file__), 'joystick_configs')
DEFAULT_JOYSTICK_CONFIG = 'racing_wheel'


def resolve_joystick_config_path(name_or_path):
    """Принимает путь к json-файлу или имя конфига из utils/joystick_configs (с .json или без)."""
    if name_or_path is None:
        name_or_path = DEFAULT_JOYSTICK_CONFIG
    if os.path.exists(name_or_path):
        return name_or_path
    file_name = name_or_path if name_or_path.endswith('.json') else name_or_path + '.json'
    path = os.path.join(JOYSTICK_CONFIGS_DIR, file_name)
    if not os.path.exists(path):
        raise FileNotFoundError("joystick config not found: {}".format(name_or_path))
    return path


def load_joystick_config(name_or_path=None):
    with open(resolve_joystick_config_path(name_or_path)) as inp:
        return json.load(inp)


def _code(value):
    """Код события evdev: число или имя из ecodes (например, "BTN_BASE", "ABS_WHEEL")."""
    if isinstance(value, int):
        return value
    if value not in ecodes.ecodes:
        raise ValueError("unknown evdev code name: {}".format(value))
    return ecodes.ecodes[value]


class TRacingWheel:
    # значения по умолчанию (из utils/joystick_configs/racing_wheel.json),
    # конкретный экземпляр может переопределить их своим конфигом
    right_button = 294
    left_button = 295
    right_under_wheel_button = 336
    right_pedal = 9
    left_pedal = 10
    left_hat_button_x = ecodes.ABS_HAT0X
    left_hat_button_y = ecodes.ABS_HAT0Y
    right_hat_button_x = 298
    right_hat_button_y = 299

    def __init__(self, logger, center=None, left_level=None, sound_pedals=False, angle_level_ratio=None,
                 joystick_config=None):
        """center, left_level, angle_level_ratio: если None, берутся из конфига джойстика."""
        self.logger = logger
        self.config = load_joystick_config(joystick_config)
        self.logger.info("joystick config: {}".format(resolve_joystick_config_path(joystick_config)))
        self._apply_config(self.config)
        self.raw_angle = None
        if center is not None:
            self.center = center
        if left_level is not None:
            self.left_level = left_level
        if angle_level_ratio is not None:
            self.angle_level_ratio = angle_level_ratio
        self.pressed_buttons = set()
        self.last_press_times = defaultdict(int)
        self.last_left_hat_button_time = 0
        self.right_button_time = 0

        self.sound_pedals = sound_pedals
        self.device = None
        self.init_device()

    def _apply_config(self, cfg):
        self.device_name = cfg.get('device_name')
        steering = cfg['steering']
        self.steering_type = _code(steering.get('type', 'EV_ABS'))
        self.steering_code = _code(steering['code'])
        self.center = steering.get('center', 0)
        self.angle_level_ratio = steering.get('angle_level_ratio', 30)

        self.right_pedal = _code(cfg['right_pedal']['code'])
        self.right_pedal_type = _code(cfg['right_pedal'].get('type', 'EV_ABS'))
        self.right_level = cfg['right_pedal'].get('threshold', 0)
        self.left_pedal = _code(cfg['left_pedal']['code'])
        self.left_pedal_type = _code(cfg['left_pedal'].get('type', 'EV_ABS'))
        self.left_level = cfg['left_pedal'].get('threshold', 0)

        self.left_button = _code(cfg['left_button']['code'])
        self.right_button = _code(cfg['right_button']['code'])
        self.right_under_wheel_button = _code(cfg['right_under_wheel_button']['code'])

        self.left_hat_button_x, self.left_hat_button_y = [_code(c) for c in cfg['left_hat']['codes']]
        self.right_hat_button_x, self.right_hat_button_y = [_code(c) for c in cfg['right_hat']['codes']]
        self.button_repeat_interval = cfg.get('button_repeat_interval_sec', 4)

    def init_device(self):
        joysticks = [InputDevice(p) for p in list_devices()]
        if self.device_name is not None:
            joysticks = [d for d in joysticks if self.device_name in d.name]
        if len(joysticks) > 0:
            self.device = joysticks[0]
            self.logger.info("use input device {} ({})".format(self.device.path, self.device.name))
            self.read_wheel_events()
        else:
            self.logger.error("no racing wheel found (device_name={})".format(self.device_name))
            self.device = None

    def save_wheel_center(self):
        if self.raw_angle is not None:
            self.logger.info("set wheel center to {}".format(self.raw_angle))
            self.center = self.raw_angle

    def forget_buttons(self):
        self.pressed_buttons.clear()

    def is_attached(self):
        return self.device is not None

    def read_one_event(self):
        if self.is_attached():
            for i in range(3):
                try:
                    return self.device.read_one()
                except (OSError, AttributeError) as exp:
                    self.logger.error(type(exp))
                    self.logger.error('wait 0.3 and try initialize one more time')
                    time.sleep(0.3)
                    self.init_device()

    def _key_is_pressed(self, event: InputEvent, key_code):
        check_type = event.type == ecodes.EV_ABS or event.type == ecodes.EV_KEY
        check_down = event.value != 0
        #print(event)

        if check_type and (event.code == key_code) and check_down:
            #tm = time.time()
            tm = event.sec
            last_time = self.last_press_times[key_code]
            if tm - last_time > self.button_repeat_interval:
                self.logger.debug('last time={} , time ={}'.format(last_time, tm))
                self.last_press_times[key_code] = tm
                return True
        return False

    def _key_is_up(self, event: InputEvent, key_code):
        if key_code in self.pressed_buttons:
            check_type = event.type == ecodes.EV_ABS or event.type == ecodes.EV_KEY
            check_up = event.value == 0
            return check_type and (event.code == key_code) and check_up
        else:
            return False

    def _left_hat_is_pressed(self, event):
        return self._key_is_pressed(event, self.left_hat_button_x) or \
            self._key_is_pressed(event, self.left_hat_button_y)

    def left_hat_was_pressed(self):
        for k in [self.left_hat_button_x, self.left_hat_button_y]:
            if k in self.pressed_buttons:
                self.pressed_buttons.remove(k)
                return True
        return False

    def right_hat_was_pressed(self):
        for k in [self.right_hat_button_x, self.right_hat_button_y]:
            if k in self.pressed_buttons:
                self.pressed_buttons.remove(k)
                return True
        return False

    def _right_hat_is_pressed(self, event):
        return self._key_is_pressed(event, self.right_hat_button_x) or \
        self._key_is_pressed(event, self.right_hat_button_y)

    def _left_small_button_is_pressed(self, event):
        return self._key_is_pressed(event, self.left_button)

    def _right_under_wheel_button_is_pressed(self, event):
        return self._key_is_pressed(event, self.right_under_wheel_button)

    def _right_small_button_is_pressed(self, event):
        return self._key_is_pressed(event, self.right_button)

    def read_wheel_events(self):
        event = self.read_one_event()

        while event is not None:
            #if event.code != 0:
            #    self.logger.info("{}".format(event))
            if self._left_hat_is_pressed(event):
                self.logger.info("left_hat_button event.code={}".format(event.code))
                self.pressed_buttons.add(self.left_hat_button_x)
            elif self._right_hat_is_pressed(event):
                self.logger.info("right_hat_button event.code={} time={}".format(
                    event.code, event.sec))
                self.pressed_buttons.add(self.right_hat_button_x)
            elif event.type == self.steering_type and event.code == self.steering_code:
                self.raw_angle = event.value
                #self.logger.info("abs_wheel value={}, center={}".format(self.raw_angle, self.center))
            if  self._right_under_wheel_button_is_pressed(event):
                self.logger.info("right under wheel button is pressed")
                self.pressed_buttons.add(self.right_under_wheel_button)
            elif self._left_small_button_is_pressed(event):
                self.logger.info("left small button is pressed")
                self.pressed_buttons.add(self.left_button)
            elif self._key_is_up(event, self.left_button):
                self.pressed_buttons.remove(self.left_button)
            elif self._right_small_button_is_pressed(event):
                self.logger.info("right small button is pressed")
                self.pressed_buttons.add(self.right_button)
            elif event.type == self.left_pedal_type and event.code == self.left_pedal:
                if event.value > self.left_level:
                    self.logger.info("left pedal {}".format(event.value))
                    self.pressed_buttons.add(self.left_pedal)
                else:
                    self.forget_key(self.left_pedal)
                #self.logger.info("left_pedal value={} {} level={}".format(event.value, self.pressed_buttons, self.left_level))
            elif event.type == self.right_pedal_type and event.code == self.right_pedal:
                if event.value > self.right_level:
                    self.logger.info("right_pedal: {}".format(event.value))
                    self.pressed_buttons.add(self.right_pedal)
                else:
                    self.forget_key(self.right_pedal)
                #self.logger.info("right_pedal value={} {}".format(event.value, self.pressed_buttons))
            event = self.read_one_event()

    def is_left_pedal_pressed(self):
        return self.left_pedal in self.pressed_buttons

    def is_right_pedal_pressed(self):
        return self.right_pedal in self.pressed_buttons

    def forget_key(self, key):
        if key in self.pressed_buttons:
            self.pressed_buttons.remove(key)

    def get_wheel_angle(self):
        if self.raw_angle is not None:
            return int((self.raw_angle - self.center) / self.angle_level_ratio)

    def test(self):
        run = True
        self.sound_pedals = True
        self.level = 40
        print("aaa")
        pygame.display.init()
        pygame.mixer.init()
        while run:
            self.read_wheel_events()
            #   print ("aaa")
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    run = False
                if event.type == pygame.K_ESCAPE:
                    run = False
            time.sleep(0.2)
            pygame.event.pump()


if __name__ == "__main__":
    logger = setup_logging("test_wheel")
    wheel = TRacingWheel(logger, 1000, sound_pedals=True)
    wheel.test()
