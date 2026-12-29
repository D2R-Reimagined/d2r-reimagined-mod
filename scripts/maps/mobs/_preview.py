"""Draw a creature's own pictures as PNG sheets, to judge them before the game does.

    C:/Python314/python.exe scripts/maps/mobs/_preview.py <key> [art name ...] --out <folder> [--ticks 0,5,10]
    C:/Python314/python.exe scripts/maps/mobs/_preview.py --look <stock effect> --out <folder>

The first writes <key>_<name>.png for each drawn piece of ART: one column per tick, on a dark and on a light
floor, seen from the game's camera with +z (ahead) towards the lower left and a hero-sized post for scale. It
is close, not exact: no bloom, no lighting. Stock effects cannot be drawn, because their motion is compiled.
--look shows a stock effect's textures and gradients instead, which tells what it is made of.
"""
import argparse
import math
import os
from pathlib import Path
import sys

FLOORS = ((38, 34, 31), (150, 132, 104))
SIDE = 300                  # pixels of one view


def camera(points):
    """HD units -> (right, down) in HD units, for a camera that looks down 50 degrees from the south."""
    import numpy as np
    x, y, z = (np.asarray(points, float)[..., i] for i in range(3))
    right, away = (x - z) / 2 ** .5, -(x + z) / 2 ** .5
    pitch = math.radians(50)
    return np.stack([right, -(away * math.sin(pitch) + y * math.cos(pitch))], -1)


def cards_of(art, _art):
    import numpy as np
    if isinstance(art, _art.Blade) or getattr(art, 'cards', ()):
        return [np.array(c) for c in _art._cards(art)]
    r = art.reach
    return [np.array([(s * r, 0, t * r, (s + 1) / 2, (t + 1) / 2) for t in (-1, 1) for s in (-1, 1)])]


def draw(art, tick, reach, floor, parts, _art):
    """One view."""
    import numpy as np
    value, cover, table, ramp = parts
    life, out = getattr(art, 'lasts', _art.LIFE), getattr(art, 'out', 0)
    view = np.ones((SIDE, SIDE, 3)) * floor
    ys, xs = np.mgrid[0:SIDE, 0:SIDE]
    here = np.stack([(xs + .5) / SIDE * 2 - 1, (ys + .5) / SIDE * 2 - 1], -1) * reach
    post = camera([(-.55 * reach, 0, .55 * reach), (-.55 * reach, 5.8, .55 * reach)])      # beside it, on the floor
    view[(abs(here[..., 0] - post[0][0]) < .5) & (here[..., 1] < post[0][1]) & (here[..., 1] > post[1][1])] = (90, 110, 150)
    if tick >= life:
        return view
    fade = min(1, tick / art.fade) if getattr(art, 'fade', 0) else 1
    fade *= min(1, (life - tick) / out) if out else 1
    solid = getattr(art, 'solid', not isinstance(art, _art.Blade))
    flow = getattr(art, 'flow', (0, 0))
    height = getattr(art, 'height', None) or 0
    row = min(int(tick / life * _art.ROWS * len(table)), len(table) - 1)
    cards = sorted(cards_of(art, _art), key=lambda c: (c[:, 0] + c[:, 2]).mean())       # far ones first
    # The game draws a card as two triangles, and each of them places its picture on its own.
    for card in (c[list(corners)] for c in cards for corners in ((0, 1, 2), (3, 2, 1))):
        a, b, c = camera(card[:, :3] + (0, height, 0))
        grid = np.stack([b - a, c - a], -1)
        if abs(np.linalg.det(grid)) < 1e-6:
            continue
        s, t = np.moveaxis((here - a) @ np.linalg.inv(grid).T, -1, 0)
        inside = (s >= 0) & (t >= 0) & (s + t < 1)
        u, v = (card[0, k] + s * (card[1, k] - card[0, k]) + t * (card[2, k] - card[0, k]) for k in (3, 4))
        def at(image, u, v):
            return image[(v * image.shape[0]).astype(int) % image.shape[0], (u * image.shape[1]).astype(int) % image.shape[1]]
        bright = at(value, u - flow[0] * tick / life, v - flow[1] * tick / life) * at(table[row:row + 1], u, v * 0)
        alpha = np.clip(at(cover, u, v) * fade * (1 if solid else bright), 0, 1) * inside
        color = ramp[np.clip(bright * 255, 0, 255).astype(int)]
        view = view * (1 - alpha[..., None]) + color * alpha[..., None]
    return view


