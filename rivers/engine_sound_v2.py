"""
Звук двигателя, версия 2.

Двигатель собирается из нескольких слоёв (layers), например "engine" (EngB, сам мотор)
и "exhaust" (ExhL, выхлоп, стерео). Каждый слой - набор петель (loop), записанных
на постоянных оборотах (например, 1200, 1497, ... 4999 rpm).

Внутреннее состояние двигателя - непрерывная "позиция" pos по петлям первого слоя:
от 0 (холостой ход, первая петля) до max_pos (петля с max_rpm, верхние петли не играются).
Газ плавно увеличивает pos, отпущенная педаль - плавно уменьшает.

На каждом звуковом блоке:
  * обороты rpm = кусочно-линейная интерполяция rpm петель первого слоя по pos;
  * в каждом слое звучат две соседние по rpm петли, смешанные равномощным кроссфейдом (cos/sin);
  * каждая петля проигрывается со скоростью rpm / rpm_петли, т.е. её высота тона
    точно соответствует текущим оборотам, поэтому переход между петлями не слышен как ступенька;
  * слои складываются со своими громкостями. Если петли разных слоёв на одних оборотах
    имеют одинаковую длину (записаны одновременно), они остаются синхронными.

Вывод - стерео; моно-петли звучат по центру.
Скорость в игре (get_current_speed) линейно зависит от pos: от idle_speed до limit_speed.

Формат audio_props.json - см. assets/sounds/racing_v8_67cam/audio_props.json
(вместо "layers" можно указать один список "rpm_samples" - тогда слой один).
Прослушать без игры: python3 engine_sound_v2.py --folder assets/sounds/racing_v8_67cam --output /tmp/engine.wav
"""
import os
import math
import argparse

import numpy as np

from engine_state import TEngineState
from engine_sound import read_engine_props, load_side_sounds

OUTPUT_FRAME_RATE = 44100
OUTPUT_CHANNELS = 2
LOOP_CROSSFADE_SEC = 0.02


def _load_loop(path, frame_rate):
    """Возвращает массив (n, OUTPUT_CHANNELS) float32 со сглаженным швом петли."""
    import librosa
    y, sr = librosa.load(path, sr=None, mono=False)
    if sr != frame_rate:
        y = librosa.resample(y=y, orig_sr=sr, target_sr=frame_rate)
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 1:
        y = np.stack([y] * OUTPUT_CHANNELS)
    elif y.shape[0] != OUTPUT_CHANNELS:
        y = np.stack([y.mean(axis=0)] * OUTPUT_CHANNELS)
    y = np.ascontiguousarray(y.T)
    # сглаживаем шов петли: хвост файла плавно перетекает в начало
    n = int(LOOP_CROSSFADE_SEC * frame_rate)
    if len(y) > 4 * n:
        fade_in = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
        head = y[:n] * fade_in + y[-n:] * (1.0 - fade_in)
        y = np.concatenate([head, y[n:-n]])
    return y


class TLoopLayer:
    """Один слой (например, мотор или выхлоп): петли на разных оборотах."""
    def __init__(self, engine_folder, layer_props, frame_rate):
        self.name = layer_props.get('name', 'engine')
        self.volume = layer_props.get('volume', 1.0)
        samples = sorted(layer_props['rpm_samples'], key=lambda x: x['rpm'])
        self.rpms = np.array([s['rpm'] for s in samples], dtype=np.float64)
        self.indices = np.arange(len(samples), dtype=np.float64)
        self.loops = [_load_loop(os.path.join(engine_folder, s['path']), frame_rate) for s in samples]
        self.loop_volumes = [s.get('volume', 1.0) for s in samples]
        self.phases = [0.0] * len(self.loops)

    def reset(self):
        self.phases = [0.0] * len(self.loops)

    def render(self, rpm, out):
        """Добавляет в out (frames, channels) звук слоя при оборотах rpm (массив на каждый кадр)."""
        pos = np.interp(rpm, self.rpms, self.indices)
        first = int(math.floor(pos.min()))
        last = min(int(math.floor(pos.max())) + 1, len(self.loops) - 1)
        for i in range(first, last + 1):
            dist = np.abs(pos - i)
            weight = np.where(dist < 1.0, np.cos(dist * (math.pi / 2)), 0.0)
            if not weight.any():
                continue
            loop = self.loops[i]
            n = len(loop)
            rate = rpm / self.rpms[i]
            read_pos = self.phases[i] + np.cumsum(rate) - rate
            self.phases[i] = (self.phases[i] + float(rate.sum())) % n
            k = np.floor(read_pos)
            frac = (read_pos - k)[:, None]
            k0 = k.astype(np.int64) % n
            k1 = (k0 + 1) % n
            values = loop[k0] * (1.0 - frac) + loop[k1] * frac
            out += (weight * (self.volume * self.loop_volumes[i]))[:, None] * values


