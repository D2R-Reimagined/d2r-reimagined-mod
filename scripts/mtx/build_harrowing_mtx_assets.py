"""Build Season 1 (Harrowing / Halloween) supporter MTX HD overlay assets.

Generates:
  1. Private recolored RGBA gradient ramps + redirected PopcornFX .particles files under
     d2r-reimagined-mod/data/hd/vfx/{textures,particles}/mtx_harrowing/
  2. Three HD OverlayDefinition JSONs under d2r-reimagined-mod/data/hd/overlays/common/:
       - mtx_harrowing_aura.json      ($10 Harrowing Soldier     - subtle spooky skull-mist shroud)
       - mtx_harrowing_footsteps.json ($25 Harrowing Legionnaire - spectral footprints + rising mini-ghosts)
       - mtx_harrowing_wisp.json      ($50 Harrowing Praetorian  - Harrowing Wings originating from the upper back)
  3. Append-only overlay rows in d2r-reimagined-mod/source/tables/overlay.json (idempotent).

Run from repo root or workspace root:
  python d2r-reimagined-mod/scripts/mtx/build_harrowing_mtx_assets.py
"""
from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path

import numpy as np

WORKSPACE = Path(__file__).resolve().parents[3]
VANILLA = WORKSPACE / "base-files" / "data" / "data"
MOD_ROOT = WORKSPACE / "d2r-reimagined-mod"
MOD_DATA = MOD_ROOT / "data"
OVERLAY_TABLE = MOD_ROOT / "source" / "tables" / "overlay.json"

RGBA_HEADER = 44


# ---------------------------------------------------------------------------
# PopcornFX particle string redirection & RGBA texture ramp recoloring
# ---------------------------------------------------------------------------

def redirect_particle_strings(source: bytes, replacements: dict[str, str]) -> bytes:
    """Rewrite exact strings in a baked PopcornFX .particles file string table."""
    magic, version, build = struct.unpack_from("<3I", source, 0)
    if (magic, version, build) != (0xCA000B11, 0x01050902, 8000):
        raise ValueError(f"Unsupported .particles container header: {(hex(magic), hex(version), build)}")
    strings_offset = struct.unpack_from("<I", source, 20)[0]
    count = struct.unpack_from("<I", source, strings_offset)[0]
    table = bytearray(struct.pack("<I", count))
    pos = strings_offset + 4
    replaced = 0
    for _ in range(count):
        length = source[pos]
        pos += 1
        value = source[pos : pos + length].decode("utf-8")
        pos += length
        if value in replacements:
            value = replacements[value]
            replaced += 1
        encoded = value.encode("utf-8")
        if len(encoded) > 255:
            raise ValueError(f"Replacement string exceeds 255 bytes: {value}")
        table += bytes([len(encoded)]) + encoded
    if pos != len(source):
        raise ValueError("Unexpected trailing bytes after .particles string table")
    if replaced != len(replacements):
        missing = [k for k in replacements if k.encode("utf-8") not in source[strings_offset:]]
        raise ValueError(f"Expected {len(replacements)} string replacements, got {replaced}; missing={missing}")
    return source[:strings_offset] + bytes(table)


def remap_rgba_texture(source: bytes, palette_fn) -> bytes:
    """Recolor an uncompressed single-mip D2R RGBA .texture preserving header & alpha."""
    magic, word, width, height, _d, _u1, _u2, mips, _fmt = struct.unpack_from("<9I", source, 0)
    expected = RGBA_HEADER + width * height * 4
    if mips != 1 or len(source) != expected:
        raise ValueError(f"Expected uncompressed 1-mip RGBA texture ({expected}B), got mips={mips} len={len(source)}")
    pixels = np.frombuffer(source, dtype=np.uint8, offset=RGBA_HEADER).reshape(height, width, 4).astype(np.float32) / 255.0
    lum = np.clip(pixels[..., 0] * 0.299 + pixels[..., 1] * 0.587 + pixels[..., 2] * 0.114, 0.0, 1.0)
    u = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    rgb = palette_fn(lum, u, v, pixels)
    out = pixels.copy()
    out[..., :3] = np.clip(rgb, 0.0, 1.0)
    encoded = np.rint(out * 255.0).astype(np.uint8).tobytes()
    return source[:RGBA_HEADER] + encoded


