"""Painted-look inventory icons for the four Rift Sigils (itemized crafts).

All four are the same kind of object, a hand-sized seal with the family's mark cut into
its face, so they read as one set. Each is made of the material its Hellrift is about:

  blood        pressed wax seal, glossy, with a lumpy edge and a drip
  iron         forged iron plate, hammered, riveted, mark still glowing from the forge
  storm        chipped slate shard, cold, with the mark and a few veins lit from inside
  quicksilver  polished silver coin with a gilt rim and a liquid sheen

The icon is built as a small height field (bevelled body, surface grain, engraved mark)
and lit from the upper left like the game's own item art, then drawn at 4x and reduced.
Everything is seeded, so the output is the same on every run.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Tuple

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

_SS = 4  # supersampling factor

_MATERIALS: Dict[str, dict] = {
    "blood": {
        "albedo": (104, 16, 20), "albedo2": (58, 8, 12), "rim": None,
        "glow": (255, 96, 60), "spec": 0.85, "shine": 26.0, "grain": 0.10, "grain_px": 9.0,
        "bevel": 7.0, "engrave": 0.55, "seed": 11,
    },
    "iron": {
        "albedo": (86, 84, 86), "albedo2": (40, 38, 40), "rim": None,
        "glow": (255, 150, 44), "spec": 0.35, "shine": 10.0, "grain": 0.30, "grain_px": 5.0,
        "bevel": 4.5, "engrave": 0.70, "seed": 23,
    },
    "storm": {
        "albedo": (62, 78, 108), "albedo2": (28, 36, 58), "rim": None,
        "glow": (140, 222, 255), "spec": 0.30, "shine": 14.0, "grain": 0.34, "grain_px": 3.5,
        "bevel": 3.5, "engrave": 0.65, "seed": 37,
    },
    "quicksilver": {
        "albedo": (182, 190, 202), "albedo2": (92, 100, 116), "rim": (206, 168, 82),
        "glow": (255, 230, 140), "spec": 1.10, "shine": 34.0, "grain": 0.05, "grain_px": 12.0,
        "bevel": 6.0, "engrave": 0.50, "seed": 53,
    },
    "coven": {
        "albedo": (54, 88, 66), "albedo2": (24, 42, 30), "rim": (96, 112, 92),
        "glow": (90, 255, 146), "spec": 0.42, "shine": 16.0, "grain": 0.28, "grain_px": 5.5,
        "bevel": 4.8, "engrave": 0.68, "seed": 67,
    },
    "aether": {
        "albedo": (110, 62, 144), "albedo2": (48, 22, 70), "rim": (208, 152, 244),
        "glow": (236, 142, 255), "spec": 0.95, "shine": 30.0, "grain": 0.12, "grain_px": 7.0,
        "bevel": 5.5, "engrave": 0.60, "seed": 83,
    },
}


def _outline(family: str, cx: float, cy: float, r: float) -> List[Tuple[float, float]]:
    """Body silhouette. Same hand-sized seal, different make."""
    rng = np.random.RandomState(_MATERIALS[family]["seed"])
    pts: List[Tuple[float, float]] = []
    if family == "blood":
        # Pressed wax: round, with soft lobes where it squeezed out.
        ph = rng.uniform(0.0, math.tau, 3)
        for i in range(180):
            a = math.tau * i / 180.0
            k = 1.0 + 0.045 * math.sin(5 * a + ph[0]) + 0.035 * math.sin(8 * a + ph[1]) + 0.02 * math.sin(13 * a + ph[2])
            pts.append((cx + r * 0.97 * k * math.cos(a), cy + r * 0.97 * k * math.sin(a)))
    elif family == "iron":
        # Forged plate: octagon with slightly uneven chamfers.
        for i in range(8):
            a = math.tau * (i + 0.5) / 8.0
            k = 1.04 + rng.uniform(-0.03, 0.03)
            pts.append((cx + r * k * math.cos(a), cy + r * k * math.sin(a)))
    elif family == "storm":
        # Slate shard: a rough, chipped, slightly tall polygon.
        n = 11
        for i in range(n):
            a = math.tau * i / n + rng.uniform(-0.10, 0.10)
            k = rng.uniform(0.86, 1.08)
            pts.append((cx + r * 0.96 * k * math.cos(a), cy + r * 1.04 * k * math.sin(a)))
    elif family == "coven":
        # Carved bone-and-jade talisman: tall notched hexagon.
        for i in range(6):
            a = math.tau * i / 6.0 - math.pi / 2.0
            k = 1.06 if (i % 3 == 0) else 0.96
            pts.append((cx + r * k * math.cos(a), cy + r * 1.04 * k * math.sin(a)))
    elif family == "aether":
        # Faceted arcane prism: 8-point bevelled star-diamond.
        for i in range(8):
            a = math.tau * i / 8.0 - math.pi / 2.0
            k = 1.08 if (i % 2 == 0) else 0.92
            pts.append((cx + r * k * math.cos(a), cy + r * k * math.sin(a)))
    else:
        # Struck coin: a true circle.
        for i in range(180):
            a = math.tau * i / 180.0
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _arr(img: Image.Image) -> np.ndarray:
    return np.asarray(img, dtype=np.float32) / 255.0


def _blur(img: Image.Image, radius: float) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(radius))


def _noise(size: int, px: float, seed: int) -> np.ndarray:
    rng = np.random.RandomState(seed)
    raw = Image.fromarray(rng.randint(0, 256, (size, size)).astype(np.uint8), "L")
    n = _arr(_blur(raw, px))
    lo, hi = float(n.min()), float(n.max())
    return (n - lo) / max(1e-6, hi - lo)  # 0..1


def render_sigil_icon(
    family: str,
    emblem_shape: str,
    draw_glyph: Callable[[ImageDraw.ImageDraw, str, float, float, float, tuple, tuple], None],
    out_size: int = 98,
) -> Image.Image:
    mat = _MATERIALS[family]
    size = out_size * _SS
    cx, cy = size / 2.0, size / 2.0 - 1.0 * _SS
    r = size * 0.385
    seed = mat["seed"]

    # --- masks -----------------------------------------------------------------------
    body_img = Image.new("L", (size, size), 0)
    bd = ImageDraw.Draw(body_img)
    bd.polygon(_outline(family, cx, cy, r), fill=255)
    if family == "blood":
        # A drip that ran before the wax set.
        dx = cx + r * 0.42
        bd.rounded_rectangle((dx - r * 0.10, cy + r * 0.55, dx + r * 0.10, cy + r * 1.16), radius=int(r * 0.10), fill=255)
        bd.ellipse((dx - r * 0.14, cy + r * 0.98, dx + r * 0.14, cy + r * 1.24), fill=255)
    body_img = _blur(body_img, 0.6 * _SS).point(lambda v: 255 if v >= 128 else 0)
    body = _arr(body_img)

    glyph_img = Image.new("L", (size, size), 0)
    gd = ImageDraw.Draw(glyph_img)
    draw_glyph(gd, emblem_shape, cx, cy, r * 0.46, 255, 255)
    # An engraved ring around the mark ties the four together as seals.
    ring_w = max(2, int(round(r * 0.055)))
    gd.ellipse((cx - r * 0.74, cy - r * 0.74, cx + r * 0.74, cy + r * 0.74), outline=255, width=ring_w)
    if family == "storm":
        # Hairline veins running out from the mark to the chipped edge.
        rng = np.random.RandomState(seed + 1)
        for a0 in (0.6, 2.5, 4.4):
            x, y, a = cx + r * 0.74 * math.cos(a0), cy + r * 0.74 * math.sin(a0), a0
            for _ in range(5):
                a += rng.uniform(-0.6, 0.6)
                nx, ny = x + r * 0.10 * math.cos(a), y + r * 0.10 * math.sin(a)
                gd.line([(x, y), (nx, ny)], fill=200, width=max(1, _SS // 2))
                x, y = nx, ny
    glyph_img = ImageChops.multiply(glyph_img, body_img)
    glyph = _arr(_blur(glyph_img, 0.5 * _SS))

    # --- height field ------------------------------------------------------------------
    bevel = _arr(_blur(body_img, mat["bevel"] * _SS))
    height = np.clip((bevel - 0.5) * 2.0, 0.0, 1.0) ** 0.7        # rounded shoulder, flat-ish face
    if family == "quicksilver":
        # Raised rim of a struck coin.
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        d = np.hypot(xx - cx, yy - cy) / r
        height += 0.22 * np.exp(-((d - 0.88) / 0.05) ** 2)
    if family == "blood":
        # The seal matrix pressed the middle down and left a fat raised lip.
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        d = np.hypot(xx - cx, yy - cy) / r
        height += 0.16 * np.exp(-((d - 0.86) / 0.09) ** 2) - 0.10 * np.clip(1.0 - d / 0.78, 0.0, 1.0) ** 0.5
    grain = _noise(size, mat["grain_px"] * _SS / 2.0, seed + 2)
    fine = _noise(size, 0.8 * _SS, seed + 3)
    height += mat["grain"] * 0.22 * (grain - 0.5) + mat["grain"] * 0.05 * (fine - 0.5)
    height -= mat["engrave"] * 0.20 * _arr(_blur(glyph_img, 1.1 * _SS))

    if family == "iron":
        # Four domed rivets at the corners of the plate.
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        for a in (math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
            rx, ry = cx + r * 0.80 * math.cos(a), cy + r * 0.80 * math.sin(a)
            d = np.hypot(xx - rx, yy - ry) / (r * 0.10)
            height += 0.55 * np.clip(1.0 - d * d, 0.0, 1.0)

    # --- lighting ----------------------------------------------------------------------
    gy, gx = np.gradient(height * (size * 0.16))
    nz = np.ones_like(gx)
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + nz * nz)
    nx_, ny_, nz_ = -gx * inv, -gy * inv, nz * inv
    lx, ly, lz = -0.52, -0.62, 0.59                      # upper-left key light
    diff = np.clip(nx_ * lx + ny_ * ly + nz_ * lz, 0.0, 1.0)
    hx, hy, hz = lx, ly, lz + 1.0
    hl = math.sqrt(hx * hx + hy * hy + hz * hz)
    spec = np.clip(nx_ * hx / hl + ny_ * hy / hl + nz_ * hz / hl, 0.0, 1.0) ** mat["shine"] * mat["spec"]
    rimlight = np.clip(nx_ * 0.6 + ny_ * 0.7, 0.0, 1.0) ** 2 * 0.10   # faint cool bounce, lower right

    a1 = np.array(mat["albedo"], dtype=np.float32) / 255.0
    a2 = np.array(mat["albedo2"], dtype=np.float32) / 255.0
    mix = np.clip(0.35 + 0.9 * (grain - 0.5) + 0.3 * (fine - 0.5), 0.0, 1.0)[..., None]
    albedo = a2 * (1.0 - mix) + a1 * mix
    if mat["rim"] is not None:
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        d = np.hypot(xx - cx, yy - cy) / r
        gilt = np.clip((d - 0.80) / 0.04, 0.0, 1.0)[..., None]
        albedo = albedo * (1.0 - gilt) + (np.array(mat["rim"], dtype=np.float32) / 255.0) * gilt
    if family == "quicksilver":
        # Liquid sheen: a soft bright band across the face.
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        band = np.exp(-(((xx - cx) * 0.6 + (yy - cy) + r * 0.25) / (r * 0.22)) ** 2)
        spec = spec + 0.28 * band * (grain * 0.6 + 0.4)

    shade = (0.30 + 0.95 * diff)[..., None]
    ao = (0.55 + 0.45 * np.clip(bevel * 1.6 - 0.45, 0.0, 1.0))[..., None]      # darker toward the edge
    rgb = albedo * shade * ao + spec[..., None] * np.array([1.0, 0.96, 0.90], dtype=np.float32)
    rgb += rimlight[..., None] * np.array([0.55, 0.65, 0.85], dtype=np.float32)

    # Engraving: dark cut, then the family colour burning in it, with a soft halo.
    glow_c = np.array(mat["glow"], dtype=np.float32) / 255.0
    rgb *= (1.0 - 0.70 * glyph)[..., None]
    core = _arr(_blur(glyph_img, 0.35 * _SS)) ** 1.6
    halo = _arr(_blur(glyph_img, 2.6 * _SS))
    # The cut is hottest along its walls and uneven along its floor, so a filled mark reads
    # as a glowing channel instead of a flat sticker.
    walls = np.clip(_arr(_blur(glyph_img, 0.35 * _SS)) - _arr(_blur(glyph_img.filter(ImageFilter.MinFilter(2 * _SS + 1)), 0.5 * _SS)), 0.0, 1.0)
    floor = core * (0.34 + 0.40 * grain)
    rgb += glow_c * (floor + 0.70 * walls + 0.30 * halo * body)[..., None]
    rgb += np.array([1.0, 1.0, 1.0], dtype=np.float32) * (0.16 * walls ** 2)[..., None]

    # Dark painted outline just inside the silhouette.
    inner = _arr(_blur(body_img.filter(ImageFilter.MinFilter(2 * _SS + 1)), 0.6 * _SS))
    edge = np.clip(body - inner, 0.0, 1.0)[..., None]
    rgb = rgb * (1.0 - 0.72 * edge)

    # --- compose with a soft drop shadow -----------------------------------------------
    shadow = _arr(_blur(ImageChops.offset(body_img, int(1.2 * _SS), int(2.2 * _SS)), 1.8 * _SS)) * 0.55
    alpha = np.clip(body + shadow * (1.0 - body), 0.0, 1.0)
    rgb = rgb * body[..., None]
    out = np.dstack([np.clip(rgb, 0.0, 1.0), alpha])
    img = Image.fromarray((out * 255.0 + 0.5).astype(np.uint8), "RGBA")
    return img.resize((out_size, out_size), Image.Resampling.LANCZOS)


def render_socket_icon(kind: str, out_size: int = 98) -> Image.Image:
    """Offer-card icon for the socket crafts, which have nothing to do with a Hellrift's
    favoured affixes: an iron mount with an empty gem socket, so the card reads as
    "sockets" at a glance. kind = "reroll" (turning arrows) or "add" (a plus).
    """
    size = out_size * _SS
    cx, cy = size / 2.0, size / 2.0
    r = size * 0.40
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    d = np.hypot(xx - cx, yy - cy) / r

    body_img = Image.new("L", (size, size), 0)
    bd = ImageDraw.Draw(body_img)
    oct_pts = [(cx + r * 1.03 * math.cos(math.tau * (i + 0.5) / 8.0), cy + r * 1.03 * math.sin(math.tau * (i + 0.5) / 8.0)) for i in range(8)]
    bd.polygon(oct_pts, fill=255)
    body = _arr(body_img)

    mark_img = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mark_img)
    lw = max(2, int(round(r * 0.10)))
    if kind == "add":
        px, py, pr = cx + r * 0.62, cy - r * 0.62, r * 0.24
        md.line([(px - pr, py), (px + pr, py)], fill=255, width=lw)
        md.line([(px, py - pr), (px, py + pr)], fill=255, width=lw)
    else:
        # Two arcs chasing each other around the socket, each ending in an arrow head.
        box = (cx - r * 0.80, cy - r * 0.80, cx + r * 0.80, cy + r * 0.80)
        for a0 in (200.0, 20.0):
            md.arc(box, a0, a0 + 125.0, fill=255, width=lw)
            a = math.radians(a0 + 125.0)
            tx, ty = cx + r * 0.80 * math.cos(a), cy + r * 0.80 * math.sin(a)
            tang = a + math.pi / 2.0
            head = r * 0.20
            md.polygon([
                (tx + head * math.cos(tang), ty + head * math.sin(tang)),
                (tx + head * 0.7 * math.cos(a), ty + head * 0.7 * math.sin(a)),
                (tx - head * 0.7 * math.cos(a), ty - head * 0.7 * math.sin(a)),
            ], fill=255)
    mark_img = ImageChops.multiply(mark_img, body_img)
    mark = _arr(_blur(mark_img, 0.5 * _SS))

    bevel = _arr(_blur(body_img, 4.0 * _SS))
    height = np.clip((bevel - 0.5) * 2.0, 0.0, 1.0) ** 0.7
    grain = _noise(size, 5.0 * _SS / 2.0, 71)
    fine = _noise(size, 0.8 * _SS, 72)
    height += 0.07 * (grain - 0.5) + 0.015 * (fine - 0.5)
    # Raised collar around a deep round socket.
    height += 0.30 * np.exp(-((d - 0.50) / 0.07) ** 2)
    height -= 0.75 * np.clip(1.0 - d / 0.44, 0.0, 1.0) ** 0.6

    gy, gx = np.gradient(height * (size * 0.16))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    nx_, ny_, nz_ = -gx * inv, -gy * inv, inv
    lx, ly, lz = -0.52, -0.62, 0.59
    diff = np.clip(nx_ * lx + ny_ * ly + nz_ * lz, 0.0, 1.0)
    hl = math.sqrt(lx * lx + ly * ly + (lz + 1.0) ** 2)
    spec = np.clip(nx_ * lx / hl + ny_ * ly / hl + nz_ * (lz + 1.0) / hl, 0.0, 1.0) ** 14.0 * 0.45

    a1 = np.array((98, 94, 92), dtype=np.float32) / 255.0
    a2 = np.array((44, 41, 42), dtype=np.float32) / 255.0
    mix = np.clip(0.35 + 0.9 * (grain - 0.5) + 0.3 * (fine - 0.5), 0.0, 1.0)[..., None]
    albedo = a2 * (1.0 - mix) + a1 * mix
    brass = np.exp(-((d - 0.50) / 0.08) ** 2)[..., None]                       # brass collar
    albedo = albedo * (1.0 - 0.75 * brass) + (np.array((176, 138, 66), dtype=np.float32) / 255.0) * 0.75 * brass
    pit = np.clip(1.0 - d / 0.42, 0.0, 1.0)[..., None] ** 0.35                 # the hole is nearly black
    ao = (0.55 + 0.45 * np.clip(bevel * 1.6 - 0.45, 0.0, 1.0))[..., None]
    rgb = albedo * (0.30 + 0.95 * diff)[..., None] * ao + spec[..., None]
    rgb = rgb * (1.0 - 0.88 * pit)
    rgb = rgb * (1.0 - 0.6 * mark[..., None]) + (np.array((236, 204, 120), dtype=np.float32) / 255.0) * mark[..., None]

    inner = _arr(_blur(body_img.filter(ImageFilter.MinFilter(2 * _SS + 1)), 0.6 * _SS))
    rgb = rgb * (1.0 - 0.72 * np.clip(body - inner, 0.0, 1.0)[..., None])
    shadow = _arr(_blur(ImageChops.offset(body_img, int(1.2 * _SS), int(2.2 * _SS)), 1.8 * _SS)) * 0.55
    alpha = np.clip(body + shadow * (1.0 - body), 0.0, 1.0)
    out = np.dstack([np.clip(rgb * body[..., None], 0.0, 1.0), alpha])
    img = Image.fromarray((out * 255.0 + 0.5).astype(np.uint8), "RGBA")
    return img.resize((out_size, out_size), Image.Resampling.LANCZOS)
