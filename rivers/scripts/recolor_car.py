"""
Перекраска спрайта машины: кузов (основной цвет) в заданный цвет с сохранением теней,
плюс светлая обводка по силуэту - чтобы машина была контрастной на сером фоне
(в том числе при дальтонизме: заметность определяет разница яркости, а не оттенок).

python3 scripts/recolor_car.py --input assets/sprites/gaz24/body_orig.png --output assets/sprites/gaz24/body.png
"""
import argparse
import collections

import numpy as np
import pygame


def luma(rgb):
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--color", default="150,0,0", help="новый цвет кузова R,G,B")
    parser.add_argument("--outline-color", default="255,255,255")
    parser.add_argument("--outline-width", type=int, default=10, help="в пикселях исходной картинки")
    parser.add_argument("--tolerance", type=float, default=60, help="насколько пиксель может отличаться от цвета кузова")
    args = parser.parse_args()

    img = pygame.image.load(args.input)
    rgb = pygame.surfarray.array3d(img).astype(np.float64)
    alpha = pygame.surfarray.array_alpha(img).astype(np.float64)
    opaque = alpha > 128

    # цвет кузова - самый частый непрозрачный цвет
    body = np.array(collections.Counter(map(tuple, rgb[opaque].astype(int))).most_common(1)[0][0], dtype=np.float64)
    target = np.array([int(x) for x in args.color.split(',')], dtype=np.float64)
    near = (np.linalg.norm(rgb - body, axis=2) < args.tolerance) & (alpha > 0)
    # сохраняем тени и блики: яркость пикселя относительно цвета кузова
    k = (luma(rgb) / max(luma(body), 1))[..., None]
    rgb[near] = np.clip(target * k, 0, 255)[near]

    # обводка по силуэту: расширяем непрозрачную область кругом радиуса outline_width
    r = args.outline_width
    grown = np.zeros_like(opaque)
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                grown |= np.roll(np.roll(opaque, dx, axis=0), dy, axis=1)
    ring = grown & ~opaque
    rgb[ring] = np.array([int(x) for x in args.outline_color.split(',')], dtype=np.float64)
    alpha[ring] = 255

    out = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    pygame.surfarray.blit_array(out, rgb.astype(np.uint8))
    pygame.surfarray.pixels_alpha(out)[:] = alpha.astype(np.uint8)
    pygame.image.save(out, args.output)
    print("body color {} -> {}, recolored {} px, outline {} px, written {}".format(
        tuple(body.astype(int)), tuple(target.astype(int)), int(near.sum()), int(ring.sum()), args.output))


if __name__ == "__main__":
    main()