def sheet(rows, path, labels=()):
    import numpy as np
    from PIL import Image, ImageDraw
    image = Image.fromarray(np.vstack([np.hstack(r) for r in rows]).clip(0, 255).astype(np.uint8))
    pen = ImageDraw.Draw(image)
    for x, y, text in labels:
        pen.text((x + 5, y + 4), text, fill=(255, 255, 255), stroke_width=1, stroke_fill=(0, 0, 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    print(path)


def look(effect, folder):
    import numpy as np
    from PIL import Image
    from d2rr import texture
    from warden_fx import particles
    raw = (particles.BASE_DATA / f'hd/vfx/particles/{effect}.particles').read_bytes()
    names = list(dict.fromkeys(s for s in particles.extract_particle_strings(raw) if s.lower().endswith('.texture')))
    tiles, labels = [], []
    for name in names:
        try:
            data = np.asarray(texture.D2RTexture.read(str(particles.BASE_DATA / name[5:])).decode())
            image = Image.fromarray(data.astype(np.uint8)).convert('RGBA')
        except Exception as e:      # a format the encoder does not know
            print(f'{name}: {e}')
            continue
        back = Image.new('RGBA', (SIDE, SIDE), (60, 60, 60, 255))
        image = image.resize((SIDE, SIDE if image.height * 6 > image.width else 60))
        half = image.crop((0, 0, SIDE, image.height))
        half.putalpha(255)          # the plain numbers: alpha is often a mask of its own
        back.paste(half, (0, 20))
        labels.append(((len(tiles) % 5) * SIDE, len(tiles) // 5 * SIDE, Path(name).stem))
        tiles.append(np.asarray(back.convert('RGB'), float))
    while len(tiles) % 5:
        tiles.append(np.zeros((SIDE, SIDE, 3)))
    sheet([tiles[i:i + 5] for i in range(0, len(tiles), 5)], folder / (effect.rsplit('/', 1)[-1] + '.png'), labels)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('names', nargs='*')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--ticks', default='')
    parser.add_argument('--look')
    args = parser.parse_args()
    sys.path.insert(0, os.environ.get('D2RR_MODELS') or 'C:/dev/d2r/d2rr-models')
    if args.look:
        return look(args.look, args.out)
    import mobs
    import numpy as np
    from mobs import _art
    creature = mobs.load(args.names[0])
    for name, art in creature.ART.items():
        if args.names[1:] and name not in args.names[1:]:
            continue
        if not hasattr(art, 'ramp'):
            print(f'{name}: a {type(art).__name__} has no picture to draw')
            continue
        life = getattr(art, 'lasts', _art.LIFE)
        ticks = [int(t) for t in args.ticks.split(',')] if args.ticks else [round(life * f) for f in (.02, .1, .25, .5, .75, .95)]
        stops, colors = zip(*((t, tuple(bytes.fromhex(c))) for t, c in art.ramp))
        ramp = np.stack([np.interp(np.linspace(0, 1, 256), stops, [c[i] for c in colors]) for i in range(3)], -1)
        parts = (*_art.paint(art), _art.times(art), ramp)
        corners = camera(np.vstack([c[:, :3] for c in cards_of(art, _art)]))
        reach = max(np.abs(corners).max() * 1.15, 5)
        sheet([[draw(art, t, reach, floor, parts, _art) for t in ticks] for floor in FLOORS],
              args.out / f'{creature.key}_{name}.png', [(i * SIDE, 0, f'{name}  tick {t}') for i, t in enumerate(ticks)])


if __name__ == '__main__':
    sys.path[0] = str(Path(__file__).resolve().parents[1])
    main()