class TEngineSoundV2:
    def __init__(self, log, engine_folder, limit_speed, sounds, frame_rate=OUTPUT_FRAME_RATE):
        self.log = log
        self.sounds = sounds
        self.frame_rate = frame_rate
        props = read_engine_props(engine_folder)
        if sounds is not None:
            load_side_sounds(engine_folder, props, sounds)

        layers_props = props.get('layers')
        if layers_props is None:
            layers_props = [{'name': 'engine', 'rpm_samples': props['rpm_samples']}]
        self._layers = [TLoopLayer(engine_folder, p, frame_rate) for p in layers_props if p.get('volume', 1.0) > 0]
        # позиция pos считается по петлям первого слоя
        self._rpms = self._layers[0].rpms
        self._indices = self._layers[0].indices
        max_rpm = props.get('max_rpm', self._rpms[-1])
        self._max_pos = float(np.interp(max_rpm, self._rpms, self._indices))
        self._volume = props.get('volume', 1.0)
        self._rise_speed = self._max_pos / props.get('rise_time_sec', 8.0)    # pos в секунду
        self._fall_speed = self._max_pos / props.get('fall_time_sec', 5.0)
        self._brake_speed = self._max_pos / props.get('brake_time_sec', 1.0)
        # размер звукового блока: больше - устойчивее к подвисаниям игры, но позже реакция на педаль
        self._frames_per_buffer = props.get('frames_per_buffer', 2048)

        self.idle_speed = 1.0
        self.limit_max_speed = limit_speed
        self._pos = 0.0
        self._direction = 0     # +1 газ, -1 сброс, 0 стабильно
        self._down_speed = self._fall_speed
        self._running = False
        self._engine_state = TEngineState.engine_stable
        self._play_stream = None
        self.log.info("engine sound v2: folder={}, layers={}, max_rpm={}, max_pos={:.2f}, limit_speed={}".format(
            engine_folder, ["{}({})".format(l.name, len(l.loops)) for l in self._layers],
            max_rpm, self._max_pos, limit_speed))

    # ---------- интерфейс, общий с TEngineSound ----------

    def set_idling_state(self):
        """Тормоз и т.п.: быстро (но не мгновенно) сбрасываем обороты до холостых."""
        if self._pos > 0:
            self._down_speed = self._brake_speed
            self._direction = -1
            self._engine_state = TEngineState.engine_decrease
        else:
            self._direction = 0
            self._engine_state = TEngineState.engine_stable

    def start_play_stream(self):
        from pyaudio_wrapper import PyAudioRenderStream
        self.log.debug('start engine sound v2')
        self.stop_engine()      # не больше одного потока звука на двигатель
        self._pos = 0.0
        self._direction = 0
        self._engine_state = TEngineState.engine_stable
        for layer in self._layers:
            layer.reset()
        self._running = True
        self._play_stream = PyAudioRenderStream(self, self.frame_rate, channels=OUTPUT_CHANNELS,
                                                frames_per_buffer=self._frames_per_buffer)
        self._play_stream.start_stream()

    def get_state(self):
        return self._engine_state

    def get_current_speed(self):
        if not self._running:
            return 0
        speed = self.idle_speed + (self.limit_max_speed - self.idle_speed) * self._pos / self._max_pos
        return round(speed, 2)

    def get_current_rpm(self):
        return float(np.interp(self._pos, self._indices, self._rpms))

    def stop_engine(self):
        self._running = False
        if self._play_stream is not None and self._play_stream.is_alive():
            self._play_stream.stop = True
            self._play_stream.join(2)
        self._play_stream = None
        self._pos = 0.0
        self._direction = 0

    def increase_speed(self):
        if self._pos < self._max_pos and self._direction != 1:
            self._direction = 1
            self._engine_state = TEngineState.engine_increase
            self.log.debug("switch to increasing state, rpm={:.0f}".format(self.get_current_rpm()))
            return True
        return False

    def decrease_speed(self):
        if self._pos > 0 and self._direction != -1:
            self._down_speed = self._fall_speed
            self._direction = -1
            self._engine_state = TEngineState.engine_decrease
            self.log.debug("switch to decreasing state, rpm={:.0f}".format(self.get_current_rpm()))
            return True
        return False

    def update_speed(self):
        pass

    # ---------- синтез ----------

    def _positions_for_block(self, frame_count):
        if self._direction > 0:
            step = self._rise_speed / self.frame_rate
        elif self._direction < 0:
            step = -self._down_speed / self.frame_rate
        else:
            step = 0.0
        pos = self._pos + step * np.arange(1, frame_count + 1, dtype=np.float64)
        np.clip(pos, 0.0, self._max_pos, out=pos)
        self._pos = float(pos[-1])
        if self._direction > 0 and self._pos >= self._max_pos:
            self._direction = 0
            self._engine_state = TEngineState.engine_stable
        elif self._direction < 0 and self._pos <= 0.0:
            self._direction = 0
            self._engine_state = TEngineState.engine_stable
        return pos

    def render_frames(self, frame_count):
        """Возвращает (frame_count, OUTPUT_CHANNELS) float32 - чередующиеся каналы для pyaudio."""
        if not self._running:
            return np.zeros((frame_count, OUTPUT_CHANNELS), dtype=np.float32)
        pos = self._positions_for_block(frame_count)
        rpm = np.interp(pos, self._indices, self._rpms)
        out = np.zeros((frame_count, OUTPUT_CHANNELS), dtype=np.float64)
        for layer in self._layers:
            layer.render(rpm, out)
        out *= self._volume
        return np.ascontiguousarray(np.clip(out, -1.0, 1.0), dtype=np.float32)


