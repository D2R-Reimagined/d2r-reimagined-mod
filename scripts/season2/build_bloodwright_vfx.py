"""Pure-D2R Bloodwright VFX, Thrall Unit & Asset Generator (idempotent + --check).

Replaces every fire/lightning/poison visual on The Bloodwright and its Blood Lord
thralls (`s2_bw_thrall`) with native D2R particles, textures, materials, and point lights:
  - Uses strict IN-PLACE PopcornFX string-table redirection (`redirect_particle_strings`)
    so color gradients are genuinely replaced at their referenced indices (zero dead appended strings).
  - Eliminates all fire meshes (`groundFireCylinder`, `armageddon_rock`, `vfx_lava_rock_small`),
    fire plates (`T_FX_fire_plate_med_*`), flame gradients (`T_FX_flame_gradient_*`), and
    `skmage_fire1` wrist flames from The Bloodwright and its Blood Lords.
  - Builds native 3D D2R blood-siphon visuals directly on `s2_bw_thrall.json` (pulsing crimson
    blood-ritual ground ring + bubbling blood pool + swirling arterial-crimson siphon ribbons +
    crimson light) and on `s2_bw_siphon.json` (flying liquid-blood ribbon tendril + braided
    crimson blood-link + vampiric crimson core).

Usage:
  python scripts/season2/build_bloodwright_vfx.py
  python scripts/season2/build_bloodwright_vfx.py --check
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
MOD_ROOT = SCRIPT_DIR.parents[1]
MOD_DATA = MOD_ROOT / "data"
BASE_DATA = Path(os.environ.get("D2R_STOCK_DATA") or MOD_ROOT.parent / "base-files" / "data" / "data")

RGBA_TEX_MAGIC = 0x2845443C
RGBA_TEX_FORMAT = 0x0102001F
RGBA_TEX_HEADER_SIZE = 44

UNIT_ROT_OVERRIDE = {"x": 0.0, "y": 0.3826834, "z": 0.0, "w": 0.9238795}
IDENT_QUAT = {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}


# ---------------------------------------------------------------------------
# Binary Helpers: PopcornFX .particles & 44-byte RGBA .texture
# ---------------------------------------------------------------------------

def extract_particle_strings(source: bytes) -> List[str]:
    offset = struct.unpack_from("<I", source, 20)[0]
    count = struct.unpack_from("<I", source, offset)[0]
    pos = offset + 4
    out: List[str] = []
    for _ in range(count):
        length = source[pos]
        pos += 1
        out.append(source[pos : pos + length].decode("utf-8"))
        pos += length
    if pos != len(source):
        raise ValueError(f"Particle string table EOF mismatch: {pos} != {len(source)}")
    return out


def redirect_particle_strings(source: bytes, replacements: Dict[str, str]) -> bytes:
    """Replace PopcornFX .particles string-table entries IN-PLACE at their exact indices."""
    offset = struct.unpack_from("<I", source, 20)[0]
    count = struct.unpack_from("<I", source, offset)[0]
    table = bytearray(struct.pack("<I", count))
    pos = offset + 4
    replaced_keys = set()
    for _ in range(count):
        length = source[pos]
        pos += 1
        value = source[pos : pos + length].decode("utf-8")
        pos += length
        if value in replacements:
            replaced_keys.add(value)
            value = replacements[value]
        encoded = value.encode("utf-8")
        if len(encoded) > 255:
            raise ValueError(f"Particle string exceeds 255-byte limit: {value}")
        table += bytes([len(encoded)]) + encoded
    if pos != len(source):
        raise ValueError(f"Particle string table EOF mismatch: {pos} != {len(source)}")
    missing = set(replacements.keys()) - replaced_keys
    if missing:
        raise ValueError(f"Expected particle string(s) not found for IN-PLACE replacement: {sorted(missing)}")
    return source[:offset] + bytes(table)


def make_rgba_ramp_texture(width: int, height: int, stops: Sequence[Tuple[float, Tuple[int, int, int]]]) -> bytes:
    """Build a crisp 44-byte-header uncompressed RGBA horizontal gradient .texture."""
    if len(stops) < 2:
        raise ValueError("Need at least 2 color stops")
    row = bytearray(width * 4)
    for x in range(width):
        t = x / max(1, width - 1)
        r, g, b = stops[-1][1]
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t <= t1 or i == len(stops) - 2:
                span = max(1e-6, t1 - t0)
                u = max(0.0, min(1.0, (t - t0) / span))
                r = round(c0[0] + (c1[0] - c0[0]) * u)
                g = round(c0[1] + (c1[1] - c0[1]) * u)
                b = round(c0[2] + (c1[2] - c0[2]) * u)
                break
        o = x * 4
        row[o] = max(0, min(255, r))
        row[o + 1] = max(0, min(255, g))
        row[o + 2] = max(0, min(255, b))
        row[o + 3] = 255
    pixels = bytes(row) * height
    header = struct.pack(
        "<11I",
        RGBA_TEX_MAGIC,
        RGBA_TEX_FORMAT,
        width,
        height,
        1,
        0,
        0,
        1,
        4,
        len(pixels),
        4,
    )
    return header + pixels


def recolor_rgba_2d_luminance(src: bytes, stops: Sequence[Tuple[float, Tuple[int, int, int]]], boost_gamma: float = 1.0) -> bytes:
    """Remap an existing 44B RGBA 2D gradient texture along luminance (preserving its alpha & 2D curves)."""
    h = struct.unpack_from("<11I", src)
    if (
        h[0] != RGBA_TEX_MAGIC
        or h[1] != RGBA_TEX_FORMAT
        or h[4:9] != (1, 0, 0, 1, 4)
        or h[10] != 4
        or h[9] != h[2] * h[3] * 4
        or len(src) != RGBA_TEX_HEADER_SIZE + h[9]
    ):
        raise ValueError(f"Unsupported RGBA texture header: {h[:4]}")

    lut: List[Tuple[int, int, int]] = []
    for i in range(256):
        t = (i / 255.0) ** boost_gamma
        r, g, b = stops[-1][1]
        for s_idx in range(len(stops) - 1):
            t0, c0 = stops[s_idx]
            t1, c1 = stops[s_idx + 1]
            if t <= t1 or s_idx == len(stops) - 2:
                span = max(1e-6, t1 - t0)
                u = max(0.0, min(1.0, (t - t0) / span))
                r = round(c0[0] + (c1[0] - c0[0]) * u)
                g = round(c0[1] + (c1[1] - c0[1]) * u)
                b = round(c0[2] + (c1[2] - c0[2]) * u)
                break
        lut.append((max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))

    # Normalize against the source's peak luminance so very dark source maps (e.g. UNholyboltGrad)
    # expand cleanly across the full crimson blood range while keeping true black pixels dark.
    max_lum = 1
    for pos in range(RGBA_TEX_HEADER_SIZE, len(src), 4):
        lum = (src[pos] * 77 + src[pos + 1] * 150 + src[pos + 2] * 29) >> 8
        if lum > max_lum:
            max_lum = lum

    dst = bytearray(src)
    scale = 255.0 / float(max_lum)
    for pos in range(RGBA_TEX_HEADER_SIZE, len(src), 4):
        lum = (src[pos] * 77 + src[pos + 1] * 150 + src[pos + 2] * 29) >> 8
        idx = min(255, round(lum * scale))
        r, g, b = lut[idx]
        dst[pos] = r
        dst[pos + 1] = g
        dst[pos + 2] = b
    return bytes(dst)


def _read_base(rel: str) -> bytes:
    p = BASE_DATA / rel
    if not p.is_file():
        raise FileNotFoundError(f"Missing vanilla base asset: {p}")
    return p.read_bytes()


def _harvest_particle_deps(particle_bytes_map: Dict[str, bytes], particle_vfs_paths: Sequence[str]) -> Tuple[List[str], List[str]]:
    """Collect every .model and .texture referenced by the given .particles files."""
    models: List[str] = []
    textures: List[str] = []
    seen_m = set()
    seen_t = set()
    for vfs in particle_vfs_paths:
        rel = vfs[5:] if vfs.startswith("data/") else vfs
        if vfs in particle_bytes_map:
            raw = particle_bytes_map[vfs]
        else:
            cand_mod = MOD_DATA / rel
            cand_base = BASE_DATA / rel
            if cand_mod.is_file():
                raw = cand_mod.read_bytes()
            elif cand_base.is_file():
                raw = cand_base.read_bytes()
            else:
                raise FileNotFoundError(f"Cannot harvest deps from missing particle: {vfs}")
        for s in extract_particle_strings(raw):
            low = s.lower()
            if low.endswith(".model") and s not in seen_m:
                seen_m.add(s)
                models.append(s)
            elif low.endswith(".texture") and s not in seen_t:
                seen_t.add(s)
                textures.append(s)
    return models, textures


def _make_missile_unit(
    name: str,
    root_id: int,
    vfx_layers: Sequence[Dict[str, Any]],
    light: Dict[str, Any] | None,
    particle_bytes_map: Dict[str, bytes],
) -> dict:
    particle_paths: List[str] = []
    seen_p = set()
    for layer in vfx_layers:
        p = layer["filename"]
        if p not in seen_p:
            seen_p.add(p)
            particle_paths.append(p)

    models, textures = _harvest_particle_deps(particle_bytes_map, particle_paths)

    entities: List[dict] = [
        {
            "type": "Entity",
            "name": "entity_root",
            "id": root_id,
            "components": [
                {
                    "type": "UnitRootComponent",
                    "name": "component_root",
                    "state_machine_filename": "",
                    "doNotInheritRotation": False,
                    "rotationOverride": dict(UNIT_ROT_OVERRIDE),
                    "doNotUseHDHeight": False,
                    "hideAllMeshWhenInOpenedMode": False,
                    "onCreateEventName": "",
                    "animations": [],
                }
            ],
        }
    ]

    for idx, layer in enumerate(vfx_layers, start=1):
        sc = float(layer.get("scale", 1.0))
        y = float(layer.get("y", 0.0))
        entities.append(
            {
                "type": "Entity",
                "name": f"entity_vfx{idx}",
                "id": layer["id"],
                "components": [
                    {
                        "type": "VfxDefinitionComponent",
                        "name": f"component_vfx{idx}",
                        "filename": layer["filename"],
                        "hardKillOnDestroy": bool(layer.get("hard_kill", False)),
                    },
                    {
                        "type": "TransformDefinitionComponent",
                        "name": f"component_transform{idx}",
                        "position": {"x": 0.0, "y": y, "z": 0.0},
                        "orientation": dict(IDENT_QUAT),
                        "scale": {"x": sc, "y": sc, "z": sc},
                        "inheritOnlyPosition": False,
                    },
                ],
            }
        )

    if light is not None:
        entities.append(
            {
                "type": "Entity",
                "name": "entity_light_crimson",
                "id": light["id"],
                "components": [
                    {
                        "type": "TransformDefinitionComponent",
                        "name": "entity_light_crimson_Transform",
                        "position": {"x": 0.0, "y": float(light.get("y", 3.5)), "z": 0.0},
                        "orientation": dict(IDENT_QUAT),
                        "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
                        "inheritOnlyPosition": False,
                    },
                    {
                        "type": "PointLightDefinitionComponent",
                        "name": "entity_light_crimson_Light",
                        "color": {
                            "x": float(light["color"][0]),
                            "y": float(light["color"][1]),
                            "z": float(light["color"][2]),
                        },
                        "power": float(light["power"]),
                        "radius": float(light["radius"]),
                        "attenuation": 16.0,
                        "lightMask": 19,
                        "isLocalLight": True,
                        "diffuseContribution": 1.0,
                        "specularContribution": 0.42,
                    },
                ],
            }
        )

    return {
        "dependencies": {
            "particles": [{"path": p} for p in particle_paths],
            "models": [{"path": m} for m in models],
            "skeletons": [],
            "animations": [],
            "textures": [{"path": t} for t in textures],
            "physics": [],
            "json": [],
            "variantdata": [],
            "objecteffects": [],
            "other": [],
        },
        "type": "UnitDefinition",
        "name": name,
        "entities": entities,
    }


def _dump_json(doc: dict) -> bytes:
    return (json.dumps(doc, indent=4, ensure_ascii=False) + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# Main Asset Assembly
# ---------------------------------------------------------------------------

def build_expected_assets() -> Dict[Path, bytes]:
    outputs: Dict[Path, bytes] = {}
    particle_bytes_map: Dict[str, bytes] = {}

    # 1. Pure Arterial Blood Gradient Textures (ZERO orange / yellow!)
    tex_pool = "data/hd/vfx/textures/season2/boss_bw_blood_pool_grad.texture"
    tex_crimson = "data/hd/vfx/textures/season2/boss_bw_crimson_grad.texture"
    tex_siphon = "data/hd/vfx/textures/season2/boss_bw_siphon_grad.texture"
    tex_scorch = "data/hd/vfx/textures/season2/boss_bw_blood_scorch_grad.texture"
    tex_core = "data/hd/vfx/textures/season2/boss_bw_blood_core_grad.texture"
    tex_ribbon = "data/hd/vfx/textures/season2/boss_bw_blood_ribbon_grad.texture"

    outputs[MOD_ROOT / tex_pool] = make_rgba_ramp_texture(
        256,
        16,
        [
            (0.00, (12, 1, 3)),
            (0.35, (92, 3, 7)),
            (0.72, (168, 6, 14)),
            (1.00, (226, 18, 28)),
        ],
    )
    outputs[MOD_ROOT / tex_crimson] = make_rgba_ramp_texture(
        256,
        16,
        [
            (0.00, (24, 2, 5)),
            (0.35, (132, 5, 12)),
            (0.75, (214, 14, 24)),
            (1.00, (255, 68, 82)),
        ],
    )
    outputs[MOD_ROOT / tex_siphon] = make_rgba_ramp_texture(
        512,
        16,
        [
            (0.00, (32, 2, 7)),
            (0.32, (156, 7, 16)),
            (0.70, (232, 16, 30)),
            (1.00, (255, 118, 132)),
        ],
    )
    outputs[MOD_ROOT / tex_scorch] = make_rgba_ramp_texture(
        256,
        8,
        [
            (0.00, (8, 1, 2)),
            (0.40, (64, 2, 6)),
            (0.78, (136, 5, 11)),
            (1.00, (194, 14, 22)),
        ],
    )
    outputs[MOD_ROOT / tex_core] = recolor_rgba_2d_luminance(
        _read_base("hd/vfx/textures/gradient/T_FX_gradientMap_ChaosMissile_01.texture"),
        [
            (0.00, (10, 1, 3)),
            (0.32, (94, 4, 10)),
            (0.68, (186, 9, 18)),
            (1.00, (248, 42, 56)),
        ],
        boost_gamma=0.92,
    )
    outputs[MOD_ROOT / tex_ribbon] = recolor_rgba_2d_luminance(
        _read_base("hd/vfx/textures/gradient/T_FX_UNholyboltGrad.texture"),
        [
            (0.00, (12, 1, 3)),
            (0.28, (118, 5, 12)),
            (0.66, (206, 12, 22)),
            (1.00, (255, 58, 70)),
        ],
        boost_gamma=0.82,
    )

    # 2. Pure-Blood PopcornFX .particles (strict IN-PLACE string replacement!)
    def emit_particle(vfs_path: str, base_rel: str, replacements: Dict[str, str]) -> str:
        raw = _read_base(base_rel)
        patched = redirect_particle_strings(raw, replacements) if replacements else raw
        outputs[MOD_ROOT / vfs_path] = patched
        particle_bytes_map[vfs_path] = patched
        return vfs_path

    p_pool = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_pool.particles",
        "hd/vfx/particles/missiles/blood_boil/vfx_blood_boil.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_flame_gradient_07.texture": tex_pool,
            "data/hd/vfx/textures/gradient/T_FX_scortch_gradient02.texture": tex_scorch,
            "data/hd/vfx/textures/gradient/T_FX_UNholyboltGrad.texture": tex_ribbon,
        },
    )
    p_pool_bubble = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_pool_bubble.particles",
        "hd/vfx/particles/objects/vfx_only/bubbling_blood_pool/vfx_blood_pool_bubble.particles",
        {},
    )
    p_guillotine = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_guillotine.particles",
        "hd/vfx/particles/missiles/chaos_abyss/vfx_chaos_abyss_explosion.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_gradientMap_ChaosMissile_01.texture": tex_core,
        },
    )
    p_guillotine_target = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_guillotine_target.particles",
        "hd/vfx/particles/missiles/chaos_abyss/vfx_chaos_abyss_hole.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_gradientMap_ChaosMissile_01.texture": tex_core,
        },
    )
    p_lance = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_lance.particles",
        "hd/vfx/particles/missiles/bone_spear/vfx_bone_spear.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_Bluelightning_Gradient.texture": tex_crimson,
        },
    )
    p_exsanguinate = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_exsanguinate.particles",
        "hd/vfx/particles/missiles/poison_nova/fx_poison_nova.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_FadedYellow_Gradient.texture": tex_crimson,
            "data/hd/vfx/textures/gradient/T_FX_LightGreen_Gradient_02.texture": tex_pool,
        },
    )
    p_orb = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_orb.particles",
        "hd/vfx/particles/objects/vfx_only/bubbling_blood_pool/vfx_blood_pool_bubble.particles",
        {},
    )
    p_siphon = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_siphon.particles",
        "hd/vfx/particles/missiles/engorge/vfx_demon_engorge.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_UNholyboltGrad.texture": tex_ribbon,
        },
    )
    p_siphon_link = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_siphon_link.particles",
        "hd/vfx/particles/overlays/common/warlock_healthlink/vfx_warlock_Healthlink.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_colorGradient_purple-green.texture": tex_siphon,
        },
    )
    p_siphon_vortex = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_siphon_vortex.particles",
        "hd/vfx/particles/overlays/common/vampiresteal/vfx_vampire_steal.particles",
        {
            "data/hd/vfx/textures/gradient/FX_T_purpleRed_grad_01.texture": tex_siphon,
        },
    )
    p_thrall_ring = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_thrall_ring.particles",
        "hd/vfx/particles/overlays/common/bloodlust_state/vfx_bloodlust_state.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_RedOrange_Gradient.texture": tex_crimson,
        },
    )
    p_censer_blood = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_censer_blood.particles",
        "hd/vfx/particles/overlays/common/blood_mana/vfx_bloodmana.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_flame_gradient_09.texture": tex_pool,
        },
    )
    # Keep boss_bw_beam.particles synced to our pure crimson arterial link ribbon (ZERO orange!).
    p_beam = emit_particle(
        "data/hd/vfx/particles/season2/boss_bw_beam.particles",
        "hd/vfx/particles/overlays/common/warlock_healthlink/vfx_warlock_Healthlink.particles",
        {
            "data/hd/vfx/textures/gradient/T_FX_colorGradient_purple-green.texture": tex_siphon,
        },
    )

    p_bloodspray = "data/hd/vfx/particles/character/enemy/bloodgolem/spawn/vfx_bloodgolem_spawn_bloodspray.particles"
    p_bloodripple = "data/hd/vfx/particles/overlays/monster/tentacleheadbloodripple/vfx_tentaclehead_bloodripple.particles"
    p_bloodlarge = "data/hd/vfx/particles/missiles/blood_large_01/vfx_BloodLarge_1.particles"
    p_corpse_gore = "data/hd/vfx/particles/missiles/corpse_explode_guts/vfx_corpse_explosion.particles"

    # 3. Pure-Blood HD Missile Definitions (data/hd/missiles/s2_bw_*.json)
    missiles: Dict[str, dict] = {
        # Blood Cross arms & boiling blood hazard pools (ZERO fire!)
        "s2_bw_pool": _make_missile_unit(
            "s2_bw_pool",
            root_id=3120410101,
            vfx_layers=[
                {"id": 3120410102, "filename": p_pool, "scale": 1.12, "y": 0.2},
                {"id": 3120410103, "filename": p_pool_bubble, "scale": 1.28, "y": 0.14},
                {"id": 3120410104, "filename": p_bloodspray, "scale": 0.90, "y": 0.4},
            ],
            light={"id": 3120410105, "color": (0.96, 0.03, 0.07), "power": 4200.0, "radius": 7.5, "y": 2.4},
            particle_bytes_map=particle_bytes_map,
        ),
        # Sanguine Guillotine target bleeding pit & blood ripple center (ZERO meteor/lava!)
        "s2_bw_guillotine_center": _make_missile_unit(
            "s2_bw_guillotine_center",
            root_id=3579070446,
            vfx_layers=[
                {"id": 3579070447, "filename": p_guillotine_target, "scale": 1.18, "y": 0.15},
                {"id": 3579070448, "filename": p_bloodripple, "scale": 1.32, "y": 0.22},
                {"id": 3579070449, "filename": p_bloodspray, "scale": 1.45, "y": 0.55},
            ],
            light={"id": 3579070450, "color": (1.0, 0.04, 0.08), "power": 5000.0, "radius": 9.0, "y": 2.2},
            particle_bytes_map=particle_bytes_map,
        ),
        # Sanguine Guillotine detonation burst (ZERO meteor/fire cylinder!)
        "s2_bw_guillotine": _make_missile_unit(
            "s2_bw_guillotine",
            root_id=2347332802,
            vfx_layers=[
                {"id": 2347332803, "filename": p_guillotine, "scale": 1.35, "y": 0.5},
                {"id": 2347332804, "filename": p_pool, "scale": 1.32, "y": 0.2},
                {"id": 2347332805, "filename": p_corpse_gore, "scale": 1.12, "y": 0.35},
            ],
            light={"id": 2347332806, "color": (1.0, 0.04, 0.08), "power": 5800.0, "radius": 10.0, "y": 3.0},
            particle_bytes_map=particle_bytes_map,
        ),
        # Coagulate Orb (writhing liquid crimson blood sphere + arterial ribbon, ZERO fireball!)
        "s2_bw_orb": _make_missile_unit(
            "s2_bw_orb",
            root_id=3120410201,
            vfx_layers=[
                {"id": 3120410202, "filename": p_orb, "scale": 1.42, "y": 3.5},
                {"id": 3120410203, "filename": p_siphon, "scale": 1.25, "y": 3.5},
            ],
            light={"id": 3120410204, "color": (0.96, 0.03, 0.07), "power": 3800.0, "radius": 7.0, "y": 3.5},
            particle_bytes_map=particle_bytes_map,
        ),
        # Arterial Lance (crimson bone-blood spear + liquid blood ribbon)
        "s2_bw_lance": _make_missile_unit(
            "s2_bw_lance",
            root_id=3120410301,
            vfx_layers=[
                {"id": 3120410302, "filename": p_lance, "scale": 1.18, "y": 4.2},
                {"id": 3120410303, "filename": p_siphon, "scale": 0.90, "y": 4.2},
            ],
            light={"id": 3120410304, "color": (1.0, 0.05, 0.08), "power": 3600.0, "radius": 7.0, "y": 4.2},
            particle_bytes_map=particle_bytes_map,
        ),
        # Pure-blood splatter burst on lance / thrall-bolt impact
        "s2_bw_splash": _make_missile_unit(
            "s2_bw_splash",
            root_id=3120410401,
            vfx_layers=[
                {"id": 3120410402, "filename": p_bloodlarge, "scale": 1.28, "y": 1.5},
                {"id": 3120410403, "filename": p_siphon_vortex, "scale": 0.72, "y": 2.2},
            ],
            light={"id": 3120410404, "color": (0.95, 0.04, 0.07), "power": 3200.0, "radius": 6.0, "y": 2.0},
            particle_bytes_map=particle_bytes_map,
        ),
        # Exsanguinate Ring nova (crimson arterial mist + liquid blood droplets, ZERO poison green!)
        "s2_bw_exsanguinate": _make_missile_unit(
            "s2_bw_exsanguinate",
            root_id=2014426830,
            vfx_layers=[
                {"id": 2014426831, "filename": p_exsanguinate, "scale": 1.22, "y": 4.0},
                {"id": 2014426832, "filename": p_bloodlarge, "scale": 1.15, "y": 2.0},
            ],
            light={"id": 2014426833, "color": (0.96, 0.04, 0.08), "power": 3900.0, "radius": 7.5, "y": 4.0},
            particle_bytes_map=particle_bytes_map,
        ),
        # Crimson Conduit Sweep beam (braided arterial ribbon + liquid blood torrent)
        "s2_bw_beam": _make_missile_unit(
            "s2_bw_beam",
            root_id=1355506437,
            vfx_layers=[
                {"id": 1355506438, "filename": p_beam, "scale": 1.48, "y": 4.5, "hard_kill": True},
                {"id": 1355506439, "filename": p_siphon, "scale": 1.28, "y": 4.5, "hard_kill": True},
                {"id": 1355506440, "filename": p_bloodspray, "scale": 0.65, "y": 3.5, "hard_kill": True},
            ],
            light={"id": 1355506441, "color": (1.0, 0.04, 0.08), "power": 2100.0, "radius": 5.5, "y": 4.5},
            particle_bytes_map=particle_bytes_map,
        ),
        # Blood Lord -> Bloodwright 3D Siphon Stream & Windup Blood Telegraph
        "s2_bw_siphon": _make_missile_unit(
            "s2_bw_siphon",
            root_id=1492638411,
            vfx_layers=[
                {"id": 1492638412, "filename": p_siphon, "scale": 1.10, "y": 2.0, "hard_kill": True},
                {"id": 1492638413, "filename": p_siphon_link, "scale": 0.85, "y": 2.0, "hard_kill": True},
            ],
            light={"id": 1492638415, "color": (1.0, 0.04, 0.08), "power": 850.0, "radius": 3.2, "y": 2.0},
            particle_bytes_map=particle_bytes_map,
        ),
        # Blood Lord Thrall basic ranged bolt (replaces VampireFireball / VampireMissile)
        "s2_bw_thrall_bolt": _make_missile_unit(
            "s2_bw_thrall_bolt",
            root_id=3120410501,
            vfx_layers=[
                {"id": 3120410502, "filename": p_siphon, "scale": 1.18, "y": 4.0},
            ],
            light={"id": 3120410503, "color": (0.95, 0.04, 0.08), "power": 2800.0, "radius": 5.5, "y": 4.0},
            particle_bytes_map=particle_bytes_map,
        ),
    }

    for stem, doc in missiles.items():
        outputs[MOD_DATA / "hd" / "missiles" / f"{stem}.json"] = _dump_json(doc)

    # 4. Dedicated Bloodwright Thrall HD Unit (data/hd/character/enemy/s2_bw_thrall.json)
    #    Clones vanilla vampire1 model/skeleton/animations and adds permanent native 3D D2R
    #    blood-siphon aura VFX (ground crimson ripple ring + bubbling blood pool + swirling
    #    arterial-crimson siphon ribbons + crimson point light) and pure-blood missile preloads.
    vamp1 = json.loads(_read_base("hd/character/enemy/vampire1.json").decode("utf-8-sig"))
    thrall = copy.deepcopy(vamp1)
    thrall["name"] = "s2_bw_thrall"

    thrall_vfx_particles = [p_thrall_ring, p_pool_bubble, p_siphon_link]
    thrall_models, thrall_textures = _harvest_particle_deps(particle_bytes_map, thrall_vfx_particles)

    thrall_missiles = [
        "data/hd/missiles/s2_bw_siphon.json",
        "data/hd/missiles/s2_bw_thrall_bolt.json",
        "data/hd/missiles/s2_bw_pool.json",
        "data/hd/missiles/s2_bw_orb.json",
        "data/hd/missiles/s2_bw_splash.json",
    ]
    thrall_overlays = [
        "data/hd/overlays/common/vampiresteal.json",
        "data/hd/overlays/monster/tentacleheadbloodripple.json",
        "data/hd/overlays/common/blood_mana.json",
    ]

    deps = thrall["dependencies"]
    deps["particles"] = [{"path": p} for p in thrall_vfx_particles]

    existing_models = {e["path"] for e in deps.get("models", [])}
    for m in thrall_models:
        if m not in existing_models:
            deps["models"].append({"path": m})
            existing_models.add(m)

    existing_textures = {e["path"] for e in deps.get("textures", [])}
    for t in thrall_textures:
        if t not in existing_textures:
            deps["textures"].append({"path": t})
            existing_textures.add(t)

    # Keep vampire1 state machine + vampire_staff weapon, replace fire missile/overlay JSONs with blood ones.
    keep_json = [
        e for e in deps.get("json", [])
        if "/missiles/" not in e["path"].lower() and "/overlays/" not in e["path"].lower()
    ]
    for jp in thrall_missiles + thrall_overlays:
        keep_json.append({"path": jp})
    deps["json"] = keep_json

    for ent in thrall["entities"]:
        if ent.get("name") == "entity_root":
            for comp in ent.get("components", []):
                if comp.get("type") == "DefinitionPreloadComponent":
                    comp["missiles"] = [
                        {
                            "type": "UnitDefinitionListEntry",
                            "name": f"Root_UnitDefinitionList_Entry{i}",
                            "filename": jp,
                        }
                        for i, jp in enumerate(thrall_missiles, start=1)
                    ]
                    comp["overlays"] = [
                        {
                            "type": "OverlayDefinitionListEntry",
                            "name": f"Root_OverlayDefinitionList_Entry{i}",
                            "filename": jp,
                        }
                        for i, jp in enumerate(thrall_overlays, start=1)
                    ]

    thrall["entities"].extend(
        [
            {
                "type": "Entity",
                "name": "entity_vfx_siphon_ground_ring",
                "id": 3120410601,
                "components": [
                    {
                        "type": "TransformDefinitionComponent",
                        "name": "entity_vfx_siphon_ground_ring_Transform",
                        "position": {"x": 0.0, "y": 0.22, "z": 0.0},
                        "orientation": dict(IDENT_QUAT),
                        "scale": {"x": 1.38, "y": 1.38, "z": 1.38},
                        "inheritOnlyPosition": False,
                    },
                    {
                        "type": "VfxDefinitionComponent",
                        "name": "entity_vfx_siphon_ground_ring_VfxDefinition",
                        "filename": p_thrall_ring,
                        "hardKillOnDestroy": True,
                    },
                ],
            },
            {
                "type": "Entity",
                "name": "entity_vfx_siphon_ground_pool",
                "id": 3120410602,
                "components": [
                    {
                        "type": "TransformDefinitionComponent",
                        "name": "entity_vfx_siphon_ground_pool_Transform",
                        "position": {"x": 0.0, "y": 0.12, "z": 0.0},
                        "orientation": dict(IDENT_QUAT),
                        "scale": {"x": 1.12, "y": 1.12, "z": 1.12},
                        "inheritOnlyPosition": False,
                    },
                    {
                        "type": "VfxDefinitionComponent",
                        "name": "entity_vfx_siphon_ground_pool_VfxDefinition",
                        "filename": p_pool_bubble,
                        "hardKillOnDestroy": True,
                    },
                ],
            },
            {
                "type": "Entity",
                "name": "entity_vfx_siphon_body_ribbon",
                "id": 3120410603,
                "components": [
                    {
                        "type": "TransformDefinitionComponent",
                        "name": "entity_vfx_siphon_body_ribbon_Transform",
                        "position": {"x": 0.0, "y": 3.8, "z": 0.0},
                        "orientation": dict(IDENT_QUAT),
                        "scale": {"x": 1.25, "y": 1.25, "z": 1.25},
                        "inheritOnlyPosition": False,
                    },
                    {
                        "type": "VfxDefinitionComponent",
                        "name": "entity_vfx_siphon_body_ribbon_VfxDefinition",
                        "filename": p_siphon_link,
                        "hardKillOnDestroy": True,
                    },
                ],
            },
            {
                "type": "Entity",
                "name": "entity_light_siphon_crimson",
                "id": 3120410604,
                "components": [
                    {
                        "type": "TransformDefinitionComponent",
                        "name": "entity_light_siphon_crimson_Transform",
                        "position": {"x": 0.0, "y": 3.8, "z": 0.0},
                        "orientation": dict(IDENT_QUAT),
                        "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
                        "inheritOnlyPosition": False,
                    },
                    {
                        "type": "PointLightDefinitionComponent",
                        "name": "entity_light_siphon_crimson_Light",
                        "color": {"x": 1.0, "y": 0.04, "z": 0.08},
                        "power": 4200.0,
                        "radius": 7.5,
                        "attenuation": 16.0,
                        "lightMask": 19,
                        "isLocalLight": True,
                        "diffuseContribution": 1.0,
                        "specularContribution": 0.42,
                    },
                ],
            },
        ]
    )
    outputs[MOD_DATA / "hd" / "character" / "enemy" / "s2_bw_thrall.json"] = _dump_json(thrall)

    # 5. Update The Bloodwright HD Unit (data/hd/character/enemy/s2_bloodwright.json)
    #    Replace the two orange skmage_fire1 wrist censers + blood_mana heart with pure
    #    arterial crimson blood censer VFX and preload all Bloodwright missiles & overlays.
    bw_path = MOD_DATA / "hd" / "character" / "enemy" / "s2_bloodwright.json"
    bw = json.loads(bw_path.read_bytes().decode("utf-8-sig"))

    # Replace fire wrist & flame-tinted blood_mana with pure boss_bw_censer_blood.particles
    for ent in bw.get("entities", []):
        if ent.get("name") in ("entity_vfx_blood_heart", "entity_vfx_censer_left", "entity_vfx_censer_right"):
            for comp in ent.get("components", []):
                if comp.get("type") == "VfxDefinitionComponent":
                    comp["filename"] = p_censer_blood
        if ent.get("name") in ("entity_light_censer_left", "entity_light_censer_right"):
            for comp in ent.get("components", []):
                if comp.get("type") == "PointLightDefinitionComponent":
                    comp["color"] = {"x": 1.0, "y": 0.06, "z": 0.10}

    bw_missiles = [
        "data/hd/missiles/s2_bw_lance.json",
        "data/hd/missiles/s2_bw_orb.json",
        "data/hd/missiles/s2_bw_pool.json",
        "data/hd/missiles/s2_bw_guillotine.json",
        "data/hd/missiles/s2_bw_guillotine_center.json",
        "data/hd/missiles/s2_bw_exsanguinate.json",
        "data/hd/missiles/s2_bw_beam.json",
        "data/hd/missiles/s2_bw_siphon.json",
        "data/hd/missiles/s2_bw_splash.json",
    ]
    bw_overlays = [
        "data/hd/overlays/common/healing.json",
        "data/hd/overlays/amazon/receiving.json",
        "data/hd/overlays/common/vampiresteal.json",
        "data/hd/overlays/monster/tentacleheadbloodripple.json",
        "data/hd/overlays/common/blood_mana.json",
    ]

    for ent in bw.get("entities", []):
        if ent.get("name") == "entity_root":
            for comp in ent.get("components", []):
                if comp.get("type") == "DefinitionPreloadComponent":
                    comp["missiles"] = [
                        {
                            "type": "UnitDefinitionListEntry",
                            "name": f"Root_UnitDefinitionList_Entry{i}",
                            "filename": jp,
                        }
                        for i, jp in enumerate(bw_missiles, start=1)
                    ]
                    comp["overlays"] = [
                        {
                            "type": "OverlayDefinitionListEntry",
                            "name": f"Root_OverlayDefinitionList_Entry{i}",
                            "filename": jp,
                        }
                        for i, jp in enumerate(bw_overlays, start=1)
                    ]

    bw_deps = bw["dependencies"]
    bw_deps["particles"] = [
        {"path": "data/hd/vfx/particles/character/hit_react/vfx_AttackSuccess_Point.particles"},
        {"path": "data/hd/vfx/particles/character/hit_react/vfx_AttackSuccess_Slash.particles"},
        {"path": p_censer_blood},
    ]
    censer_models, censer_textures = _harvest_particle_deps(particle_bytes_map, [p_censer_blood])
    bw_seen_m = {e["path"] for e in bw_deps.get("models", [])}
    for m in censer_models:
        if m not in bw_seen_m:
            bw_deps["models"].append({"path": m})
            bw_seen_m.add(m)
    bw_seen_t = {e["path"] for e in bw_deps.get("textures", [])}
    for t in censer_textures:
        if t not in bw_seen_t:
            bw_deps["textures"].append({"path": t})
            bw_seen_t.add(t)

    bw_keep_json = [
        e for e in bw_deps.get("json", [])
        if "/missiles/" not in e["path"].lower() and "/overlays/" not in e["path"].lower()
    ]
    for jp in bw_missiles + bw_overlays:
        bw_keep_json.append({"path": jp})
    bw_deps["json"] = bw_keep_json

    outputs[bw_path] = _dump_json(bw)
    return outputs


def main() -> int:
    ap = argparse.ArgumentParser(description="Build/verify pure-blood Bloodwright D2R VFX assets.")
    ap.add_argument("--check", action="store_true", help="Verify all generated assets are up to date.")
    args = ap.parse_args()

    expected = build_expected_assets()
    if args.check:
        mismatches: List[str] = []
        for path, data in sorted(expected.items()):
            if not path.is_file():
                mismatches.append(f"MISSING: {path.relative_to(MOD_ROOT).as_posix()}")
            elif path.read_bytes() != data:
                mismatches.append(f"DRIFT:   {path.relative_to(MOD_ROOT).as_posix()}")
        if mismatches:
            for m in mismatches:
                print(m, file=sys.stderr)
            print(f"[build_bloodwright_vfx] --check FAILED ({len(mismatches)} mismatch(es)).", file=sys.stderr)
            return 1
        print(f"[build_bloodwright_vfx] --check PASSED ({len(expected)} files verified).")
        return 0

    for path, data in sorted(expected.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(f"[build_bloodwright_vfx] Generated {len(expected)} pure-blood Bloodwright VFX/unit files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