def lerp_stops(t: np.ndarray, stops: list[tuple[float, tuple[float, float, float]]]) -> np.ndarray:
    """Evaluate a piecewise-linear RGB gradient along scalar array t in [0, 1]."""
    t = np.clip(t, 0.0, 1.0)
    r = np.zeros_like(t, dtype=np.float32)
    g = np.zeros_like(t, dtype=np.float32)
    b = np.zeros_like(t, dtype=np.float32)
    xs = [s[0] for s in stops]
    for ch, arr in enumerate((r, g, b)):
        ys = [s[1][ch] for s in stops]
        arr[:] = np.interp(t, xs, ys).astype(np.float32)
    return np.stack([r, g, b], axis=-1)


# Halloween color ramps (preserving luminance structure so highlights stay bright & darks stay moody)

def palette_harrowing_aura_shroud(lum, u, v, _px):
    # Spooky Halloween haunted shroud ($10): moody amethyst-violet + eerie ectoplasm-teal mist
    # Distinctly spectral and clearly readable around the torso (NOT golden Tal Rasha glow).
    stops = [
        (0.00, (0.06, 0.02, 0.12)),
        (0.30, (0.34, 0.10, 0.58)),
        (0.60, (0.56, 0.22, 0.86)),
        (0.84, (0.24, 0.78, 0.72)),
        (1.00, (0.72, 0.96, 0.94)),
    ]
    base = lerp_stops(lum, stops) * 0.92
    edge = np.abs(u - 0.5) * 2.0
    mist = np.array([0.18, 0.62, 0.58], dtype=np.float32)
    mix = (edge * 0.25)[..., None] * (lum[..., None] * 0.7 + 0.15)
    return base * (1.0 - mix) + mist * mix


def palette_phantom_footsteps(lum, _u, _v, _px):
    # Deep Haunted Indigo -> Ectoplasm Cyan-Green -> Ghostly White-Mint
    stops = [
        (0.00, (0.04, 0.02, 0.12)),
        (0.30, (0.24, 0.12, 0.62)),
        (0.62, (0.14, 0.88, 0.72)),
        (0.88, (0.62, 1.00, 0.92)),
        (1.00, (0.94, 1.00, 0.98)),
    ]
    return lerp_stops(lum, stops)


def palette_rising_ghost(lum, _u, _v, _px):
    # Ethereal Pale Spectral Cyan / Ghostly Lavender wisps
    stops = [
        (0.00, (0.06, 0.04, 0.16)),
        (0.35, (0.34, 0.20, 0.78)),
        (0.68, (0.28, 0.94, 0.84)),
        (1.00, (0.92, 1.00, 0.98)),
    ]
    return lerp_stops(lum, stops)


def palette_harrowing_wisp(lum, _u, _v, _px):
    # Haunted Jack-o'-Wisp: spectral violet outer halo -> vivid pumpkin-amber flame -> bright ghost-gold core
    stops = [
        (0.00, (0.10, 0.02, 0.18)),
        (0.28, (0.48, 0.12, 0.72)),
        (0.58, (1.00, 0.38, 0.05)),
        (0.84, (1.00, 0.74, 0.20)),
        (1.00, (0.95, 1.00, 0.86)),
    ]
    return lerp_stops(lum, stops)


def write_bytes(rel_path: str, payload: bytes) -> None:
    dst = MOD_DATA / rel_path
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(payload)