def render_test_file(folder, output, limit_speed, block=1024):
    """Офлайн-проверка: холостые 2 с, газ до упора, сброс, ещё газ и тормоз."""
    import logging
    import soundfile
    logging.basicConfig(level=logging.INFO)
    engine = TEngineSoundV2(logging.getLogger("engine_v2"), folder, limit_speed, None)
    engine._running = True
    script = [(2.0, None), (12.0, 'up'), (7.0, 'down'), (4.0, 'up'), (2.0, 'brake'), (2.0, None)]
    chunks = []
    for duration, action in script:
        if action == 'up':
            engine.increase_speed()
        elif action == 'down':
            engine.decrease_speed()
        elif action == 'brake':
            engine.set_idling_state()
        for _ in range(int(duration * engine.frame_rate / block)):
            chunks.append(engine.render_frames(block))
        print("after {} {:.1f}s: rpm={:.0f}, speed={}".format(action, duration, engine.get_current_rpm(),
                                                             engine.get_current_speed()))
    soundfile.write(output, np.concatenate(chunks), engine.frame_rate)
    print("written", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", default=os.path.join(os.path.dirname(__file__), 'assets/sounds/racing_v8_67cam'))
    parser.add_argument("--output", default="engine_v2_test.wav")
    parser.add_argument("--limit-speed", default=6, type=float)
    args = parser.parse_args()
    render_test_file(args.folder, args.output, args.limit_speed)
