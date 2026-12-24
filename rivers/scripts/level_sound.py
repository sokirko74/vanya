"""
Подготовка звука-петли: обрезает тишину по краям, выравнивает громкость
(чтобы начало было таким же громким, как конец) и делает шов петли незаметным.

python3 scripts/level_sound.py --input assets/sounds/rear_orig.wav --output assets/sounds/rear.wav
"""
import argparse

import numpy as np
import soundfile


def trim_silence(y, sr, threshold=0.002):
    mono = np.abs(y if y.ndim == 1 else y.mean(axis=1))
    loud = np.where(mono > threshold)[0]
    return y[loud[0]:loud[-1] + 1]


def level_volume(y, sr, window_sec=0.3, max_gain=4.0):
    """Делит сигнал на сглаженную огибающую громкости и умножает на её медиану."""
    mono = y if y.ndim == 1 else y.mean(axis=1)
    w = int(window_sec * sr)
    kernel = np.hanning(w)
    kernel /= kernel.sum()
    env = np.sqrt(np.convolve(mono ** 2, kernel, mode='same'))
    # у краёв окно захватывает "пустоту" - берём огибающую с ближайшей полной позиции
    env[:w // 2] = env[w // 2]
    env[-w // 2:] = env[-w // 2 - 1]
    target = np.median(env)
    gain = np.clip(target / np.maximum(env, 1e-6), 1.0 / max_gain, max_gain)
    return y * (gain if y.ndim == 1 else gain[:, None])


def make_loop(y, sr, crossfade_sec=0.15):
    """Хвост плавно (равномощно) перетекает в начало, хвост отрезается."""
    n = int(crossfade_sec * sr)
    t = np.linspace(0.0, 1.0, n)
    fade_in, fade_out = np.sin(t * np.pi / 2), np.cos(t * np.pi / 2)
    if y.ndim > 1:
        fade_in, fade_out = fade_in[:, None], fade_out[:, None]
    head = y[:n] * fade_in + y[-n:] * fade_out
    return np.concatenate([head, y[n:-n]])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--target-rms", type=float, default=0.12)
    parser.add_argument("--no-loop", dest='loop', default=True, action="store_false")
    parser.add_argument("--start", type=float, default=None, help="взять отрезок исходника с этой секунды")
    parser.add_argument("--end", type=float, default=None, help="... до этой секунды")
    args = parser.parse_args()

    y, sr = soundfile.read(args.input, dtype='float64')
    if args.start is not None or args.end is not None:
        y = y[int((args.start or 0) * sr): None if args.end is None else int(args.end * sr)]
    y = trim_silence(y, sr)
    y = level_volume(y, sr)
    if args.loop:
        y = make_loop(y, sr)
    y *= args.target_rms / np.sqrt((y ** 2).mean())
    peak = np.abs(y).max()
    if peak > 0.95:
        y *= 0.95 / peak
    soundfile.write(args.output, y, sr, subtype='PCM_16')
    print("written {}: {:.2f} s, peak {:.2f}".format(args.output, len(y) / sr, np.abs(y).max()))


if __name__ == "__main__":
    main()