def build_vfx_assets() -> None:
    tex_dir = "hd/vfx/textures/mtx_harrowing"
    part_dir = "hd/vfx/particles/mtx_harrowing"

    # 1. $10 Harrowing Radiance (Spooky vertical Mephisto skull-mist cylinder only; inward GroundDiscInf blanked out)
    aura_fresnel_grad = remap_rgba_texture(
        (VANILLA / "hd/vfx/textures/gradient/T_FX_FresnelGrad_02.texture").read_bytes(),
        palette_harrowing_aura_shroud,
    )
    # Fully transparent (RGBA=0) ramp so GroundDiscInf (the inward-moving polar disc) renders invisible
    exp_src = (VANILLA / "hd/vfx/textures/gradient/T_FX_Exp_Gradient_Mirrored_Horizontal.texture").read_bytes()
    aura_blank_disc = exp_src[:RGBA_HEADER] + bytes(len(exp_src) - RGBA_HEADER)
    write_bytes(f"{tex_dir}/t_fx_mtx_harrowing_aura_grad.texture", aura_fresnel_grad)
    write_bytes(f"{tex_dir}/t_fx_mtx_harrowing_aura_exp.texture", aura_blank_disc)

    aura_part = redirect_particle_strings(
        (VANILLA / "hd/vfx/particles/character/enemy/mephisto/vfx_mephisto_ambient.particles").read_bytes(),
        {
            "data/hd/vfx/textures/gradient/T_FX_FresnelGrad_02.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_aura_grad.texture",
            "data/hd/vfx/textures/volumetric/T_FX_puffy_smoke_invert_plate.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_aura_exp.texture",
            "data/hd/vfx/textures/gradient/T_FX_Exp_Gradient_Mirrored_Horizontal.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_aura_exp.texture",
        },
    )
    write_bytes(f"{part_dir}/vfx_mtx_harrowing_aura.particles", aura_part)

    # 2. $25 Phantom Footsteps (fx_chronicle_footprint + rising ghost spirit wisp!)
    step_grad = remap_rgba_texture(
        (VANILLA / "hd/vfx/textures/gradient/FX_resistFire_Aura_Gradient.texture").read_bytes(),
        palette_phantom_footsteps,
    )
    write_bytes(f"{tex_dir}/t_fx_mtx_harrowing_footsteps_grad.texture", step_grad)

    step_part = redirect_particle_strings(
        (VANILLA / "hd/vfx/particles/character/common/fx_chronicle_footprint.particles").read_bytes(),
        {
            "data/hd/vfx/textures/gradient/FX_resistFire_Aura_Gradient.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_footsteps_grad.texture",
        },
    )
    write_bytes(f"{part_dir}/vfx_mtx_harrowing_footsteps.particles", step_part)

    ghost_grad1 = remap_rgba_texture(
        (VANILLA / "hd/vfx/textures/gradient/T_FX_Thorn_Gradient.texture").read_bytes(),
        palette_rising_ghost,
    )
    ghost_grad2 = remap_rgba_texture(
        (VANILLA / "hd/vfx/textures/gradient/T_FX_red_lava.texture").read_bytes(),
        palette_rising_ghost,
    )
    write_bytes(f"{tex_dir}/t_fx_mtx_harrowing_ghost_grad.texture", ghost_grad1)
    write_bytes(f"{tex_dir}/t_fx_mtx_harrowing_ghost_core.texture", ghost_grad2)

    ghost_part = redirect_particle_strings(
        (VANILLA / "hd/vfx/particles/missiles/redemption_ghost/t_fx_redemptionghost_missile.particles").read_bytes(),
        {
            "data/hd/vfx/textures/gradient/T_FX_Thorn_Gradient.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_ghost_grad.texture",
            "data/hd/vfx/textures/gradient/T_FX_red_lava.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_ghost_core.texture",
        },
    )
    write_bytes(f"{part_dir}/vfx_mtx_harrowing_ghost.particles", ghost_part)

    # 3. $50 Harrowing Wings (sweeping fiery wisp wing tendrils only; blank out Base Mesh & Base Mesh Front)
    wisp_grad = remap_rgba_texture(
        (VANILLA / "hd/vfx/textures/gradient/FX_Willowisp_Variants_Gradient.texture").read_bytes(),
        palette_harrowing_wisp,
    )
    # Solid opaque white (RGBA=255) for inverted AlphaMask.Mask (1.0 - 1.0 = 0.0) on Base Mesh & Base Mesh Front
    aura_white_mask = exp_src[:RGBA_HEADER] + bytes([255] * (len(exp_src) - RGBA_HEADER))
    write_bytes(f"{tex_dir}/t_fx_mtx_harrowing_wisp_grad.texture", wisp_grad)
    write_bytes(f"{tex_dir}/t_fx_mtx_harrowing_white.texture", aura_white_mask)

    wisp_part = redirect_particle_strings(
        (VANILLA / "hd/vfx/particles/character/enemy/willowisp1/vfx_willowisp1_neutral.particles").read_bytes(),
        {
            "data/hd/vfx/textures/gradient/FX_Willowisp_Variants_Gradient.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_wisp_grad.texture",
            # Base Mesh + Base Mesh Front exclusive textures (zero references in Curve to Trails - wings/tails):
            "data/hd/vfx/textures/noise/T_FX_smokey_01_noglitter.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_aura_exp.texture",
            "data/hd/vfx/textures/gradient/T_FX_Linear_Gradient_Mirrored_Vertical.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_white.texture",
            "data/hd/vfx/textures/gradient/T_FX_AlphaRemapLinear_inverted.texture": f"data/{tex_dir}/t_fx_mtx_harrowing_aura_exp.texture",
        },
    )
    write_bytes(f"{part_dir}/vfx_mtx_harrowing_wisp.particles", wisp_part)

    # 4. Write the 3 HD OverlayDefinition JSONs
    def euler_quat(roll_z_deg: float = 0.0, yaw_y_deg: float = 0.0, pitch_x_deg: float = 0.0) -> dict:
        rz = math.radians(roll_z_deg) * 0.5
        ry = math.radians(yaw_y_deg) * 0.5
        rx = math.radians(pitch_x_deg) * 0.5
        cz, sz = math.cos(rz), math.sin(rz)
        cy, sy = math.cos(ry), math.sin(ry)
        cx, sx = math.cos(rx), math.sin(rx)
        return {
            "x": round(sx * cy * cz - cx * sy * sz, 6),
            "y": round(cx * sy * cz + sx * cy * sz, 6),
            "z": round(cx * cy * sz - sx * sy * cz, 6),
            "w": round(cx * cy * cz + sx * sy * sz, 6),
        }

    def make_transform(
        name: str,
        pos: tuple[float, float, float],
        scale: float = 1.0,
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> dict:
        return {
            "type": "TransformDefinitionComponent",
            "name": f"{name}_Transform",
            "position": {"x": pos[0], "y": pos[1], "z": pos[2]},
            "orientation": euler_quat(rot[0], rot[1], rot[2]),
            "scale": {"x": scale, "y": scale, "z": scale},
            "inheritOnlyPosition": False,
        }

    def make_vfx_entity(
        name: str,
        particles_path: str,
        pos: tuple[float, float, float],
        scale: float,
        rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> dict:
        return {
            "type": "Entity",
            "name": name,
            "id": zlib.crc32(name.encode("utf-8")),
            "components": [
                make_transform(name, pos, scale, rot),
                {
                    "type": "VfxDefinitionComponent",
                    "name": f"{name}_Vfx",
                    "filename": particles_path,
                    "hardKillOnDestroy": False,
                },
            ],
        }

    def make_light(name: str, pos: tuple[float, float, float], color: tuple[float, float, float], power: float, radius: float) -> dict:
        return {
            "type": "Entity",
            "name": name,
            "id": zlib.crc32(name.encode("utf-8")),
            "components": [
                make_transform(name, pos, 1.0),
                {
                    "type": "PointLightDefinitionComponent",
                    "name": f"{name}_Light",
                    "color": {"x": color[0], "y": color[1], "z": color[2]},
                    "power": float(power),
                    "radius": float(radius),
                    "attenuation": 16.0,
                    "lightMask": 19,
                    "isLocalLight": True,
                    "diffuseContribution": 1.0,
                    "specularContribution": 0.5,
                },
            ],
        }

    def overlay_doc(
        name: str,
        particles: list[str],
        textures: list[str],
        entities: list[dict],
        models: list[str] | None = None,
    ) -> dict:
        return {
            "dependencies": {
                "particles": [{"path": p} for p in particles],
                "models": [{"path": m} for m in (models or [])],
                "skeletons": [],
                "animations": [],
                "textures": [{"path": t} for t in textures],
                "physics": [],
                "json": [],
                "variantdata": [],
                "objecteffects": [],
                "other": [],
            },
            "type": "OverlayDefinition",
            "name": name,
            "entities": entities,
        }

    # mtx_harrowing_wisp.json ($50 - Harrowing Wings: single crisp willowisp emitter anchored at upper back/shoulder height)
    # Note: D2R player height in HD overlay space is ~7 units (0 = feet, ~2.1 = hips, ~4.0 = chest, ~4.55 = shoulder blades).
    wisp_p = f"data/{part_dir}/vfx_mtx_harrowing_wisp.particles"
    wisp_json = overlay_doc(
        "mtx_harrowing_wisp",
        [wisp_p],
        [
            f"data/{tex_dir}/t_fx_mtx_harrowing_wisp_grad.texture",
            f"data/{tex_dir}/t_fx_mtx_harrowing_aura_exp.texture",
            f"data/{tex_dir}/t_fx_mtx_harrowing_white.texture",
        ],
        [
            make_vfx_entity("mtx_wings_core", wisp_p, (0.0, 4.55, -0.25), 0.38),
            make_light("mtx_wings_light", (0.0, 4.55, -0.25), (1.0, 0.48, 0.14), 460.0, 2.6),
        ],
    )

    # mtx_harrowing_footsteps.json ($25)
    footsteps_json = overlay_doc(
        "mtx_harrowing_footsteps",
        [
            f"data/{part_dir}/vfx_mtx_harrowing_footsteps.particles",
            f"data/{part_dir}/vfx_mtx_harrowing_ghost.particles",
        ],
        [
            f"data/{tex_dir}/t_fx_mtx_harrowing_footsteps_grad.texture",
            f"data/{tex_dir}/t_fx_mtx_harrowing_ghost_grad.texture",
            f"data/{tex_dir}/t_fx_mtx_harrowing_ghost_core.texture",
        ],
        [
            make_vfx_entity("mtx_footsteps_decal", f"data/{part_dir}/vfx_mtx_harrowing_footsteps.particles", (0.0, 0.05, 0.0), 0.92),
            make_vfx_entity("mtx_footsteps_ghost", f"data/{part_dir}/vfx_mtx_harrowing_ghost.particles", (0.0, 0.35, 0.0), 0.42),
        ],
    )

    # mtx_harrowing_aura.json ($10 - Vertical spooky skull-mist shroud only, 10% smaller, no inward ground disc)
    aura_json = overlay_doc(
        "mtx_harrowing_aura",
        [
            f"data/{part_dir}/vfx_mtx_harrowing_aura.particles",
        ],
        [
            f"data/{tex_dir}/t_fx_mtx_harrowing_aura_grad.texture",
            f"data/{tex_dir}/t_fx_mtx_harrowing_aura_exp.texture",
            "data/hd/vfx/textures/graphic/T_FX_Graphic_Skulls_Mephisto.texture",
        ],
        [
            make_vfx_entity("mtx_aura_shroud", f"data/{part_dir}/vfx_mtx_harrowing_aura.particles", (0.0, 2.00, 0.0), 0.405),
            make_light("mtx_aura_light", (0.0, 3.50, 0.30), (0.58, 0.24, 0.96), 360.0, 2.7),
        ],
        models=[
            "data/hd/vfx/meshes/character/enemy/mephisto/fx_mesh_mephistoCylinderSkirt.model",
            "data/hd/vfx/meshes/fx_mesh_polarDisc.model",
        ],
    )

    for rel, doc in [
        ("hd/overlays/common/mtx_harrowing_wisp.json", wisp_json),
        ("hd/overlays/common/mtx_harrowing_footsteps.json", footsteps_json),
        ("hd/overlays/common/mtx_harrowing_aura.json", aura_json),
    ]:
        write_bytes(rel, json.dumps(doc, indent=4).encode("utf-8"))
        print(f"wrote {rel}")


# ---------------------------------------------------------------------------
# Mod Studio overlay.json registration (idempotent append-only)
# ---------------------------------------------------------------------------

def update_overlay_table() -> None:
    data = json.loads(OVERLAY_TABLE.read_text(encoding="utf-8"))
    rows = data["records"]
    existing = {r["fields"].get("overlay") for r in rows}

    # Compute next *ID and 0-based row sourceId
    max_id = max(int(r["fields"]["*ID"]) for r in rows if r["fields"].get("*ID", "").isdigit())
    next_row_num = len(rows)

    additions = [
        ("mtx_harrowing_wisp", "ValkarieGlow", 0, 20),
        ("mtx_harrowing_footsteps", "ValkarieGlow", 1, 20),
        ("mtx_harrowing_aura", "ValkarieGlow", 1, 20),
    ]
    added = []
    for name, legacy_file, predraw, frames in additions:
        if name in existing:
            continue
        max_id += 1
        row = {
            "sourceId": f"row-{next_row_num:05d}",
            "columnCount": 27,
            "fields": {
                "overlay": name,
                "*ID": str(max_id),
                "Filename": legacy_file,
                "version": "0",
                "*Frames": str(frames),
                "Character": "common",
                "PreDraw": str(predraw),
                "1ofN": "1",
                "Xoffset": "0",
                "Yoffset": "0",
                "Height1": "0",
                "Height2": "0",
                "Height3": "0",
                "Height4": "0",
                "AnimRate": "8",
                "LoopWaitTime": "0",
                "Trans": "3",
                "InitRadius": "0",
                "Radius": "0",
                "Red": "255",
                "Green": "255",
                "Blue": "255",
                "NumDirections": "1",
                "LocalBlood": "0",
            },
        }
        rows.append(row)
        next_row_num += 1
        added.append((name, max_id))

    if added:
        OVERLAY_TABLE.write_text(json.dumps(data, indent=4), encoding="utf-8")
        print(f"updated overlay.json: added {added}")
    else:
        print("overlay.json: all mtx_harrowing_* rows already present")


def main() -> None:
    build_vfx_assets()
    update_overlay_table()
    print("Done! Harrowing MTX assets and overlay table rows built.")


if __name__ == "__main__":
    main()
