"""Season 2 M2 Visual Asset Pipeline & Contract Generator (idempotent + --check).

Reads `scripts/season2/season2_visuals.json` and emits:
  1. KBM & Controller Crafting Table HD layouts:
       data/global/ui/layouts/season2/craftingtablehd.json
       data/global/ui/layouts/controller/season2/craftingtablehd.json
  2. 4 Fissure world objects + Town Horadric Forge HD JSONs, 3-state
     AnimationStateMachines, and binary-patched .particles + 44B RGBA ramp .textures:
       data/hd/objects/season2/...
  3. 24 scripted placeholder SpA1 v31 .sprite + .lowend.sprite icons, 4 Surge HUD
     32x32 PNG emblems, and 4 Automap 32x32 PNG markers:
       data/hd/global/ui/season2/...
  4. 24 ground item HD JSONs:
       data/hd/items/misc/season2/...
  5. Auto-generated C++20 visual & UI contract header:
       scripts/season2/s2_visual_contract.gen.h

Usage:
  python scripts/season2/build_s2_assets.py
  python scripts/season2/build_s2_assets.py --check
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import math
import struct
import sys
import zlib
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sigil_art import render_sigil_icon, render_socket_icon  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
ART_DIR = SCRIPT_DIR / "art"
MOD_ROOT = SCRIPT_DIR.parents[1]
MANIFEST_PATH = SCRIPT_DIR / "season2_visuals.json"
DEFAULT_BASE_FILES = MOD_ROOT.parent / "base-files" / "data" / "data"

# Verified D2R 44-byte RGBA texture container constants (matches supporter-portals/build_portal_assets.py).
RGBA_TEX_MAGIC = 0x2845443C
RGBA_TEX_FORMAT = 0x0102001F
RGBA_TEX_HEADER_SIZE = 44

PORTAL_GRADIENTS = (
    "t_fx_portal_gradient.texture",
    "t_fx_portal_gradient_02.texture",
    "t_fx_portal_gradient_03.texture",
)
BEACON_GRADIENT = "t_fx_flame_gradient_04.texture"
CALDERA_GRADIENTS = (
    "t_fx_flame_gradient_09.texture",
    "t_fx_flame_gradient_07.texture",
)
TIP_GRADIENT = "fx_rune_blueglowgradient.texture"


# ---------------------------------------------------------------------------
# Binary Helpers: SpA1 v31 Sprites, Deterministic PNGs, .particles & .texture
# ---------------------------------------------------------------------------

def encode_sprite_v31(image: Image.Image) -> bytes:
    """Encode an RGBA Pillow image into D2R SpA1 v31 .sprite bytes (40B header)."""
    rgba = image.convert("RGBA")
    width, height = rgba.size
    pixels = rgba.tobytes()
    return struct.pack(
        "<4sHH8I", b"SpA1", 31, width, width, height, 0, 1, 0, 0, len(pixels), 4
    ) + pixels


def encode_sprite_v31_frames(frames: List[Image.Image]) -> bytes:
    """Encode a horizontal strip of RGBA frames into a multi-frame D2R SpA1 v31 .sprite (matches FrontEnd_ButtonMed)."""
    if not frames:
        raise ValueError("encode_sprite_v31_frames requires at least 1 frame")
    fw, fh = frames[0].size
    n = len(frames)
    atlas = Image.new("RGBA", (fw * n, fh), (0, 0, 0, 0))
    for idx, fr in enumerate(frames):
        if fr.size != (fw, fh):
            raise ValueError(f"Frame {idx} size {fr.size} != {(fw, fh)}")
        atlas.paste(fr.convert("RGBA"), (idx * fw, 0))
    pixels = atlas.tobytes()
    return struct.pack(
        "<4sHH8I", b"SpA1", 31, fw, fw * n, fh, 0, n, 0, 0, len(pixels), 4
    ) + pixels


def encode_png_deterministic(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.convert("RGBA").save(buf, format="PNG", optimize=False, compress_level=6)
    return buf.getvalue()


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
    """Rewrite a PopcornFX .particles string table in-place, preserving all curves/bytecode."""
    offset = struct.unpack_from("<I", source, 20)[0]
    count = struct.unpack_from("<I", source, offset)[0]
    table = bytearray(struct.pack("<I", count))
    pos = offset + 4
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
            raise ValueError(f"Particle string exceeds 255-byte encoding: {value}")
        table += bytes([len(encoded)]) + encoded
    if pos != len(source):
        raise ValueError(f"Particle string table EOF mismatch: {pos} != {len(source)}")
    if replaced != len(replacements):
        raise ValueError(f"Expected {len(replacements)} particle string replacements, did {replaced}")
    return source[:offset] + bytes(table)


def recolor_rgba_texture_hue(src: bytes, rgb: Tuple[float, float, float]) -> bytes:
    """Recolor a 44-byte-header uncompressed RGBA .texture preserving intensity, saturation & alpha."""
    h = struct.unpack_from("<11I", src)
    if (
        h[0] != RGBA_TEX_MAGIC
        or h[1] != RGBA_TEX_FORMAT
        or h[4:9] != (1, 0, 0, 1, 4)
        or h[10] != 4
        or h[9] != h[2] * h[3] * 4
        or len(src) != RGBA_TEX_HEADER_SIZE + h[9]
    ):
        raise ValueError(f"Unsupported D2R RGBA texture header: {h}")
    dst = bytearray(src)
    r_w, g_w, b_w = rgb
    for pos in range(RGBA_TEX_HEADER_SIZE, len(src), 4):
        low = min(src[pos], src[pos + 1], src[pos + 2])
        high = max(src[pos], src[pos + 1], src[pos + 2])
        span = high - low
        dst[pos] = min(255, max(0, low + round(span * r_w)))
        dst[pos + 1] = min(255, max(0, low + round(span * g_w)))
        dst[pos + 2] = min(255, max(0, low + round(span * b_w)))
    return bytes(dst)


def recolor_rgba_ramp(src: bytes, stops_rgb: List[List[float]]) -> bytes:
    """Remap any 44-byte-header uncompressed RGBA color ramp along luminance into a 3-stop gradient."""
    h = struct.unpack_from("<11I", src)
    if (
        h[0] != RGBA_TEX_MAGIC
        or h[1] != RGBA_TEX_FORMAT
        or h[4:9] != (1, 0, 0, 1, 4)
        or h[10] != 4
        or h[9] != h[2] * h[3] * 4
        or len(src) != RGBA_TEX_HEADER_SIZE + h[9]
    ):
        raise ValueError(f"Unsupported D2R RGBA ramp texture layout: {h[:4]}, len={len(src)}")
    c0, c1, c2 = stops_rgb[0], stops_rgb[1], stops_rgb[2]
    lut: List[Tuple[int, int, int]] = []
    for i in range(256):
        t = i / 255.0
        if t <= 0.5:
            u = t * 2.0
            rgb = [c0[c] + (c1[c] - c0[c]) * u for c in range(3)]
        else:
            u = (t - 0.5) * 2.0
            rgb = [c1[c] + (c2[c] - c1[c]) * u for c in range(3)]
        lut.append(tuple(min(255, max(0, round(v * 255.0))) for v in rgb))
    dst = bytearray(src)
    for pos in range(RGBA_TEX_HEADER_SIZE, len(src), 4):
        lum = (src[pos] * 77 + src[pos + 1] * 150 + src[pos + 2] * 29) >> 8
        r, g, b = lut[lum]
        dst[pos] = r
        dst[pos + 1] = g
        dst[pos + 2] = b
    return bytes(dst)


# ---------------------------------------------------------------------------
# 1. Crafting Table HD Layouts (KBM + Controller)
# ---------------------------------------------------------------------------

def _text_style(
    color: str,
    point_size: int,
    h_align: str = "left",
    v_align: str = "center",
    *,
    font_face: str | None = None,
    handle_color_codes: bool = False,
    line_wrap: bool = False,
) -> dict:
    style: dict = {
        "fontColor": color,
        "pointSize": point_size,
        "alignment": {"h": h_align, "v": v_align},
    }
    if font_face:
        style["fontFace"] = font_face
    # Vanilla D2R quirk (verified in chronicle-vault/vault_layout.cpp): never emit dropShadow
    # alongside pipeCharacterBehavior == "handle".
    if not handle_color_codes:
        style["dropShadow"] = "$DefaultDropShadow"
    options: dict = {}
    if handle_color_codes:
        options["pipeCharacterBehavior"] = "handle"
    if line_wrap:
        options["lineWrap"] = True
    if options:
        style["options"] = options
    return style


def _btn(
    name: str,
    rect: dict,
    on_click: str,
    *,
    text: str = "",
    filename: str = "season2/ui/btn_forge",
    hovered_frame: int = 3,
    point_size: int = 24,
    text_color: str = "$LightButtonTextColor",
    visible: bool = True,
    tooltip: str | None = None,
    extra_fields: dict | None = None,
) -> dict:
    fields: dict = {
        "rect": rect,
        "filename": filename,
        "pressedFrame": 1,
        "hoveredFrame": hovered_frame,
        "disabledFrame": 2,
        "onClickMessage": on_click,
    }
    if not visible:
        fields["visible"] = False
    if text:
        fields["textString"] = text
        fields["pointSize"] = point_size
        fields["textColor"] = text_color
        fields["text/style"] = "$StyleFEButtonText"
    if tooltip:
        fields["tooltipString"] = tooltip
    if extra_fields:
        fields.update(extra_fields)
    return {"type": "ButtonWidget", "name": name, "fields": fields}


def _textbox(
    name: str,
    rect: dict,
    text: str,
    style: dict | str,
    *,
    visible: bool = True,
) -> dict:
    fields: dict = {"rect": rect, "text": text, "style": style}
    if not visible:
        fields["visible"] = False
    return {"type": "TextBoxWidget", "name": name, "fields": fields}


# 2x4 cells of 98 px -> 113.68 x 227.36 inside the 143 x 256 Horadric Cube 2x4 slot sprite
# (whose hammered-gold outer bezel maps the inner 2x4 grid to exact offset (+15, +12)).
FORGE_GRID_SCALE = 0.58


def _forge_grid_holder(holder_name: str, grid_name: str, x: int, y: int, *, visible: bool = True) -> dict:
    """A real InventoryGridWidget (2x4) the plugin binds to a transient player page.

    The grid is wrapped in a scaled Widget because a full-size 2x4 grid (196 x 392)
    is taller than the staging bay.
    """
    # The scale sits on the grid itself (as the Chronicle vault tiles do). On the holder it
    # also shrank the holder's own 114 x 228 box, so only part of the grid took the mouse.
    fields: dict = {"rect": {"x": x, "y": y, "width": 114, "height": 228}}
    if not visible:
        fields["visible"] = False
    return {
        "type": "Widget",
        "name": holder_name,
        "fields": fields,
        "children": [
            {
                "type": "InventoryGridWidget",
                "name": grid_name,
                "fields": {
                    "rect": {"x": 0, "y": 0, "width": 196, "height": 392, "scale": FORGE_GRID_SCALE},
                    "cellCount": {"x": 2, "y": 4},
                    "cellSize": "$ItemCellSize",
                    "gemSocketFilename": r"PANEL\gemsocket",
                },
            }
        ],
    }


def _affinity_emblem_widgets(prefix: str, rect: dict, *, suffix: str = "") -> List[dict]:
    """Emit 6 stacked affinity emblem ImageWidgets (Blood visible by default; toggled by client_ui)."""
    specs = (
        ("Blood", "season2/items/s2_craft_blood", True),
        ("Iron", "season2/items/s2_craft_iron", False),
        ("Storm", "season2/items/s2_craft_storm", False),
        ("Quicksilver", "season2/items/s2_craft_quicksilver", False),
        ("Coven", "season2/items/s2_craft_coven", False),
        ("Aether", "season2/items/s2_craft_aether", False),
    )
    out = []
    for fam_name, sprite_path, default_vis in specs:
        fields: dict = {"rect": dict(rect), "filename": sprite_path}
        if not default_vis:
            fields["visible"] = False
        out.append({"type": "ImageWidget", "name": f"{prefix}{fam_name}{suffix}", "fields": fields})
    return out


def build_kbm_layout(manifest: dict) -> dict:
    """Build data/global/ui/layouts/season2-crafting/craftingtablehd.json (1162 x 1507)."""
    ui_cfg = manifest["crafting_table_ui"]
    action_prefix = ui_cfg["message_channel"]  # PanelManager:TogglePanel:season2-crafting
    close_msg = ui_cfg["close_message"]        # PanelManager:ClosePanel:season2-crafting/CraftingTable

    def msg(action: str) -> str:
        return f"{action_prefix}/{action}"

    offer_cards = []
    for i in range(3):
        card_y = i * 260
        emblem_rect = {"x": 28, "y": 78, "width": 68, "height": 68}
        card_children = [
            {
                "type": "ButtonWidget",
                "name": f"OfferSelectHit{i}",
                "fields": {
                    "rect": {"x": 0, "y": 0, "width": 984, "height": 248},
                    "filename": "season2/ui/offer_card_bg",
                    "pressedFrame": 1,
                    "hoveredFrame": 3,
                    "disabledFrame": 2,
                    "onClickMessage": msg(f"SelectOffer{i}"),
                },
            },
            {
                "type": "ImageWidget",
                "name": f"OfferIcon{i}",
                "fields": {
                    "visible": False,
                    "rect": dict(emblem_rect),
                    "filename": "season2/items/s2_craft_blood",
                },
            },
            *_affinity_emblem_widgets(f"Offer{i}Emblem", emblem_rect),
            _textbox(
                f"OfferTitle{i}",
                {"x": 26, "y": 14, "width": 700, "height": 38},
                f"Rift Craft Offer #{i + 1}",
                _text_style("$FontColorLightGold", 26, "left", "center"),
            ),
            _textbox(
                f"OfferRarityBadge{i}",
                {"x": 738, "y": 14, "width": 220, "height": 38},
                "COMMON",
                _text_style("$FontColorGoldYellow", 21, "right", "center"),
            ),
            _textbox(
                f"OfferDesc{i}",
                {"x": 114, "y": 70, "width": 844, "height": 62},
                "Select this craft to forge on your staged item or Take it as a tradeable Rift Sigil.",
                _text_style("$FontColorWhite", 21, "left", "top", line_wrap=True),
            ),
            _textbox(
                f"OfferFamilyTag{i}",
                {"x": 114, "y": 136, "width": 418, "height": 26},
                "Affinity-weighted Hellrift craft",
                _text_style("$FontColorBeige", 19, "left", "center"),
            ),
            _textbox(
                f"OfferUses{i}",
                {"x": 114, "y": 164, "width": 418, "height": 26},
                "1 Use Remaining",
                _text_style("$FontColorDarkGrayGold", 19, "left", "center"),
            ),
            {
                "type": "Widget",
                "name": f"VolatileOddsStrip{i}",
                "fields": {
                    "visible": False,
                    "rect": {"x": 114, "y": 190, "width": 418, "height": 4},
                },
            },
            _textbox(
                f"VolatileOddsText{i}",
                {"x": 114, "y": 194, "width": 418, "height": 44},
                "10% Great Surge | 65% Surge | 25% RUIN",
                _text_style("$FontColorWhite", 18, "left", "top", line_wrap=True, handle_color_codes=True),
                visible=False,
            ),
            _btn(
                f"ApplyBtn{i}",
                {"x": 544, "y": 174, "width": 206, "height": 56},
                msg(f"ApplyOffer{i}"),
                text="Forge",
                filename="season2/ui/btn_forge",
                hovered_frame=3,
                point_size=24,
                tooltip="Apply this craft immediately to the staged equipment",
            ),
            _btn(
                f"ItemizeBtn{i}",
                {"x": 762, "y": 174, "width": 206, "height": 56},
                msg(f"ItemizeOffer{i}"),
                text="Take",
                filename="season2/ui/btn_take",
                hovered_frame=3,
                point_size=24,
                tooltip="Store this craft as a tradeable 1x1 Rift Sigil in your inventory",
            ),
        ]
        offer_cards.append(
            {
                "type": "Widget",
                "name": f"OfferCard{i}",
                "fields": {"rect": {"x": 0, "y": card_y, "width": 984, "height": 248}},
                "children": card_children,
            }
        )

    graft_candidates = [
        _btn(
            f"GraftCandidateBtn{k}",
            {"x": 358, "y": 44 + k * 44, "width": 624, "height": 40},
            msg(f"PickGraftProp{k}"),
            text=f"Candidate Property #{k + 1}",
            filename="season2/ui/btn_wide_row",
            hovered_frame=3,
            point_size=20,
        )
        for k in range(5)
    ]

    affix_options = [
        _btn(
            f"AffixOptionBtn{k}",
            {"x": 14, "y": 78 + k * 96, "width": 956, "height": 82},
            msg(f"PickAffix{k}"),
            text=f"Affix Option #{k + 1}",
            filename="season2/ui/btn_affix_row",
            hovered_frame=3,
            point_size=22,
        )
        for k in range(6)
    ]

    header_emblem_rect = {"x": 92, "y": 154, "width": 44, "height": 44}

    return {
        "type": "Panel",
        "name": ui_cfg["panel_name"],
        "fields": {
            "priority": ui_cfg["kbm_layout"]["priority"],
            "anchor": ui_cfg["kbm_layout"]["anchor"],
            "rect": ui_cfg["kbm_layout"]["rect"],
        },
        "children": [
            {
                "type": "ClickCatcherWidget",
                "name": "ClickCatcher",
                "fields": {"rect": {"x": 0, "y": 0, "width": 1162, "height": 1507}},
            },
            {
                "type": "ImageWidget",
                "name": "Background",
                "fields": {
                    "filename": "season2/ui/crafting_table_bg",
                    "rect": {"x": 0, "y": 0, "width": 1162, "height": 1507},
                },
            },
            _textbox(
                "HeaderTitle",
                {"x": 91, "y": 64, "width": 972, "height": 71},
                "RIFT ALTAR",
                "$StyleTitleBlock",
            ),
            _btn(
                "CloseBtn",
                {"x": 1075, "y": 9, "width": 83, "height": 84},
                close_msg,
                filename="PANEL\\closebtn_4x",
                hovered_frame=3,
                tooltip="@strClose",
                extra_fields={"sound": "cursor_close_window_hd"},
            ),
            {
                "type": "ImageWidget",
                "name": "HeaderEmblem",
                "fields": {
                    "visible": False,
                    "rect": dict(header_emblem_rect),
                    "filename": "season2/items/s2_craft_blood",
                },
            },
            *_affinity_emblem_widgets("HeaderEmblem", header_emblem_rect),
            _textbox(
                "FavouredPill",
                {"x": 148, "y": 154, "width": 920, "height": 44},
                "Stage equipment to forge, or click Take to itemize a Rift Sigil",
                _text_style("$FontColorBeige", 22, "left", "center"),
            ),
            {
                "type": "Widget",
                "name": "SingleTargetGroup",
                "fields": {"rect": {"x": 79, "y": 208, "width": 1004, "height": 298}},
                "children": [
                    {
                        "type": "ImageWidget",
                        "name": "TargetSlotFrame",
                        "fields": {
                            "rect": {"x": 20, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame",
                        },
                    },
                    _btn(
                        "TargetItemDropCatcher",
                        {"x": 20, "y": 12, "width": 143, "height": 256},
                        msg("ClickTargetSlot"),
                        filename="season2/ui/slot_frame",
                        hovered_frame=3,
                        tooltip="Click with an item on your cursor to stage it, or click empty-handed to clear",
                    ),
                    {
                        "type": "ImageWidget",
                        "name": "TargetItemSprite",
                        "fields": {
                            "visible": False,
                            "rect": {"x": 35, "y": 24, "width": 114, "height": 227},
                            "filename": "season2/items/s2_craft_blood",
                        },
                    },
                    _textbox(
                        "TargetItemTitle",
                        {"x": 188, "y": 20, "width": 792, "height": 42},
                        "Stage Equipment",
                        _text_style("$FontColorLightGold", 30, "left", "center"),
                    ),
                    _textbox(
                        "TargetItemStatus",
                        {"x": 188, "y": 68, "width": 792, "height": 36},
                        "No item staged",
                        _text_style("$FontColorWhite", 24, "left", "center", handle_color_codes=True),
                    ),
                    _textbox(
                        "TargetItemEligibility",
                        {"x": 188, "y": 112, "width": 792, "height": 108},
                        "Click the Forging Socket with an item on your cursor to inspect eligibility, or click Take on any offer to save it as a tradeable Sigil.",
                        _text_style("$FontColorBeige", 21, "left", "top", line_wrap=True),
                    ),
                    _textbox(
                        "TargetItemHint",
                        {"x": 188, "y": 228, "width": 792, "height": 40},
                        "Click socket to stage or clear cursor item",
                        _text_style("$FontColorDarkGrayGold", 20, "left", "center"),
                    ),
                ],
            },
            {
                "type": "Widget",
                "name": "GraftPreviewGroup",
                "fields": {
                    "visible": False,
                    "rect": {"x": 79, "y": 208, "width": 1004, "height": 298},
                },
                "children": [
                    {
                        "type": "ImageWidget",
                        "name": "GraftRareFrame",
                        "fields": {
                            "rect": {"x": 20, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame_graft",
                        },
                    },
                    _btn(
                        "GraftRareSlot",
                        {"x": 20, "y": 12, "width": 143, "height": 256},
                        msg("ClickTargetSlot"),
                        filename="season2/ui/slot_frame_graft",
                        hovered_frame=3,
                        tooltip="Target Rare equipment that receives the grafted Unique property",
                    ),
                    {
                        "type": "ImageWidget",
                        "name": "GraftRareSprite",
                        "fields": {
                            "visible": False,
                            "rect": {"x": 35, "y": 24, "width": 114, "height": 227},
                            "filename": "season2/items/s2_craft_quicksilver",
                        },
                    },
                    _textbox(
                        "GraftRareLabel",
                        {"x": 20, "y": 270, "width": 143, "height": 22},
                        "Target Rare",
                        _text_style("$FontColorYellow", 19, "center", "center"),
                    ),
                    _textbox(
                        "GraftArrow",
                        {"x": 166, "y": 118, "width": 28, "height": 40},
                        "\u2190",
                        _text_style("$FontColorGoldYellow", 32, "center", "center", font_face="BlizzardGlobal"),
                    ),
                    {
                        "type": "ImageWidget",
                        "name": "GraftUniqueFrame",
                        "fields": {
                            "rect": {"x": 196, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame_sacrifice",
                        },
                    },
                    _btn(
                        "GraftUniqueSlot",
                        {"x": 196, "y": 12, "width": 143, "height": 256},
                        msg("ClickSacrificeSlot"),
                        filename="season2/ui/slot_frame_sacrifice",
                        hovered_frame=3,
                        tooltip="Matching-slot Unique to sacrifice (DESTROYED on Graft)",
                    ),
                    {
                        "type": "ImageWidget",
                        "name": "GraftUniqueSprite",
                        "fields": {
                            "visible": False,
                            "rect": {"x": 211, "y": 24, "width": 114, "height": 227},
                            "filename": "season2/items/s2_craft_blood",
                        },
                    },
                    _textbox(
                        "GraftUniqueLabel",
                        {"x": 196, "y": 270, "width": 143, "height": 22},
                        "Sacrifice Unique",
                        _text_style("$FontColorRed", 19, "center", "center"),
                    ),
                    _textbox(
                        "GraftPreviewHeader",
                        {"x": 358, "y": 10, "width": 624, "height": 30},
                        "Eligible Graft Properties (Pick 1):",
                        _text_style("$FontColorGoldYellow", 22, "left", "center"),
                    ),
                    *graft_candidates,
                    _textbox(
                        "GraftWarningLine",
                        {"x": 358, "y": 266, "width": 624, "height": 24},
                        "Warning: Sacrificed Unique is permanently destroyed!",
                        _text_style("$FontColorRed", 18, "left", "center"),
                    ),
                ],
            },
            # Real item grids over the Horadric Cube 2x4 slot frames (group origin (79,208) + slot (20,12) + bezel (15,12)).
            _forge_grid_holder("ForgeGridHolder", "ForgeGrid", 79 + 20 + 15, 208 + 12 + 12),
            _forge_grid_holder("SacrificeGridHolder", "SacrificeGrid", 79 + 196 + 15, 208 + 12 + 12, visible=False),
            _textbox(
                "OffersHeader",
                {"x": 236, "y": 514, "width": 690, "height": 44},
                "AVAILABLE RIFT CRAFTS",
                _text_style("$FontColorGoldYellow", 23, "center", "center"),
            ),
            {
                "type": "Widget",
                "name": "OffersListGroup",
                "fields": {"rect": {"x": 89, "y": 576, "width": 984, "height": 776}},
                "children": offer_cards,
            },
            {
                "type": "Widget",
                "name": "AffixPickerGroup",
                "fields": {
                    "visible": False,
                    "rect": {"x": 89, "y": 576, "width": 984, "height": 776},
                },
                "children": [
                    _textbox(
                        "AffixPickerTitle",
                        {"x": 16, "y": 10, "width": 740, "height": 48},
                        "Choose Target Affix",
                        _text_style("$FontColorGoldYellow", 28, "left", "center"),
                    ),
                    _btn(
                        "AffixPickerBackBtn",
                        {"x": 764, "y": 8, "width": 206, "height": 56},
                        msg("AffixPickerBack"),
                        text="Back",
                        filename="season2/ui/btn_take",
                        hovered_frame=3,
                        point_size=24,
                    ),
                    *affix_options,
                    _btn(
                        "AffixPickerConfirmBtn",
                        {"x": 630, "y": 706, "width": 340, "height": 56},
                        msg("ConfirmAffixPick"),
                        text="Confirm Choice",
                        filename="season2/ui/btn_forge_token",
                        hovered_frame=3,
                        point_size=24,
                    ),
                ],
            },
            _textbox(
                "FooterStatusText",
                {"x": 98, "y": 1378, "width": 620, "height": 54},
                "Ready to forge — select an offer above.",
                _text_style("$FontColorBeige", 20, "left", "center", handle_color_codes=True),
            ),
            _btn(
                "ForgeTokenSlotBtn",
                {"x": 732, "y": 1377, "width": 340, "height": 56},
                msg("ClickForgeTokenSlot"),
                text="Stage Rift Sigil",
                filename="season2/ui/btn_forge_token",
                hovered_frame=3,
                point_size=20,
                visible=False,
                tooltip="Stage an itemized Rift Sigil or Soulstone from your cursor",
            ),
        ],
    }


def build_controller_layout(manifest: dict) -> dict:
    """Build season2-crafting controller layouts (1305 x 1421)."""
    ui_cfg = manifest["crafting_table_ui"]
    action_prefix = ui_cfg["message_channel"]
    close_msg = ui_cfg["close_message"]
    focus_img = "Controller/HoverImages/FrontEndButtonMed"

    def msg(action: str) -> str:
        return f"{action_prefix}/{action}"

    def ctrl_nav(up=None, down=None, left=None, right=None) -> dict:
        nav: dict = {}
        if up is not None:
            nav["up"] = up if isinstance(up, dict) else {"name": up}
        if down is not None:
            nav["down"] = down if isinstance(down, dict) else {"name": down}
        if left is not None:
            nav["left"] = left if isinstance(left, dict) else {"name": left}
        if right is not None:
            nav["right"] = right if isinstance(right, dict) else {"name": right}
        return nav

    panel_right = {"panelBoundary": True}

    offer_cards = []
    for i in range(3):
        up_target = "TargetItemDropCatcher" if i == 0 else f"OfferSelectHit{i - 1}"
        down_target = f"OfferSelectHit{i + 1}" if i < 2 else "ForgeTokenSlotBtn"
        emblem_rect = {"x": 28, "y": 76, "width": 68, "height": 68}
        offer_cards.append(
            {
                "type": "Widget",
                "name": f"OfferCard{i}",
                "fields": {"rect": {"x": 0, "y": i * 256, "width": 1177, "height": 244}},
                "children": [
                    {
                        "type": "ButtonWidget",
                        "name": f"OfferSelectHit{i}",
                        "fields": {
                            "rect": {"x": 0, "y": 0, "width": 1177, "height": 244},
                            "filename": "season2/ui/offer_card_ctrl_bg",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "focusIndicatorOffset": {"x": 0, "y": 0},
                            "onClickMessage": msg(f"SelectOffer{i}"),
                            "navigation": ctrl_nav(up=up_target, down=down_target, right=panel_right),
                        },
                    },
                    {
                        "type": "ImageWidget",
                        "name": f"OfferIcon{i}",
                        "fields": {"visible": False, "rect": dict(emblem_rect)},
                    },
                    *_affinity_emblem_widgets(f"Offer{i}Emblem", emblem_rect),
                    {
                        "type": "TextBoxWidget",
                        "name": f"OfferTitle{i}",
                        "fields": {"rect": {"x": 26, "y": 14, "width": 860, "height": 38}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": f"OfferRarityBadge{i}",
                        "fields": {"rect": {"x": 920, "y": 14, "width": 230, "height": 38}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": f"OfferDesc{i}",
                        "fields": {"rect": {"x": 114, "y": 68, "width": 1036, "height": 60}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": f"OfferFamilyTag{i}",
                        "fields": {"rect": {"x": 114, "y": 132, "width": 608, "height": 26}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": f"OfferUses{i}",
                        "fields": {"rect": {"x": 114, "y": 160, "width": 608, "height": 26}},
                    },
                    {
                        "type": "Widget",
                        "name": f"VolatileOddsStrip{i}",
                        "fields": {"visible": False, "rect": {"x": 114, "y": 186, "width": 608, "height": 4}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": f"VolatileOddsText{i}",
                        "fields": {"visible": False, "rect": {"x": 114, "y": 190, "width": 608, "height": 44}},
                    },
                    {
                        "type": "ButtonWidget",
                        "name": f"ApplyBtn{i}",
                        "fields": {
                            "rect": {"x": 736, "y": 170, "width": 206, "height": 56},
                            "filename": "season2/ui/btn_forge",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "onClickMessage": msg(f"ApplyOffer{i}"),
                            "navigation": ctrl_nav(up=f"OfferSelectHit{i}", right=f"ItemizeBtn{i}"),
                        },
                    },
                    {
                        "type": "ButtonWidget",
                        "name": f"ItemizeBtn{i}",
                        "fields": {
                            "rect": {"x": 954, "y": 170, "width": 206, "height": 56},
                            "filename": "season2/ui/btn_take",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "onClickMessage": msg(f"ItemizeOffer{i}"),
                            "navigation": ctrl_nav(up=f"OfferSelectHit{i}", left=f"ApplyBtn{i}", right=panel_right),
                        },
                    },
                ],
            }
        )

    graft_candidates = []
    for k in range(5):
        graft_candidates.append(
            {
                "type": "ButtonWidget",
                "name": f"GraftCandidateBtn{k}",
                "fields": {
                    "rect": {"x": 358, "y": 44 + k * 44, "width": 816, "height": 40},
                    "filename": "season2/ui/btn_wide_row",
                    "pressedFrame": 1,
                    "hoveredFrame": 3,
                    "disabledFrame": 2,
                    "focusIndicatorFilename": focus_img,
                    "onClickMessage": msg(f"PickGraftProp{k}"),
                    "navigation": ctrl_nav(
                        up=f"GraftCandidateBtn{k - 1}" if k > 0 else "GraftUniqueSlot",
                        down=f"GraftCandidateBtn{k + 1}" if k < 4 else "OfferSelectHit0",
                        left="GraftUniqueSlot",
                        right=panel_right,
                    ),
                },
            }
        )

    affix_options = []
    for k in range(6):
        affix_options.append(
            {
                "type": "ButtonWidget",
                "name": f"AffixOptionBtn{k}",
                "fields": {
                    "rect": {"x": 14, "y": 72 + k * 96, "width": 1146, "height": 82},
                    "filename": "season2/ui/btn_affix_row",
                    "pressedFrame": 1,
                    "hoveredFrame": 3,
                    "disabledFrame": 2,
                    "focusIndicatorFilename": focus_img,
                    "onClickMessage": msg(f"PickAffix{k}"),
                    "navigation": ctrl_nav(
                        up=f"AffixOptionBtn{k - 1}" if k > 0 else "AffixPickerBackBtn",
                        down=f"AffixOptionBtn{k + 1}" if k < 5 else "AffixPickerConfirmBtn",
                        right=panel_right,
                    ),
                },
            }
        )

    ctrl_header_emblem_rect = {"x": 74, "y": 58, "width": 60, "height": 60}

    return {
        "basedOn": ui_cfg["controller_layout"]["based_on"],
        "type": "Panel",
        "name": ui_cfg["panel_name"],
        "fields": {
            "rect": "$ConsoleLeftPanelRect",
            "defaultWidget": "OfferSelectHit0",
        },
        "children": [
            {
                "type": "ClickCatcherWidget",
                "name": "ClickCatcher",
                "fields": {"rect": {"x": 0, "y": 0, "width": 1305, "height": 1421}, "fitToParent": True},
            },
            {
                "type": "ImageWidget",
                "name": "Background",
                "fields": {
                    "filename": "season2/ui/crafting_table_ctrl_bg",
                    "rect": {"x": 0, "y": 0, "width": 1305, "height": 1421},
                },
            },
            {
                "type": "ImageWidget",
                "name": "HeaderEmblem",
                "fields": {"visible": False, "rect": dict(ctrl_header_emblem_rect)},
            },
            *_affinity_emblem_widgets("HeaderEmblem", ctrl_header_emblem_rect),
            {
                "type": "TextBoxWidget",
                "name": "HeaderTitle",
                "fields": {
                    "rect": {"x": 150, "y": 50, "width": 990, "height": 42},
                    "style": _text_style("$FontColorGoldYellow", 34, "left", "center"),
                },
            },
            {
                "type": "TextBoxWidget",
                "name": "FavouredPill",
                "fields": {"rect": {"x": 150, "y": 94, "width": 990, "height": 34}},
            },
            {
                "type": "ButtonWidget",
                "name": "CloseBtn",
                "fields": {
                    "rect": {"x": 1168, "y": 54, "width": 68, "height": 68},
                    "onClickMessage": close_msg,
                },
            },
            {
                "type": "Widget",
                "name": "SingleTargetGroup",
                "fields": {"rect": {"x": 54, "y": 140, "width": 1197, "height": 298}},
                "children": [
                    {
                        "type": "ImageWidget",
                        "name": "TargetSlotFrame",
                        "fields": {
                            "rect": {"x": 20, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame",
                        },
                    },
                    {
                        "type": "ButtonWidget",
                        "name": "TargetItemDropCatcher",
                        "fields": {
                            "rect": {"x": 20, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "onClickMessage": msg("ClickTargetSlot"),
                            "navigation": ctrl_nav(down="OfferSelectHit0", right=panel_right),
                        },
                    },
                    {
                        "type": "ImageWidget",
                        "name": "TargetItemSprite",
                        "fields": {"visible": False, "rect": {"x": 35, "y": 24, "width": 114, "height": 227}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "TargetItemTitle",
                        "fields": {"rect": {"x": 188, "y": 20, "width": 986, "height": 42}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "TargetItemStatus",
                        "fields": {"rect": {"x": 188, "y": 68, "width": 986, "height": 36}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "TargetItemEligibility",
                        "fields": {"rect": {"x": 188, "y": 112, "width": 986, "height": 108}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "TargetItemHint",
                        "fields": {"rect": {"x": 188, "y": 228, "width": 986, "height": 40}},
                    },
                ],
            },
            {
                "type": "Widget",
                "name": "GraftPreviewGroup",
                "fields": {"visible": False, "rect": {"x": 54, "y": 140, "width": 1197, "height": 298}},
                "children": [
                    {
                        "type": "ImageWidget",
                        "name": "GraftRareFrame",
                        "fields": {
                            "rect": {"x": 20, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame_graft",
                        },
                    },
                    {
                        "type": "ButtonWidget",
                        "name": "GraftRareSlot",
                        "fields": {
                            "rect": {"x": 20, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame_graft",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "onClickMessage": msg("ClickTargetSlot"),
                            "navigation": ctrl_nav(right="GraftUniqueSlot", down="OfferSelectHit0"),
                        },
                    },
                    {
                        "type": "ImageWidget",
                        "name": "GraftRareSprite",
                        "fields": {"visible": False, "rect": {"x": 35, "y": 24, "width": 114, "height": 227}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "GraftRareLabel",
                        "fields": {"rect": {"x": 20, "y": 270, "width": 143, "height": 22}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "GraftArrow",
                        "fields": {"rect": {"x": 166, "y": 118, "width": 28, "height": 40}},
                    },
                    {
                        "type": "ImageWidget",
                        "name": "GraftUniqueFrame",
                        "fields": {
                            "rect": {"x": 196, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame_sacrifice",
                        },
                    },
                    {
                        "type": "ButtonWidget",
                        "name": "GraftUniqueSlot",
                        "fields": {
                            "rect": {"x": 196, "y": 12, "width": 143, "height": 256},
                            "filename": "season2/ui/slot_frame_sacrifice",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "onClickMessage": msg("ClickSacrificeSlot"),
                            "navigation": ctrl_nav(left="GraftRareSlot", right="GraftCandidateBtn0", down="OfferSelectHit0"),
                        },
                    },
                    {
                        "type": "ImageWidget",
                        "name": "GraftUniqueSprite",
                        "fields": {"visible": False, "rect": {"x": 211, "y": 24, "width": 114, "height": 227}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "GraftUniqueLabel",
                        "fields": {"rect": {"x": 196, "y": 270, "width": 143, "height": 22}},
                    },
                    {
                        "type": "TextBoxWidget",
                        "name": "GraftPreviewHeader",
                        "fields": {"rect": {"x": 358, "y": 10, "width": 816, "height": 30}},
                    },
                    *graft_candidates,
                    {
                        "type": "TextBoxWidget",
                        "name": "GraftWarningLine",
                        "fields": {"rect": {"x": 358, "y": 266, "width": 816, "height": 24}},
                    },
                ],
            },
            _forge_grid_holder("ForgeGridHolder", "ForgeGrid", 54 + 20 + 15, 140 + 12 + 12),
            _forge_grid_holder("SacrificeGridHolder", "SacrificeGrid", 54 + 196 + 15, 140 + 12 + 12, visible=False),
            {
                "type": "TextBoxWidget",
                "name": "OffersHeader",
                "fields": {"rect": {"x": 240, "y": 444, "width": 825, "height": 44}},
            },
            {
                "type": "Widget",
                "name": "OffersListGroup",
                "fields": {"rect": {"x": 64, "y": 504, "width": 1177, "height": 764}},
                "children": offer_cards,
            },
            {
                "type": "Widget",
                "name": "AffixPickerGroup",
                "fields": {"visible": False, "rect": {"x": 64, "y": 504, "width": 1177, "height": 764}},
                "children": [
                    {
                        "type": "TextBoxWidget",
                        "name": "AffixPickerTitle",
                        "fields": {"rect": {"x": 16, "y": 10, "width": 920, "height": 44}},
                    },
                    {
                        "type": "ButtonWidget",
                        "name": "AffixPickerBackBtn",
                        "fields": {
                            "rect": {"x": 954, "y": 8, "width": 206, "height": 56},
                            "filename": "season2/ui/btn_take",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "onClickMessage": msg("AffixPickerBack"),
                            "navigation": ctrl_nav(down="AffixOptionBtn0", right=panel_right),
                        },
                    },
                    *affix_options,
                    {
                        "type": "ButtonWidget",
                        "name": "AffixPickerConfirmBtn",
                        "fields": {
                            "rect": {"x": 820, "y": 696, "width": 340, "height": 56},
                            "filename": "season2/ui/btn_forge_token",
                            "pressedFrame": 1,
                            "hoveredFrame": 3,
                            "disabledFrame": 2,
                            "focusIndicatorFilename": focus_img,
                            "onClickMessage": msg("ConfirmAffixPick"),
                            "navigation": ctrl_nav(up="AffixOptionBtn5", right=panel_right),
                        },
                    },
                ],
            },
            {
                "type": "TextBoxWidget",
                "name": "FooterStatusText",
                "fields": {"rect": {"x": 74, "y": 1294, "width": 790, "height": 54}},
            },
            {
                "type": "ButtonWidget",
                "name": "ForgeTokenSlotBtn",
                "fields": {
                    "visible": False,
                    "rect": {"x": 896, "y": 1293, "width": 340, "height": 56},
                    "filename": "season2/ui/btn_forge_token",
                    "pressedFrame": 1,
                    "hoveredFrame": 3,
                    "disabledFrame": 2,
                    "focusIndicatorFilename": focus_img,
                    "onClickMessage": msg("ClickForgeTokenSlot"),
                    "navigation": ctrl_nav(up="OfferSelectHit2", right=panel_right),
                },
            },
        ],
    }


# ---------------------------------------------------------------------------
# 2. World Objects, State Machines & Binary-Patched Particle VFX
# ---------------------------------------------------------------------------

def _build_3state_machine(name: str, stock_sm: dict | None, active_audio_id: str) -> dict:
    """Build a verified 3-state (Neutral=0, Operating=1, Opened=2) AnimationStateMachine."""
    if stock_sm:
        sm = copy.deepcopy(stock_sm)
        sm["name"] = f"{name}_statemachine"
        for st in sm.get("states", []):
            if st.get("stateId") == 1 and active_audio_id:
                st["audioId"] = active_audio_id
        return sm
    return {
        "dependencies": {
            "particles": [], "models": [], "skeletons": [], "animations": [],
            "textures": [], "physics": [], "json": [], "variantdata": [],
            "objecteffects": [], "other": [],
        },
        "type": "AnimationStateMachine",
        "name": f"{name}_statemachine",
        "unitType": "UNIT_OBJECT",
        "animations": [],
        "states": [
            {"type": "AnimationState", "name": "Neutral", "_name": "", "audioId": "", "loopCount": 0, "stateId": 0, "enableVfxAttributes": False, "modeId": 0, "skillIndex": -1, "stepIndex": 0, "animationBindings": {}, "enterEvents": [], "exitEvents": [], "exitBlendType": 0},
            {"type": "AnimationState", "name": "Operating", "_name": "", "audioId": active_audio_id, "loopCount": 0, "stateId": 1, "enableVfxAttributes": False, "modeId": 1, "skillIndex": -1, "stepIndex": 0, "animationBindings": {}, "enterEvents": [], "exitEvents": [], "exitBlendType": 0},
            {"type": "AnimationState", "name": "Opened", "_name": "", "audioId": "", "loopCount": 0, "stateId": 2, "enableVfxAttributes": False, "modeId": 2, "skillIndex": -1, "stepIndex": 0, "animationBindings": {}, "enterEvents": [], "exitEvents": [], "exitBlendType": 0},
        ],
        "transitions": [
            {"type": "AnimationTransitionGroup", "name": "Neutral_transitions", "from": 0, "settings": [{"type": "AnimationTransitionItem", "name": "Neutral_to_Operating", "crossfadeSeconds": 0.05, "to": 1}, {"type": "AnimationTransitionItem", "name": "Neutral_to_Opened", "crossfadeSeconds": 0.05, "to": 2}]},
            {"type": "AnimationTransitionGroup", "name": "Operating_transitions", "from": 1, "settings": [{"type": "AnimationTransitionItem", "name": "Operating_to_Neutral", "crossfadeSeconds": 0.05, "to": 0}, {"type": "AnimationTransitionItem", "name": "Operating_to_Opened", "crossfadeSeconds": 0.05, "to": 2}]},
            {"type": "AnimationTransitionGroup", "name": "Opened_transitions", "from": 2, "settings": [{"type": "AnimationTransitionItem", "name": "Opened_to_Neutral", "crossfadeSeconds": 0.05, "to": 0}, {"type": "AnimationTransitionItem", "name": "Opened_to_Operating", "crossfadeSeconds": 0.05, "to": 1}]},
        ],
    }


def _load_stock_json(base_files: Path, rel: str) -> dict:
    p = base_files / rel
    if not p.exists():
        raise FileNotFoundError(f"Missing base-files stock asset: {p}")
    return json.loads(p.read_text(encoding="utf-8-sig"))


def _yaw_quat(degrees: float) -> dict:
    half = math.radians(degrees) * 0.5
    return {"x": 0.0, "y": round(math.sin(half), 7), "z": 0.0, "w": round(math.cos(half), 7)}


def _quat_conj(q: dict) -> dict:
    return {"x": -float(q["x"]), "y": -float(q["y"]), "z": -float(q["z"]), "w": float(q["w"])}


def _quat_mul(a: dict, b: dict) -> dict:
    ax, ay, az, aw = float(a["x"]), float(a["y"]), float(a["z"]), float(a["w"])
    bx, by, bz, bw = float(b["x"]), float(b["y"]), float(b["z"]), float(b["w"])
    return {
        "x": round(aw * bx + ax * bw + ay * bz - az * by, 7),
        "y": round(aw * by - ax * bz + ay * bw + az * bx, 7),
        "z": round(aw * bz + ax * by - ay * bx + az * bw, 7),
        "w": round(aw * bw - ax * bx - ay * by - az * bz, 7),
    }


def _quat_rot_vec(q: dict, v: Tuple[float, float, float]) -> dict:
    qx, qy, qz, qw = float(q["x"]), float(q["y"]), float(q["z"]), float(q["w"])
    vx, vy, vz = v
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return {
        "x": round(vx + qw * tx + (qy * tz - qz * ty), 4),
        "y": round(vy + qw * ty + (qz * tx - qx * tz), 4),
        "z": round(vz + qw * tz + (qx * ty - qy * tx), 4),
    }


def _get_root_rotation(unit: dict) -> dict:
    for ent in unit.get("entities", []):
        for comp in ent.get("components", []):
            if comp.get("type") == "UnitRootComponent":
                ro = comp.get("rotationOverride")
                if isinstance(ro, dict) and all(k in ro for k in ("x", "y", "z", "w")):
                    return ro
    return {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}


def _unique_entity_id(name: str, used: set) -> int:
    eid = zlib.crc32(name.encode("utf-8")) & 0xFFFFFFFF
    while eid == 0 or eid in used:
        eid = (eid + 1) & 0xFFFFFFFF
    used.add(eid)
    return eid


def _add_dep(unit: dict, kind: str, path: str) -> None:
    bucket = unit["dependencies"].setdefault(kind, [])
    low = path.lower()
    if not any(e["path"].lower() == low for e in bucket):
        bucket.append({"path": path})


def _resolve_asset_exists(rel_data_path: str, base_files: Path, generated_outputs: Dict[Path, bytes]) -> bool:
    """Verify a data/hd/... path exists either in our generated outputs, mod data/, or base-files/."""
    if not rel_data_path.startswith("data/"):
        return False
    mod_p = MOD_ROOT / rel_data_path
    if mod_p in generated_outputs or mod_p.exists():
        return True
    bf_rel = rel_data_path[len("data/"):]
    bf_p = base_files / bf_rel
    if bf_p.exists():
        return True
    if bf_rel.lower().endswith(".model"):
        lod0 = base_files / (bf_rel[:-6] + "_lod0.model")
        if lod0.exists():
            return True
    return False


def _load_particle_bytes(rel_data_path: str, base_files: Path, outputs: Dict[Path, bytes]) -> bytes:
    mod_p = MOD_ROOT / rel_data_path
    if mod_p in outputs:
        return outputs[mod_p]
    if mod_p.exists():
        return mod_p.read_bytes()
    bf_p = base_files / rel_data_path[len("data/"):]
    if bf_p.exists():
        return bf_p.read_bytes()
    raise FileNotFoundError(f"Missing particle binary for dependency harvest: {rel_data_path}")


def _harvest_particle_dependencies(
    unit: dict,
    base_files: Path,
    outputs: Dict[Path, bytes],
) -> Tuple[int, int]:
    """Auto-harvest every .texture and .model embedded inside all referenced .particles into UnitDefinition.dependencies."""
    added_tex = 0
    added_mdl = 0
    existing_tex = {e["path"].lower() for e in unit["dependencies"].get("textures", [])}
    existing_mdl = {e["path"].lower() for e in unit["dependencies"].get("models", [])}

    for entry in list(unit["dependencies"].get("particles", [])):
        raw = _load_particle_bytes(entry["path"], base_files, outputs)
        for s in extract_particle_strings(raw):
            if not s.startswith("data/hd/"):
                continue
            sl = s.lower()
            if sl.endswith(".texture"):
                if sl not in existing_tex:
                    _add_dep(unit, "textures", s)
                    existing_tex.add(sl)
                    added_tex += 1
            elif sl.endswith(".model"):
                if sl not in existing_mdl:
                    _add_dep(unit, "models", s)
                    existing_mdl.add(sl)
                    added_mdl += 1

    for kind in ("particles", "textures", "models"):
        unit["dependencies"][kind] = sorted(
            unit["dependencies"].get(kind, []),
            key=lambda e: e["path"].lower(),
        )
    return added_tex, added_mdl


def _prune_missing_stock_placeholders(unit: dict, base_files: Path, outputs: Dict[Path, bytes]) -> None:
    """Drop vanilla dummy entity_special* placeholders whose .model files do not exist on disk."""
    kept_entities = []
    for ent in unit.get("entities", []):
        missing_model = any(
            c.get("type") == "ModelDefinitionComponent"
            and not _resolve_asset_exists(c.get("filename", ""), base_files, outputs)
            for c in ent.get("components", [])
        )
        if not missing_model:
            kept_entities.append(ent)
    unit["entities"] = kept_entities
    for kind in ("models", "textures"):
        unit["dependencies"][kind] = [
            e for e in unit["dependencies"].get(kind, [])
            if _resolve_asset_exists(e["path"], base_files, outputs)
        ]


def validate_unit_dependencies(
    unit: dict,
    label: str,
    base_files: Path,
    generated_outputs: Dict[Path, bytes],
    stock_skeletons: set | None = None,
) -> None:
    missing: List[str] = []
    stock_skels = {s.lower() for s in (stock_skeletons or set())}
    for kind in ("models", "textures", "particles", "json"):
        for entry in unit.get("dependencies", {}).get(kind, []):
            p = entry["path"]
            if not _resolve_asset_exists(p, base_files, generated_outputs):
                missing.append(f"{kind}:{p}")
    for entry in unit.get("dependencies", {}).get("skeletons", []):
        p = entry["path"]
        if p.lower() not in stock_skels and not _resolve_asset_exists(p, base_files, generated_outputs):
            missing.append(f"skeletons:{p}")
    for ent in unit.get("entities", []):
        for comp in ent.get("components", []):
            is_skel = comp.get("type") == "SkeletonDefinitionComponent"
            for field in ("filename", "state_machine_filename"):
                p = comp.get(field, "")
                if not p:
                    continue
                if is_skel and p.lower() in stock_skels:
                    continue
                if not _resolve_asset_exists(p, base_files, generated_outputs):
                    missing.append(f"{ent['name']}.{field}:{p}")
    if missing:
        raise FileNotFoundError(f"Broken HD dependency in {label}: {missing[:8]}")


def _recolor_particle_template(
    base_files: Path,
    src_rel: str,
    ramp_filenames: Tuple[str, ...],
    stops: List[List[float]],
    vfx_particles_dir: str,
    vfx_textures_dir: str,
    out_stem: str,
    outputs: Dict[Path, bytes],
    *,
    hue_rgb: Tuple[float, float, float] | None = None,
) -> str:
    """Clone a vanilla .particles binary into data/hd/vfx/particles/season2/ and recolor ONLY explicit RGBA color ramps."""
    src_bytes = (base_files / src_rel).read_bytes()
    strings = extract_particle_strings(src_bytes)
    replacements: Dict[str, str] = {}
    for rname in ramp_filenames:
        ref = next(s for s in strings if Path(s).name.lower() == rname.lower())
        tex_src = (base_files / ref[len("data/"):]).read_bytes()
        out_tex_rel = f"{vfx_textures_dir}/t_fx_s2_{out_stem}_{rname.lower()}"
        if hue_rgb is not None:
            outputs[MOD_ROOT / out_tex_rel] = recolor_rgba_texture_hue(tex_src, hue_rgb)
        else:
            outputs[MOD_ROOT / out_tex_rel] = recolor_rgba_ramp(tex_src, stops)
        replacements[ref] = out_tex_rel
    out_p_rel = f"{vfx_particles_dir}/vfx_fissure_{out_stem}.particles"
    patched = redirect_particle_strings(src_bytes, replacements)
    outputs[MOD_ROOT / out_p_rel] = patched
    # Verify every data/hd/ asset path referenced inside the patched .particles exists on disk!
    for s in extract_particle_strings(patched):
        if s.startswith("data/hd/") and (s.lower().endswith(".texture") or s.lower().endswith(".model")):
            if not _resolve_asset_exists(s, base_files, outputs):
                raise FileNotFoundError(f"Broken embedded particle ref in {out_p_rel}: {s}")
    return out_p_rel


def _append_vfx_entity(
    unit: dict,
    used_ids: set,
    name: str,
    particle_path: str,
    root_inv_q: dict,
    world_pos: Tuple[float, float, float] | None = None,
    scale: dict | None = None,
    *,
    world_orientation: dict | None = None,
) -> None:
    """Attach a VfxDefinitionComponent (no Transform for centered primary VFX; inheritOnlyPosition=False with rotationOverride compensation for offsets)."""
    _add_dep(unit, "particles", particle_path)
    comps: List[dict] = [
        {
            "type": "VfxDefinitionComponent",
            "name": f"{name}_VfxDefinition",
            "filename": particle_path,
            "hardKillOnDestroy": False,
        }
    ]
    if world_pos is not None or scale is not None or world_orientation is not None:
        local_pos = _quat_rot_vec(root_inv_q, world_pos or (0.0, 0.0, 0.0))
        local_rot = _quat_mul(root_inv_q, world_orientation or {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0})
        comps.append(
            {
                "type": "TransformDefinitionComponent",
                "name": f"{name}_TransformDefinition",
                "position": local_pos,
                "orientation": local_rot,
                "scale": scale or {"x": 1.0, "y": 1.0, "z": 1.0},
                "inheritOnlyPosition": False,
            }
        )
    unit["entities"].append(
        {
            "type": "Entity",
            "name": name,
            "id": _unique_entity_id(name, used_ids),
            "components": comps,
        }
    )


def _append_pointlight_entity(
    unit: dict,
    used_ids: set,
    name: str,
    root_inv_q: dict,
    color: List[float],
    power: float,
    radius: float,
    world_pos: Tuple[float, float, float],
) -> None:
    unit["entities"].append(
        {
            "type": "Entity",
            "name": name,
            "id": _unique_entity_id(name, used_ids),
            "components": [
                {
                    "type": "PointLightDefinitionComponent",
                    "name": f"{name}_PointLight",
                    "color": {"x": float(color[0]), "y": float(color[1]), "z": float(color[2])},
                    "power": float(power),
                    "radius": float(radius),
                    "attenuation": 2.0,
                    "lightMask": 1,
                    "isLocalLight": False,
                    "diffuseContribution": 1.0,
                    "specularContribution": 1.0,
                },
                {
                    "type": "TransformDefinitionComponent",
                    "name": f"{name}_Transform",
                    "position": _quat_rot_vec(root_inv_q, world_pos),
                    "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
                    "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
                    "inheritOnlyPosition": False,
                },
            ],
        }
    )


def build_world_objects_and_vfx(manifest: dict, base_files: Path) -> Dict[Path, bytes]:
    outputs: Dict[Path, bytes] = {}
    built_units: List[Tuple[str, dict, set]] = []
    stock_fissure = _load_stock_json(base_files, "hd/objects/vfx_only/fissure.json")
    stock_fissure_sm = _load_stock_json(base_files, "hd/objects/vfx_only/fissure/fissure_state_machine.json")
    stock_fissure_skels = {e["path"] for e in stock_fissure["dependencies"].get("skeletons", [])}

    for fam in manifest["fissure_families"]:
        key = fam["key"]
        wo = fam["world_object"]
        vfx_p_dir = wo["vfx_particles_dir"]
        vfx_t_dir = wo["vfx_textures_dir"]
        pal = fam["palette"]
        stops = pal["ramp_stops_rgb"]

        # 1) Generate proven ZERO-ObjectState-gate Mode 0 always-on & Mode 1 escalating particles in data/hd/vfx/{particles,textures}/season2/:
        #    a) Blazing caldera floor sigil ring (fx_act1crypt_fire_pentagram — ZERO ObjectState gate, always blazing in Mode 0!)
        p_sigil = _recolor_particle_template(
            base_files,
            "hd/vfx/particles/env/act1/crypts/fx_act1crypt_fire_pentagram.particles",
            ("t_fx_flame_gradient_07.texture", "t_fx_flame_gradient_09.texture"),
            stops, vfx_p_dir, vfx_t_dir, f"{key}_sigil", outputs,
        )
        #    b) 3D Earth-Crack Fissure Lava/Energy (vfx_fissure_lava — native fissure ObjectState Mode 0 smolder -> Mode 1 erupt!)
        p_caldera = _recolor_particle_template(
            base_files,
            "hd/vfx/particles/objects/vfx_only/fissure/vfx_fissure_lava.particles",
            CALDERA_GRADIENTS,
            stops, vfx_p_dir, vfx_t_dir, f"{key}_caldera", outputs,
        )

        #    c) Per-affinity guaranteed Mode 0 always-on centerpiece + crack-ember emitters (STRICTLY <= 4 VFX per centerpiece, <= 2 per crack!)
        centerpiece_vfx: List[Tuple[str, str, Tuple[float, float, float] | None, dict | None]] = []
        crack_ember_particle = ""
        crack_ember_pos = (0.0, 0.25, 0.0)
        crack_ember_scale = {"x": 0.90, "y": 0.85, "z": 0.90}
        # Beacon light power as a share of the palette's. The two flame families (Blood,
        # Iron) burn on the altar and on all 20 cracks at once, so their flames are kept
        # small and their light low; at full size the rift washed the screen out.
        beacon_power_scale = 1.15
        flame_crack_scale = {"x": 0.50, "y": 0.45, "z": 0.50}

        if key == "blood":
            p_brazier = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/braziers/hell_brazier_1/vfx_hellbrazier1_neutral.particles",
                ("t_fx_flame_gradient_02.texture", "t_fx_flame_gradient_04.texture"),
                stops, vfx_p_dir, vfx_t_dir, "blood_brazier", outputs,
            )
            p_seal = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/env_manmade/diablo_seal_1/vfx_diabloe_seal_1.particles",
                ("t_fx_dportalcolor_grad.texture", "t_fx_feral_rage_gradient.texture", "t_fx_flame_gradient_04.texture"),
                stops, vfx_p_dir, vfx_t_dir, "blood_seal", outputs,
            )
            crack_ember_particle = p_brazier
            crack_ember_scale = flame_crack_scale
            beacon_power_scale = 0.70
            centerpiece_vfx = [
                ("entity_vfx",   p_sigil,   None, None),
                ("entity_vfx_2", p_brazier, (0.0, 0.35, 0.0), {"x": 0.90, "y": 0.95, "z": 0.90}),
                ("entity_vfx_3", p_caldera, (0.0, 0.10, 0.0), {"x": 1.00, "y": 1.00, "z": 1.00}),
                ("entity_vfx_4", p_seal,    (0.0, 0.10, 0.0), {"x": 1.00, "y": 1.00, "z": 1.00}),
            ]
        elif key == "iron":
            p_channel = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/braziers/baal_torch/vfx_baaltorch_neutral.particles",
                ("t_fx_flame_gradient_09.texture", "t_fx_flame_gradient_02.texture", "t_fx_flame_gradient_04.texture"),
                stops, vfx_p_dir, vfx_t_dir, "iron_channel", outputs,
            )
            p_brazier = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/braziers/hell_brazier_1/vfx_hellbrazier1_neutral.particles",
                ("t_fx_flame_gradient_02.texture", "t_fx_flame_gradient_04.texture"),
                stops, vfx_p_dir, vfx_t_dir, "iron_brazier", outputs,
            )
            p_forge = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/env_manmade/soul_stone_forge/vfx_soul_stone_forge.particles",
                (
                    "t_fx_lightblue_gradient_02.texture",
                    "t_fx_flametosmoke_gradient.texture",
                    "t_fx_flame_gradient_02.texture",
                    "t_fx_flame_gradient_04.texture",
                    "t_fx_flame_gradient_07.texture",
                ),
                stops, vfx_p_dir, vfx_t_dir, "iron_forge", outputs,
            )
            # Crack flames: the small ground fire (Fire Wall's low flames), about half the
            # height of the Baal torch flame. The torch on all 20 cracks filled the screen,
            # and an entity scale does not shrink it (0.5 looked the same in game), so the
            # size comes from the choice of effect. The torch now burns on the altar only.
            p_crack_fire = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/missiles/ground_fire_small/vfx_ground_fire_small.particles",
                ("t_fx_flame_gradient_07.texture",),
                stops, vfx_p_dir, vfx_t_dir, "iron_crack_fire", outputs,
            )
            crack_ember_particle = p_crack_fire
            crack_ember_pos = (0.0, 0.10, 0.0)
            crack_ember_scale = {"x": 1.0, "y": 1.0, "z": 1.0}
            beacon_power_scale = 0.70
            # No final-portal "crucible" here: its mesh is a tall flat plane, which stood
            # behind the altar as a looming rectangle.
            centerpiece_vfx = [
                ("entity_vfx",   p_sigil,    None, None),
                ("entity_vfx_2", p_channel,  (0.0, 0.30, 0.0), {"x": 0.90, "y": 0.95, "z": 0.90}),
                ("entity_vfx_3", p_forge,    (0.0, 0.12, 0.0), {"x": 0.85, "y": 0.85, "z": 0.85}),
            ]
        elif key == "storm":
            p_spire = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/character/enemy/lightningspire/fx_lightningspire_ambient_ball.particles",
                ("t_fx_portal_gradient_03.texture", "t_fx_purpleblue_gradient_02_desaturated_2.texture"),
                stops, vfx_p_dir, vfx_t_dir, "storm_spire", outputs,
            )
            # Storm cracks only spit small sparks at ground level: the spire's ambient ball
            # floats well above its origin, which read as orbs hanging over the cracks.
            crack_ember_particle = (
                "data/hd/vfx/particles/character/player/sorceress/sorcselect_finger_sparks_loop.particles"
            )
            crack_ember_pos = (0.0, 0.12, 0.0)
            crack_ember_scale = {"x": 1.60, "y": 1.60, "z": 1.60}
            centerpiece_vfx = [
                ("entity_vfx",   p_sigil, None, None),
                ("entity_vfx_2", p_spire, (0.0, 2.60, 0.0), {"x": 1.15, "y": 1.15, "z": 1.15}),
                ("entity_vfx_3", "data/hd/vfx/particles/character/enemy/diablo/diablo_lightning_hands_loop.particles",
                 (0.0, 2.20, 0.0), {"x": 1.05, "y": 1.05, "z": 1.05}),
                ("entity_vfx_4", "data/hd/vfx/particles/objects/env_stone/stone_alpha/vfx_stone_glow.particles",
                 (0.0, 1.80, 0.0), {"x": 1.30, "y": 1.30, "z": 1.30}),
            ]
        elif key == "quicksilver":
            p_core = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/character/enemy/ancientbarb1/vfx_ancientbarb_ancientcore.particles",
                ("t_fx_goldcommand.texture",),
                stops, vfx_p_dir, vfx_t_dir, "quicksilver_core", outputs,
            )
            p_brazier = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/braziers/hell_brazier_1/vfx_hellbrazier1_neutral.particles",
                ("t_fx_flame_gradient_02.texture", "t_fx_flame_gradient_04.texture"),
                stops, vfx_p_dir, vfx_t_dir, "quicksilver_brazier", outputs,
            )
            p_orb = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/character/enemy/compellingorb/fx_compellingorb_idle.particles",
                ("t_fx_redorange_gradient3.texture", "t_fx_redorange_gradient4.texture", "t_fx_redshout.texture"),
                stops, vfx_p_dir, vfx_t_dir, "quicksilver_orb", outputs,
            )
            crack_ember_particle = p_core
            centerpiece_vfx = [
                ("entity_vfx",   p_sigil,   None, None),
                ("entity_vfx_2", p_core,    (0.0, 1.60, 0.0), {"x": 1.20, "y": 1.20, "z": 1.20}),
                ("entity_vfx_3", p_brazier, (0.0, 2.40, 0.0), {"x": 1.05, "y": 1.05, "z": 1.05}),
                ("entity_vfx_4", p_orb,     (0.0, 3.60, 0.0), {"x": 0.78, "y": 0.78, "z": 0.78}),
            ]
        elif key == "coven":
            p_brazier = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/braziers/hell_brazier_1/vfx_hellbrazier1_neutral.particles",
                ("t_fx_flame_gradient_02.texture", "t_fx_flame_gradient_04.texture"),
                stops, vfx_p_dir, vfx_t_dir, "coven_brazier", outputs,
            )
            p_seal = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/objects/env_manmade/diablo_seal_1/vfx_diabloe_seal_1.particles",
                ("t_fx_dportalcolor_grad.texture", "t_fx_feral_rage_gradient.texture", "t_fx_flame_gradient_04.texture"),
                stops, vfx_p_dir, vfx_t_dir, "coven_seal", outputs,
            )
            crack_ember_particle = p_brazier
            crack_ember_scale = flame_crack_scale
            beacon_power_scale = 0.75
            centerpiece_vfx = [
                ("entity_vfx",   p_sigil,   None, None),
                ("entity_vfx_2", p_brazier, (0.0, 0.35, 0.0), {"x": 0.90, "y": 0.95, "z": 0.90}),
                ("entity_vfx_3", p_caldera, (0.0, 0.10, 0.0), {"x": 1.00, "y": 1.00, "z": 1.00}),
                ("entity_vfx_4", p_seal,    (0.0, 0.10, 0.0), {"x": 1.00, "y": 1.00, "z": 1.00}),
            ]
        elif key == "aether":
            p_spire = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/character/enemy/lightningspire/fx_lightningspire_ambient_ball.particles",
                ("t_fx_portal_gradient_03.texture", "t_fx_purpleblue_gradient_02_desaturated_2.texture"),
                stops, vfx_p_dir, vfx_t_dir, "aether_spire", outputs,
            )
            p_orb = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/character/enemy/compellingorb/fx_compellingorb_idle.particles",
                ("t_fx_redorange_gradient3.texture", "t_fx_redorange_gradient4.texture", "t_fx_redshout.texture"),
                stops, vfx_p_dir, vfx_t_dir, "aether_orb", outputs,
            )
            p_core = _recolor_particle_template(
                base_files,
                "hd/vfx/particles/character/enemy/ancientbarb1/vfx_ancientbarb_ancientcore.particles",
                ("t_fx_goldcommand.texture",),
                stops, vfx_p_dir, vfx_t_dir, "aether_core", outputs,
            )
            crack_ember_particle = p_core
            centerpiece_vfx = [
                ("entity_vfx",   p_sigil, None, None),
                ("entity_vfx_2", p_spire, (0.0, 2.50, 0.0), {"x": 1.15, "y": 1.15, "z": 1.15}),
                ("entity_vfx_3", p_core,  (0.0, 1.50, 0.0), {"x": 1.15, "y": 1.15, "z": 1.15}),
                ("entity_vfx_4", p_orb,   (0.0, 3.30, 0.0), {"x": 0.80, "y": 0.80, "z": 0.80}),
            ]

        # 2) Build lean vanilla-compliant Hellrift Centerpiece UnitDefinition (<= 4 VFX, 1 PointLight, 0 SpotLight!)
        stock_unit = _load_stock_json(base_files, wo["stock_object_json"])
        unit = copy.deepcopy(stock_unit)
        unit["name"] = wo["hd_object_key"]

        stock_sm_data = None
        for ent in unit["entities"]:
            for comp in ent["components"]:
                if comp.get("type") == "UnitRootComponent":
                    old_sm = comp.get("state_machine_filename", "")
                    if old_sm.startswith("data/"):
                        sm_path = base_files / old_sm[len("data/"):]
                        if sm_path.exists():
                            stock_sm_data = json.loads(sm_path.read_text(encoding="utf-8-sig"))
                    comp["state_machine_filename"] = wo["state_machine_path"]

        sm_obj = _build_3state_machine(wo["hd_object_key"], stock_sm_data, wo["active_audio_id"])
        outputs[MOD_ROOT / wo["state_machine_path"]] = (json.dumps(sm_obj, indent=2) + "\n").encode("utf-8")
        unit["dependencies"]["json"] = [{"path": wo["state_machine_path"]}]

        cleaned_entities = []
        for ent in unit["entities"]:
            ent["components"] = [
                c for c in ent["components"]
                if c.get("type") not in ("VfxDefinitionComponent", "VfxVariantComponent")
            ]
            if ent["components"]:
                cleaned_entities.append(ent)
        unit["entities"] = cleaned_entities
        _prune_missing_stock_placeholders(unit, base_files, outputs)

        c_scale = float(wo.get("centerpiece_scale", 1.0))
        if abs(c_scale - 1.0) > 1e-4:
            for ent in unit["entities"]:
                if any(c.get("type") == "ModelDefinitionComponent" for c in ent["components"]):
                    tc = next((c for c in ent["components"] if c.get("type") == "TransformDefinitionComponent"), None)
                    if tc is None:
                        ent["components"].append(
                            {
                                "type": "TransformDefinitionComponent",
                                "name": f"{ent['name']}_TransformDefinition",
                                "position": {"x": 0.0, "y": 0.0, "z": 0.0},
                                "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0},
                                "scale": {"x": c_scale, "y": c_scale, "z": c_scale},
                                "inheritOnlyPosition": False,
                            }
                        )
                    else:
                        tc["inheritOnlyPosition"] = False
                        for ax in ("x", "y", "z"):
                            tc["scale"][ax] = round(tc["scale"][ax] * c_scale, 4)

        root_inv_q = _quat_conj(_get_root_rotation(unit))
        used_ids = {e["id"] for e in unit["entities"]}
        unit["dependencies"]["particles"] = []

        # Strictly <= 4 VFX entities (entity_vfx..entity_vfx_4 matching vanilla stone_lambda.json!)
        for v_name, p_path, wpos, sc in centerpiece_vfx:
            _append_vfx_entity(unit, used_ids, v_name, p_path, root_inv_q, wpos, sc)

        # Single proven colored PointLightDefinitionComponent (ZERO SpotLightDefinitionComponent!)
        _append_pointlight_entity(
            unit, used_ids, f"s2_{key}_light_beacon", root_inv_q,
            pal["beacon_light"]["color"], float(pal["beacon_light"]["power"]) * beacon_power_scale,
            float(pal["beacon_light"]["radius"]) + 1.5, (0.0, 4.2, 0.0),
        )

        _harvest_particle_dependencies(unit, base_files, outputs)
        outputs[MOD_ROOT / wo["hd_json_path"]] = (json.dumps(unit, indent=2) + "\n").encode("utf-8")
        built_units.append((wo["hd_json_path"], unit, {e["path"] for e in stock_unit["dependencies"].get("skeletons", [])}))

        # 3) Build real 3D Earth-Crack Tendril UnitDefinition (hellrift_crack_<key>, IDs 595..598) cloned 1:1 from vanilla fissure.json!
        crack = copy.deepcopy(stock_fissure)
        crack["name"] = wo["crack_object_key"]
        for ent in crack["entities"]:
            for comp in ent["components"]:
                if comp.get("type") == "UnitRootComponent":
                    comp["state_machine_filename"] = wo["crack_state_machine_path"]
        crack_sm = _build_3state_machine(wo["crack_object_key"], stock_fissure_sm, "")
        outputs[MOD_ROOT / wo["crack_state_machine_path"]] = (json.dumps(crack_sm, indent=2) + "\n").encode("utf-8")
        crack["dependencies"]["json"] = [{"path": wo["crack_state_machine_path"]}]

        # Strip stock lava VFX and prune non-existent special1 placeholder; keep real 3D fissure torso.model + fissure.skeleton!
        crack_cleaned = []
        for ent in crack["entities"]:
            ent["components"] = [
                c for c in ent["components"]
                if c.get("type") not in ("VfxDefinitionComponent", "VfxVariantComponent")
            ]
            if ent["components"]:
                crack_cleaned.append(ent)
        crack["entities"] = crack_cleaned
        _prune_missing_stock_placeholders(crack, base_files, outputs)
        crack["dependencies"]["particles"] = []

        crack_inv_q = _quat_conj(_get_root_rotation(crack))
        crack_used = {e["id"] for e in crack["entities"]}
        # Strictly 2 VFX entities on every 3D Earth-Crack Tendril (<= 4!):
        #   1) entity_vfx_lava: affinity-recolored 3D fissure lava/energy (Mode 0 smolder -> Mode 1 erupt!)
        #   2) entity_vfx_ember: ZERO-ObjectState-gate always-on Mode 0 affinity flame/arc VFX!
        _append_vfx_entity(crack, crack_used, "entity_vfx_lava", p_caldera, crack_inv_q)
        _append_vfx_entity(
            crack, crack_used, "entity_vfx_ember", crack_ember_particle, crack_inv_q,
            crack_ember_pos, crack_ember_scale,
        )
        _harvest_particle_dependencies(crack, base_files, outputs)
        outputs[MOD_ROOT / wo["crack_json_path"]] = (json.dumps(crack, indent=2) + "\n").encode("utf-8")
        built_units.append((wo["crack_json_path"], crack, stock_fissure_skels))

    # 4) Prestigious Town Horadric Forge (Acts 1-5 towns; <= 2 VFX, 1 PointLight, 0 SpotLight!)
    tf = manifest["town_horadric_forge"]
    forge_unit = copy.deepcopy(_load_stock_json(base_files, tf["stock_object_json"]))
    forge_unit["name"] = tf["hd_object_key"]
    forge_sm_src = None
    for ent in forge_unit["entities"]:
        for comp in ent["components"]:
            if comp.get("type") == "UnitRootComponent":
                old_sm = comp.get("state_machine_filename", "")
                if old_sm.startswith("data/") and (base_files / old_sm[len("data/"):]).exists():
                    forge_sm_src = json.loads((base_files / old_sm[len("data/"):]).read_text(encoding="utf-8-sig"))
                comp["state_machine_filename"] = tf["state_machine_path"]
    forge_sm = _build_3state_machine(tf["hd_object_key"], forge_sm_src, "")
    outputs[MOD_ROOT / tf["state_machine_path"]] = (json.dumps(forge_sm, indent=2) + "\n").encode("utf-8")
    forge_unit["dependencies"]["json"] = [{"path": tf["state_machine_path"]}]

    forge_cleaned = []
    for ent in forge_unit["entities"]:
        ent["components"] = [
            c for c in ent["components"]
            if c.get("type") not in ("VfxDefinitionComponent", "VfxVariantComponent")
        ]
        if ent["components"]:
            forge_cleaned.append(ent)
    forge_unit["entities"] = forge_cleaned
    forge_unit["dependencies"]["particles"] = []
    _prune_missing_stock_placeholders(forge_unit, base_files, outputs)

    forge_root_inv_q = _quat_conj(_get_root_rotation(forge_unit))
    forge_used = {e["id"] for e in forge_unit["entities"]}
    _append_vfx_entity(forge_unit, forge_used, "entity_vfx", tf["ambient_beacon_path"], forge_root_inv_q)
    _append_vfx_entity(
        forge_unit, forge_used, "entity_vfx_2", tf["vfx_particle_path"], forge_root_inv_q,
        (0.0, 0.20, 0.0), {"x": 0.90, "y": 0.90, "z": 0.90},
    )
    _append_pointlight_entity(
        forge_unit, forge_used, "s2_town_forge_light", forge_root_inv_q,
        [1.0, 0.52, 0.12], 6200.0, 14.0, (0.0, 3.6, 0.0),
    )
    _harvest_particle_dependencies(forge_unit, base_files, outputs)

    outputs[MOD_ROOT / tf["hd_json_path"]] = (json.dumps(forge_unit, indent=2) + "\n").encode("utf-8")
    forge_stock = _load_stock_json(base_files, tf["stock_object_json"])
    built_units.append((tf["hd_json_path"], forge_unit, {e["path"] for e in forge_stock["dependencies"].get("skeletons", [])}))

    # Strict zero-broken-path verification across all 9 UnitDefinitions!
    for label, unit, stock_skels in built_units:
        validate_unit_dependencies(unit, label, base_files, outputs, stock_skels)

    return outputs


# ---------------------------------------------------------------------------
# 3. Procedural Gothic Placeholder Icons (.sprite + .lowend.sprite) & Emblems
# ---------------------------------------------------------------------------

def _draw_emblem_glyph(draw: ImageDraw.ImageDraw, shape: str, cx: float, cy: float, r: float, fg: Tuple[int, int, int, int], hi: Tuple[int, int, int, int]) -> None:
    if shape == "sanguine_chalice_teardrop":
        pts = [(cx, cy - r), (cx + r * 0.72, cy + r * 0.15), (cx, cy + r * 0.95), (cx - r * 0.72, cy + r * 0.15)]
        draw.polygon(pts, fill=fg, outline=hi)
        draw.ellipse((cx - r * 0.45, cy - r * 0.05, cx + r * 0.45, cy + r * 0.85), fill=fg, outline=hi)
    elif shape == "anvil_and_tongs":
        # London-pattern anvil silhouette: horn left, flat face, heel right, waist, footed base.
        body = [
            (-1.00, -0.36), (-0.46, -0.52), (0.96, -0.52), (0.96, -0.28), (0.44, -0.16),
            (0.27, 0.24), (0.48, 0.50), (0.80, 0.56), (0.80, 0.86), (0.30, 0.86),
            (0.16, 0.68), (-0.16, 0.68), (-0.30, 0.86), (-0.80, 0.86), (-0.80, 0.56),
            (-0.48, 0.50), (-0.27, 0.24), (-0.40, -0.10), (-0.70, -0.20),
        ]
        draw.polygon([(cx + r * x, cy + r * y) for x, y in body], fill=fg, outline=hi)
        lw = max(1, int(round(r * 0.09)))
        # Polished working face + struck spark above it
        draw.line([(cx - r * 0.44, cy - r * 0.50), (cx + r * 0.94, cy - r * 0.50)], fill=hi, width=lw)
        sx, sy, sr = cx + r * 0.30, cy - r * 0.84, r * 0.17
        draw.polygon([(sx, sy - sr), (sx + sr * 0.45, sy), (sx, sy + sr), (sx - sr * 0.45, sy)], fill=hi)
        draw.line([(sx - sr * 1.5, sy), (sx + sr * 1.5, sy)], fill=hi, width=1)
    elif shape == "tri_bolt_diamond_prism":
        pts = [(cx + r * 0.18, cy - r), (cx - r * 0.55, cy + r * 0.05), (cx + r * 0.05, cy + r * 0.05), (cx - r * 0.18, cy + r), (cx + r * 0.58, cy - r * 0.08), (cx - r * 0.02, cy - r * 0.08)]
        draw.polygon(pts, fill=fg, outline=hi)
    elif shape == "coven_runic_skull":
        # Stylized summoning triad / horned ritual crown
        draw.ellipse((cx - r * 0.56, cy - r * 0.52, cx + r * 0.56, cy + r * 0.44), fill=fg, outline=hi)
        draw.polygon([(cx - r * 0.34, cy + r * 0.25), (cx + r * 0.34, cy + r * 0.25), (cx + r * 0.24, cy + r * 0.92), (cx - r * 0.24, cy + r * 0.92)], fill=fg, outline=hi)
        draw.polygon([(cx - r * 0.48, cy - r * 0.35), (cx - r * 0.92, cy - r * 0.96), (cx - r * 0.18, cy - r * 0.52)], fill=hi)
        draw.polygon([(cx + r * 0.48, cy - r * 0.35), (cx + r * 0.92, cy - r * 0.96), (cx + r * 0.18, cy - r * 0.52)], fill=hi)
    elif shape == "aether_arcane_star":
        # 4-point arcane resonance star + inner diamond
        pts = []
        for idx in range(8):
            ang = math.radians(idx * 45.0 - 90.0)
            rr = r * (1.0 if idx % 2 == 0 else 0.34)
            pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
        draw.polygon(pts, fill=fg, outline=hi)
        draw.polygon([(cx, cy - r * 0.42), (cx + r * 0.42, cy), (cx, cy + r * 0.42), (cx - r * 0.42, cy)], fill=hi)
    else:  # mercury_winged_orb
        draw.ellipse((cx - r * 0.48, cy - r * 0.48, cx + r * 0.48, cy + r * 0.48), fill=fg, outline=hi)
        draw.polygon([(cx - r * 0.98, cy - r * 0.35), (cx - r * 0.45, cy - r * 0.05), (cx - r * 0.85, cy + r * 0.30)], fill=hi)
        draw.polygon([(cx + r * 0.98, cy - r * 0.35), (cx + r * 0.45, cy - r * 0.05), (cx + r * 0.85, cy + r * 0.30)], fill=hi)


def _render_emblem_png(fam: dict, size: int = 32, automap: bool = False, _ss: int = 4) -> Image.Image:
    if _ss > 1:
        # Draw supersampled, then downscale: the small emblems are otherwise jagged.
        big = _render_emblem_png(fam, size * _ss, automap, _ss=1)
        return big.resize((size, size), Image.Resampling.LANCZOS)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    p = tuple(fam["palette"]["primary_rgba"])
    s = tuple(fam["palette"]["secondary_rgba"])
    hi = (min(255, p[0] + 45), min(255, p[1] + 45), min(255, p[2] + 45), 255)
    c = size / 2.0
    if automap:
        draw.polygon([(c, 1), (size - 2, c), (c, size - 2), (1, c)], fill=(s[0], s[1], s[2], 235), outline=p, width=max(1, size // 32))
        _draw_emblem_glyph(draw, fam["emblem"]["shape"], c, c, size * 0.28, p, hi)
    else:
        draw.ellipse((1, 1, size - 2, size - 2), fill=(18, 15, 13, 235), outline=p, width=max(2, size // 16))
        _draw_emblem_glyph(draw, fam["emblem"]["shape"], c, c, size * 0.33, p, hi)
    return img


def _resize_rgba_premultiplied(img: Image.Image, size: Tuple[int, int]) -> Image.Image:
    """Downsample an RGBA image in premultiplied-alpha space to prevent dark/color edge fringing."""
    rgba = img.convert("RGBA")
    if rgba.size == size:
        return rgba
    arr = np.asarray(rgba, dtype=np.float32)
    alpha = arr[:, :, 3:4] / 255.0
    premul = np.dstack([arr[:, :, :3] * alpha, arr[:, :, 3:4]]).clip(0.0, 255.0).astype(np.uint8)
    resized = np.asarray(
        Image.fromarray(premul, "RGBA").resize(size, Image.Resampling.LANCZOS),
        dtype=np.float32,
    )
    a_out = resized[:, :, 3:4] / 255.0
    rgb_out = np.where(a_out > 1e-4, resized[:, :, :3] / np.maximum(a_out, 1e-4), 0.0).clip(0.0, 255.0)
    return Image.fromarray(np.dstack([rgb_out, resized[:, :, 3:4]]).clip(0.0, 255.0).astype(np.uint8), "RGBA")


def _load_authored_item_icon(asset: str, w: int, h: int) -> Image.Image | None:
    """Load an authored transparent PNG from scripts/season2/art/<asset>.png if available."""
    art_path = ART_DIR / f"{asset}.png"
    if not art_path.exists():
        return None
    with Image.open(art_path) as src:
        rgba = src.convert("RGBA")
    if rgba.getpixel((0, 0))[3] != 0 or rgba.getpixel((rgba.width - 1, rgba.height - 1))[3] != 0:
        raise ValueError(f"Authored sprite {art_path.name} must have genuine transparent corners")
    return _resize_rgba_premultiplied(rgba, (w, h))


def _render_item_icon(item: dict, fam: dict) -> Image.Image:
    gw, gh = item["grid"]
    w, h = gw * 98, gh * 98
    authored = _load_authored_item_icon(item["asset"], w, h)
    if authored is not None:
        return authored
    if item.get("category") == "itemized_craft":
        # Rift Sigils: painted-look seals, one material per family (see sigil_art.py).
        return render_sigil_icon(item["family"], fam["emblem"]["shape"], _draw_emblem_glyph)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    p = tuple(fam["palette"]["primary_rgba"])
    s = tuple(fam["palette"]["secondary_rgba"])
    hi = (min(255, p[0] + 55), min(255, p[1] + 55), min(255, p[2] + 55), 255)
    gold = (232, 198, 108, 255)
    dark = (22, 18, 16, 240)
    cx, cy = w / 2.0, h / 2.0
    r = min(w, h) * 0.38
    shape = item["shape"]

    if shape == "orb_vessel":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=s, outline=gold, width=3)
        draw.ellipse((cx - r * 0.78, cy - r * 0.78, cx + r * 0.78, cy + r * 0.78), fill=p, outline=hi, width=2)
        _draw_emblem_glyph(draw, fam["emblem"]["shape"], cx, cy, r * 0.52, dark, hi)
    elif shape == "volatile_core":
        draw.ellipse((cx - r * 1.05, cy - r * 1.05, cx + r * 1.05, cy + r * 1.05), fill=(72, 12, 14, 245), outline=gold, width=4)
        draw.ellipse((cx - r * 0.75, cy - r * 0.75, cx + r * 0.75, cy + r * 0.75), fill=(224, 52, 48, 255), outline=(255, 215, 110, 255), width=3)
        # Cracked unstable core fissures
        draw.line([(cx - r * 0.6, cy - r * 0.3), (cx, cy), (cx + r * 0.55, cy - r * 0.4)], fill=gold, width=3)
        draw.line([(cx, cy), (cx + r * 0.15, cy + r * 0.65)], fill=gold, width=3)
    elif shape == "focused_core":
        # Radiant golden-azure prism orb (visually distinct from crimson Fractured Soulstone 2vc)
        azure_deep = (18, 46, 102, 245)
        azure_bright = (56, 192, 255, 255)
        gold_hi = (252, 222, 128, 255)
        ice_white = (232, 248, 255, 255)
        draw.ellipse((cx - r * 1.05, cy - r * 1.05, cx + r * 1.05, cy + r * 1.05), fill=azure_deep, outline=gold_hi, width=4)
        prism = [(cx, cy - r * 0.88), (cx + r * 0.76, cy), (cx, cy + r * 0.88), (cx - r * 0.76, cy)]
        draw.polygon(prism, fill=azure_bright, outline=gold_hi)
        inner = [(cx, cy - r * 0.46), (cx + r * 0.38, cy), (cx, cy + r * 0.46), (cx - r * 0.38, cy)]
        draw.polygon(inner, fill=ice_white, outline=gold)
        # 4 cardinal golden focus rays pointing inward toward the prism center
        draw.line([(cx, cy - r * 1.02), (cx, cy - r * 0.52)], fill=gold_hi, width=3)
        draw.line([(cx, cy + r * 1.02), (cx, cy + r * 0.52)], fill=gold_hi, width=3)
        draw.line([(cx - r * 1.02, cy), (cx - r * 0.46, cy)], fill=gold_hi, width=3)
        draw.line([(cx + r * 1.02, cy), (cx + r * 0.46, cy)], fill=gold_hi, width=3)
    elif shape == "fragment":
        pts = [(cx, cy - r), (cx + r * 0.75, cy - r * 0.15), (cx + r * 0.35, cy + r), (cx - r * 0.65, cy + r * 0.45)]
        draw.polygon(pts, fill=p, outline=hi)
        _draw_emblem_glyph(draw, fam["emblem"]["shape"], cx, cy, r * 0.35, dark, hi)
    elif shape in ("invite", "uber_invite"):
        ring_col = (108, 234, 216, 255) if shape == "uber_invite" else gold
        oct_pts = [
            (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
            for a in range(22, 382, 45)
        ]
        draw.polygon(oct_pts, fill=dark, outline=ring_col)
        draw.ellipse((cx - r * 0.7, cy - r * 0.7, cx + r * 0.7, cy + r * 0.7), fill=s, outline=p, width=3)
        _draw_emblem_glyph(draw, fam["emblem"]["shape"], cx, cy, r * 0.48, p, hi)
    elif shape == "trophy":
        draw.polygon([(cx - r * 0.8, cy - r * 0.7), (cx + r * 0.8, cy - r * 0.7), (cx + r * 0.45, cy + r * 0.35), (cx - r * 0.45, cy + r * 0.35)], fill=p, outline=gold)
        draw.rectangle((cx - r * 0.2, cy + r * 0.35, cx + r * 0.2, cy + r * 0.72), fill=gold)
        draw.rectangle((cx - r * 0.6, cy + r * 0.70, cx + r * 0.6, cy + r * 0.92), fill=gold)
    elif shape in ("charm", "charm_tall"):
        pad_x, pad_y = w * 0.18, h * 0.10
        draw.rounded_rectangle((pad_x, pad_y, w - pad_x, h - pad_y), radius=12, fill=dark, outline=gold, width=3)
        draw.rounded_rectangle((pad_x + 6, pad_y + 6, w - pad_x - 6, h - pad_y - 6), radius=8, fill=s, outline=p, width=2)
        _draw_emblem_glyph(draw, fam["emblem"]["shape"], cx, cy, min(w, h) * 0.28, p, hi)
    elif shape == "belt":
        draw.rounded_rectangle((12, 24, w - 12, h - 24), radius=10, fill=s, outline=gold, width=3)
        draw.rectangle((cx - 22, 16, cx + 22, h - 16), fill=dark, outline=gold, width=3)
        draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=p, outline=hi, width=2)
    elif shape == "shield":
        pts = [(22, 22), (w - 22, 22), (w - 18, h * 0.60), (cx, h - 18), (18, h * 0.60)]
        draw.polygon(pts, fill=dark, outline=gold)
        inner = [(34, 34), (w - 34, 34), (w - 30, h * 0.58), (cx, h - 34), (30, h * 0.58)]
        draw.polygon(inner, fill=s, outline=p)
        _draw_emblem_glyph(draw, fam["emblem"]["shape"], cx, cy - 8, 36, p, hi)
    elif shape == "ring":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=gold, width=10)
        draw.ellipse((cx - r * 0.55, cy - r * 0.55, cx + r * 0.55, cy + r * 0.55), fill=(0, 0, 0, 0))
        draw.polygon([(cx, cy - r * 1.15), (cx + 12, cy - r * 0.65), (cx, cy - r * 0.35), (cx - 12, cy - r * 0.65)], fill=p, outline=hi)
    else:  # jewel
        pts = [(cx, cy - r), (cx + r * 0.85, cy), (cx, cy + r), (cx - r * 0.85, cy)]
        draw.polygon(pts, fill=p, outline=gold)
        inner = [(cx, cy - r * 0.55), (cx + r * 0.45, cy), (cx, cy + r * 0.55), (cx - r * 0.45, cy)]
        draw.polygon(inner, fill=hi, outline=dark)

    return img


# ---------------------------------------------------------------------------
# Authentic D2R In-Game UI Sprite Compositing (sourced from base-files)
# ---------------------------------------------------------------------------

def _load_base_ui_sprite(base_files: Path, rel: str) -> Tuple[Image.Image, int, int, int]:
    """Decode an uncompressed vanilla D2R SpA1 v31 RGBA sprite from base-files/hd/global/ui/."""
    path = base_files / "hd/global/ui" / rel
    if not path.exists():
        raise FileNotFoundError(f"Missing vanilla D2R UI sprite: {path}")
    raw = path.read_bytes()
    magic, ver, fw, aw, h, _u0, frames, _u1, _u2, blen, _fmt = struct.unpack_from("<4sHH8I", raw)
    if magic != b"SpA1" or ver != 31 or blen != aw * h * 4:
        raise ValueError(f"Unsupported D2R sprite header in {rel}: magic={magic!r}, ver={ver}, dims=({fw},{aw},{h}), blen={blen}")
    return Image.frombytes("RGBA", (aw, h), raw[40 : 40 + blen]), fw, h, frames


def _extract_base_ui_frames(base_files: Path, rel: str) -> List[Image.Image]:
    """Extract individual frames from a horizontal vanilla D2R multi-frame sprite atlas (handling 1px gaps)."""
    atlas, fw, h, n = _load_base_ui_sprite(base_files, rel)
    if n <= 1:
        return [atlas]
    aw = atlas.width
    gap = (aw - fw * n) / max(1, n - 1)
    return [
        atlas.crop((int(round(i * (fw + gap))), 0, min(aw, int(round(i * (fw + gap))) + fw), h))
        for i in range(n)
    ]


def _slice3_h(img: Image.Image, target_w: int, target_h: int, left_cap: int, right_cap: int) -> Image.Image:
    """Scale proportionally to target_h, then horizontally 3-slice preserving ornate left/right caps."""
    scale = target_h / img.height
    scaled_w = max(4, int(round(img.width * scale)))
    scaled = img.resize((scaled_w, target_h), Image.Resampling.LANCZOS)
    lc = min(int(round(left_cap * scale)), target_w // 2 - 2)
    rc = min(int(round(right_cap * scale)), target_w - lc - 2)
    mid_src = scaled.crop((lc, 0, scaled.width - rc, target_h))
    mid_w = target_w - lc - rc
    out = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    out.paste(scaled.crop((0, 0, lc, target_h)), (0, 0))
    if mid_w > 0:
        out.paste(mid_src.resize((mid_w, target_h), Image.Resampling.LANCZOS), (lc, 0))
    out.paste(scaled.crop((scaled.width - rc, 0, scaled.width, target_h)), (target_w - rc, 0))
    return out


def _slice9(img: Image.Image, target_w: int, target_h: int, l: int, t: int, r: int, b: int) -> Image.Image:
    """Classic 9-slice preserving carved stone corners while stretching border edges cleanly."""
    sw, sh = img.size
    out = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    mw = max(1, target_w - l - r)
    mh = max(1, target_h - t - b)
    out.paste(img.crop((0, 0, l, t)), (0, 0))
    out.paste(img.crop((sw - r, 0, sw, t)), (target_w - r, 0))
    out.paste(img.crop((0, sh - b, l, sh)), (0, target_h - b))
    out.paste(img.crop((sw - r, sh - b, sw, sh)), (target_w - r, target_h - b))
    out.paste(img.crop((l, 0, sw - r, t)).resize((mw, t), Image.Resampling.LANCZOS), (l, 0))
    out.paste(img.crop((l, sh - b, sw - r, sh)).resize((mw, b), Image.Resampling.LANCZOS), (l, target_h - b))
    out.paste(img.crop((0, t, l, sh - b)).resize((l, mh), Image.Resampling.LANCZOS), (0, t))
    out.paste(img.crop((sw - r, t, sw, sh - b)).resize((r, mh), Image.Resampling.LANCZOS), (target_w - r, t))
    out.paste(img.crop((l, t, sw - r, sh - b)).resize((mw, mh), Image.Resampling.LANCZOS), (l, t))
    return out


def _crop_stone(stone_slab: Image.Image, w: int, h: int, ox: int = 0, oy: int = 0) -> Image.Image:
    """Extract a seamless non-tiled crop from D2R's unbroken 1746x1250 dark chiseled stone slab."""
    sw, sh = stone_slab.size
    if w <= sw and h <= sh:
        x0 = min(ox, sw - w)
        y0 = min(oy, sh - h)
        return stone_slab.crop((x0, y0, x0 + w, y0 + h)).copy()
    return stone_slab.resize((w, h), Image.Resampling.LANCZOS)


def _ensure_transparent_corners(img: Image.Image) -> Image.Image:
    out = img.copy()
    w, h = out.size
    for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        r, g, b, _ = out.getpixel((cx, cy))
        out.putpixel((cx, cy), (r, g, b, 0))
    return out


def _apply_inner_shadow(img: Image.Image, inset: int, top_px: int = 12, bottom_px: int = 6, max_alpha: int = 115) -> None:
    """Alpha-composite genuine dark inner cast shadows onto an RGBA stone bay."""
    w, h = img.size
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(sh)
    for dy in range(top_px):
        a = int(max_alpha * ((1.0 - dy / top_px) ** 1.4))
        dr.line([(inset, inset + dy), (w - 1 - inset, inset + dy)], fill=(0, 0, 0, a), width=1)
    for dy in range(bottom_px):
        a = int((max_alpha * 0.55) * ((1.0 - dy / bottom_px) ** 1.4))
        dr.line([(inset, h - 1 - inset - dy), (w - 1 - inset, h - 1 - inset - dy)], fill=(0, 0, 0, a), width=1)
    for dx in range(min(8, top_px)):
        a = int((max_alpha * 0.65) * ((1.0 - dx / 8.0) ** 1.4))
        dr.line([(inset + dx, inset), (inset + dx, h - 1 - inset)], fill=(0, 0, 0, a), width=1)
        dr.line([(w - 1 - inset - dx, inset), (w - 1 - inset - dx, h - 1 - inset)], fill=(0, 0, 0, a), width=1)
    img.alpha_composite(sh)


def _tint_blue_gems_to_ruby(img: Image.Image, *, boost_ruby: float = 1.0, warm_body: float = 0.0) -> Image.Image:
    """Remap vanilla D2R sapphire cabochon gems on FrontEnd/Modal buttons to Diablo crimson rubies."""
    arr = np.asarray(img, dtype=np.float32).copy()
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    blueness = np.clip((b - np.maximum(r, g * 0.85)) / 32.0, 0.0, 1.0)
    ruby_r = np.clip((b * 1.18 + g * 0.15) * boost_ruby + 28.0 * (boost_ruby - 1.0), 0.0, 255.0)
    ruby_g = np.clip((g * 0.22 + r * 0.30) * (0.9 + 0.1 * boost_ruby), 0.0, 255.0)
    ruby_b = np.clip(r * 0.32 + g * 0.08, 0.0, 255.0)
    arr[:, :, 0] = r * (1.0 - blueness) + ruby_r * blueness
    arr[:, :, 1] = g * (1.0 - blueness) + ruby_g * blueness
    arr[:, :, 2] = b * (1.0 - blueness) + ruby_b * blueness
    if warm_body > 0.0:
        arr[:, :, 0] = np.clip(arr[:, :, 0] * (1.0 + 0.12 * warm_body), 0.0, 255.0)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * (1.0 - 0.04 * warm_body), 0.0, 255.0)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * (1.0 - 0.09 * warm_body), 0.0, 255.0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def _tint_frame_for_secondary(img: Image.Image) -> Image.Image:
    """Cool hammered-gold trim slightly toward tarnished pewter for secondary D2R buttons (Take / Back)."""
    arr = np.asarray(img, dtype=np.float32).copy()
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    goldness = np.clip((np.minimum(r - b, g - b) - 12.0) / 38.0, 0.0, 1.0)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    mix = goldness * 0.50
    arr[:, :, 0] = r * (1.0 - mix) + (lum * 0.96) * mix
    arr[:, :, 1] = g * (1.0 - mix) + (lum * 0.95) * mix
    arr[:, :, 2] = b * (1.0 - mix) + (lum * 0.93) * mix
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def _tint_gold_to_blood_iron(img: Image.Image) -> Image.Image:
    """Shift hammered Horadric gold bezel into tarnished crimson blood-iron for Sacrifice Unique slots."""
    arr = np.asarray(img, dtype=np.float32).copy()
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    goldness = np.clip((r - b - 4.0) / 28.0, 0.0, 1.0)
    arr[:, :, 0] = np.clip(r * (1.0 + 0.26 * goldness), 0.0, 255.0)
    arr[:, :, 1] = np.clip(g * (1.0 - 0.50 * goldness), 0.0, 255.0)
    arr[:, :, 2] = np.clip(b * (1.0 - 0.46 * goldness), 0.0, 255.0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def _tint_gold_warm(img: Image.Image) -> Image.Image:
    """Give the Target Rare graft slot a subtle burnished-gold highlight over the base Horadric grid."""
    arr = np.asarray(img, dtype=np.float32).copy()
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    goldness = np.clip((r - b - 6.0) / 32.0, 0.0, 1.0)
    arr[:, :, 0] = np.clip(r * (1.0 + 0.10 * goldness), 0.0, 255.0)
    arr[:, :, 1] = np.clip(g * (1.0 + 0.06 * goldness), 0.0, 255.0)
    arr[:, :, 2] = np.clip(b * (1.0 - 0.08 * goldness), 0.0, 255.0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def _build_recessed_stone_bay(
    w: int,
    h: int,
    stone_slab: Image.Image,
    *,
    ox: int = 40,
    oy: int = 40,
    gold_hairline: bool = True,
    brightness: float = 0.78,
) -> Image.Image:
    bg = _crop_stone(stone_slab, w, h, ox, oy)
    bg = ImageEnhance.Brightness(bg).enhance(brightness)
    dr = ImageDraw.Draw(bg)
    dr.rectangle((0, 0, w - 1, h - 1), outline=(7, 7, 8, 255), width=2)
    dr.line([(2, 2), (w - 3, 2)], fill=(12, 12, 13, 255), width=2)
    dr.line([(2, 2), (2, h - 3)], fill=(14, 14, 15, 255), width=2)
    dr.line([(2, h - 3), (w - 3, h - 3)], fill=(64, 63, 60, 255), width=2)
    dr.line([(w - 3, 2), (w - 3, h - 3)], fill=(56, 55, 52, 255), width=2)
    dr.rectangle((4, 4, w - 5, h - 5), outline=(10, 10, 11, 255), width=2)
    if gold_hairline:
        dr.rectangle((6, 6, w - 7, h - 7), outline=(116, 100, 68, 255), width=1)
        dr.line([(7, 7), (w - 8, 7)], fill=(148, 128, 86, 255), width=1)
    _apply_inner_shadow(bg, inset=7, top_px=14, bottom_px=8, max_alpha=125)
    return bg


def _build_d2_cube_2x4_slot(
    cube_bg: Image.Image,
    grid_scale: float,
    *,
    variant: str = "standard",
) -> List[Image.Image]:
    """Slice an authentic 2x4 Horadric Cube grid (246x441 -> scaled to 143x256) with 4 hover/press states."""
    left_two = cube_bg.crop((406, 513, 627, 954))    # 221 x 441 (left bezel + 2 cols of 98px cells)
    right_frame = cube_bg.crop((725, 513, 750, 954))  # 25 x 441 (right hammered-gold bezel)
    raw_2x4 = Image.new("RGBA", (246, 441), (0, 0, 0, 255))
    raw_2x4.paste(left_two, (0, 0))
    raw_2x4.paste(right_frame, (221, 0))

    tw = int(round(raw_2x4.width * grid_scale))
    th = int(round(raw_2x4.height * grid_scale))
    base = raw_2x4.resize((tw, th), Image.Resampling.LANCZOS)
    if variant == "sacrifice":
        base = _tint_gold_to_blood_iron(base)
    elif variant == "graft":
        base = _tint_gold_warm(base)

    f0 = _ensure_transparent_corners(base)
    f1 = _ensure_transparent_corners(ImageEnhance.Brightness(base).enhance(0.80))
    f2 = _ensure_transparent_corners(ImageEnhance.Color(ImageEnhance.Brightness(base).enhance(0.65)).enhance(0.25))
    f3 = _ensure_transparent_corners(ImageEnhance.Brightness(base).enhance(1.24))
    return [f0, f1, f2, f3]


def _build_d2_offer_card(
    w: int,
    h: int,
    modal_bg: Image.Image,
    stone_slab: Image.Image,
) -> List[Image.Image]:
    """Build 4-state carved D2R gothic stone offer tablet using vanilla Modal_BG frame & corner medallions."""
    base = _crop_stone(stone_slab, w, h, ox=120, oy=260)
    base = ImageEnhance.Brightness(base).enhance(0.88)

    hdr_h = 48
    hdr_strip = _crop_stone(stone_slab, w - 24, hdr_h, ox=200, oy=60)
    hdr_strip = ImageEnhance.Brightness(hdr_strip).enhance(1.38)
    base.paste(hdr_strip, (12, 10))
    _apply_inner_shadow(base, inset=12, top_px=6, bottom_px=8, max_alpha=85)

    orig_arr = np.asarray(modal_bg, dtype=np.uint8)
    mb_arr = orig_arr.copy()
    mb_arr[24:-24, 24:-24, 3] = 0
    for cy0, cy1 in ((0, 52), (453 - 52, 453)):
        for cx0, cx1 in ((0, 52), (1245 - 52, 1245)):
            mb_arr[cy0:cy1, cx0:cx1] = orig_arr[cy0:cy1, cx0:cx1]
    fs_scaled = Image.fromarray(mb_arr, "RGBA").resize((int(1245 * 0.52), int(453 * 0.52)), Image.Resampling.LANCZOS)
    frame_9 = _slice9(fs_scaled, w, h, 28, 28, 28, 28)
    base.alpha_composite(frame_9, (0, 0))

    dr = ImageDraw.Draw(base)
    dr.line([(13, 10 + hdr_h), (w - 14, 10 + hdr_h)], fill=(9, 9, 10, 255), width=2)
    dr.line([(13, 12 + hdr_h), (w - 14, 12 + hdr_h)], fill=(94, 82, 58, 255), width=1)
    dr.rectangle((12, 10, w - 13, h - 11), outline=(108, 92, 62, 255), width=1)

    f0 = _ensure_transparent_corners(base)

    f1 = ImageEnhance.Brightness(base).enhance(0.84)
    ImageDraw.Draw(f1).rectangle((5, 5, w - 6, h - 6), outline=(176, 144, 82, 255), width=2)
    f1 = _ensure_transparent_corners(f1)

    f2 = ImageEnhance.Color(ImageEnhance.Brightness(base).enhance(0.68)).enhance(0.25)
    f2 = _ensure_transparent_corners(f2)

    f3 = ImageEnhance.Brightness(base).enhance(1.18)
    dr3 = ImageDraw.Draw(f3)
    dr3.rectangle((4, 4, w - 5, h - 5), outline=(218, 182, 104, 255), width=2)
    dr3.rectangle((7, 7, w - 8, h - 8), outline=(146, 118, 66, 255), width=1)
    f3 = _ensure_transparent_corners(f3)

    return [f0, f1, f2, f3]


def _build_d2_row_button(w: int, h: int, slot_list: Image.Image) -> List[Image.Image]:
    """Build 4-state selectable D2R stone list row preserving the un-stretched left gold ornament."""
    base = _slice3_h(slot_list, w, h, left_cap=30, right_cap=20)
    base = ImageEnhance.Brightness(base).enhance(0.86)
    dr = ImageDraw.Draw(base)
    dr.rectangle((0, 0, w - 1, h - 1), outline=(12, 12, 13, 255), width=1)
    dr.rectangle((2, 2, w - 3, h - 3), outline=(92, 80, 58, 255), width=1)

    f0 = _ensure_transparent_corners(base)

    f1 = ImageEnhance.Brightness(base).enhance(0.80)
    ImageDraw.Draw(f1).rectangle((2, 2, w - 3, h - 3), outline=(188, 154, 88, 255), width=2)
    f1 = _ensure_transparent_corners(f1)

    f2 = ImageEnhance.Color(ImageEnhance.Brightness(base).enhance(0.65)).enhance(0.25)
    f2 = _ensure_transparent_corners(f2)

    f3 = ImageEnhance.Brightness(base).enhance(1.24)
    ImageDraw.Draw(f3).rectangle((1, 1, w - 2, h - 2), outline=(224, 188, 108, 255), width=2)
    f3 = _ensure_transparent_corners(f3)

    return [f0, f1, f2, f3]


def _build_d2_panel_bg(
    w: int,
    h: int,
    *,
    controller: bool,
    panel_bg: Image.Image,
    quest_bg: Image.Image,
    party_bg: Image.Image,
    stone_slab: Image.Image,
) -> Image.Image:
    """Composite KBM (1162x1507) or Controller (1305x1421) crafting panel from authentic D2R stone frames."""
    quest_div = quest_bg.crop((76, 850, 1086, 978))
    party_hdr_stone = party_bg.crop((76, 152, 1086, 294))

    if not controller:
        img = panel_bg.copy()

        # 1. Carved Affinity Sub-Header Ribbon (x=76..1086, y=150..202)
        ribbon = party_hdr_stone.resize((1010, 52), Image.Resampling.LANCZOS)
        ribbon = ImageEnhance.Brightness(ribbon).enhance(0.76)
        dr_r = ImageDraw.Draw(ribbon)
        dr_r.line([(0, 0), (1009, 0)], fill=(12, 11, 11, 255), width=2)
        dr_r.line([(0, 50), (1009, 50)], fill=(138, 118, 78, 255), width=1)
        dr_r.line([(0, 51), (1009, 51)], fill=(10, 10, 11, 255), width=1)
        _apply_inner_shadow(ribbon, inset=1, top_px=6, bottom_px=4, max_alpha=75)
        img.paste(ribbon, (76, 150))

        # 2. Recessed Stone Staging Bay (x=79..1083, y=208..506, 1004x298)
        staging = _build_recessed_stone_bay(1004, 298, stone_slab, ox=160, oy=80, gold_hairline=True, brightness=0.82)
        img.paste(staging, (79, 208))

        # 3. Genuine QuestLog Carved Floral Stone Divider Plaque (x=76..1086, y=510..562, 1010x52)
        div_bar = _slice3_h(quest_div, 1010, 52, left_cap=210, right_cap=210)
        img.paste(div_bar, (76, 510))

        # 4. Recessed Stone Offers / Picker Vault (x=79..1083, y=566..1360, 1004x794)
        vault = _build_recessed_stone_bay(1004, 794, stone_slab, ox=180, oy=320, gold_hairline=False, brightness=0.66)
        img.paste(vault, (79, 566))

        # 5. Carved Stone Footer Bar (x=76..1086, y=1366..1444, 1010x78)
        footer = _build_recessed_stone_bay(1010, 78, stone_slab, ox=120, oy=1000, gold_hairline=True, brightness=0.92)
        img.paste(footer, (76, 1366))

        return _ensure_transparent_corners(img)

    # Controller (1305 x 1421): symmetric braided stone border without KBM close-button cutout
    sym_panel = panel_bg.copy()
    top_left_corner = panel_bg.crop((0, 0, 160, 150)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    sym_panel.paste(top_left_corner, (1162 - 160, 0))
    sp_arr = np.asarray(sym_panel, dtype=np.uint8).copy()
    sp_arr[52:-52, 66:-66, 3] = 0
    ctrl_border = _slice9(Image.fromarray(sp_arr, "RGBA"), w, h, 66, 52, 66, 52)

    img = _crop_stone(stone_slab, w, h, ox=80, oy=20)
    img = ImageEnhance.Brightness(img).enhance(0.84)
    img.alpha_composite(ctrl_border, (0, 0))

    # Top Carved Title + Affinity Plaque (cropped cleanly inside corner medallions, x=130..1032)
    title_plaque = sym_panel.crop((130, 56, 1032, 144)).resize((1197, 94), Image.Resampling.LANCZOS)
    dr_tp = ImageDraw.Draw(title_plaque)
    dr_tp.rectangle((0, 0, 1196, 93), outline=(10, 10, 11, 255), width=1)
    img.paste(title_plaque, (54, 42))

    # Staging Bay (x=54..1251, y=140..438, 1197x298)
    staging = _build_recessed_stone_bay(1197, 298, stone_slab, ox=100, oy=120, gold_hairline=True, brightness=0.82)
    img.paste(staging, (54, 140))

    # Ornate QuestLog Carved Floral Stone Divider (x=50..1255, y=442..490, 1205x48)
    div_bar = _slice3_h(quest_div, 1205, 48, left_cap=210, right_cap=210)
    img.paste(div_bar, (50, 442))

    # Offers / Picker Vault (x=54..1251, y=494..1274, 1197x780)
    vault = _build_recessed_stone_bay(1197, 780, stone_slab, ox=120, oy=360, gold_hairline=False, brightness=0.66)
    img.paste(vault, (54, 494))

    # Footer Bar (x=54..1251, y=1280..1362, 1197x82)
    footer = _build_recessed_stone_bay(1197, 82, stone_slab, ox=120, oy=1000, gold_hairline=True, brightness=0.92)
    img.paste(footer, (54, 1280))

    return _ensure_transparent_corners(img)


def _clamp_u8(v: float) -> int:
    return 0 if v < 0.0 else (255 if v > 255.0 else int(round(v)))


def _lerp_rgb(a: Tuple[float, float, float], b: Tuple[float, float, float], t: float) -> Tuple[float, float, float]:
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _render_compass_bezel_png() -> Image.Image:
    """Render 128x128 hammered antique-brass & wrought-iron astrolabe compass bezel (2x SSAA 256x256 -> Lanczos)."""
    sz = 256
    cx = cy = (sz - 1) * 0.5
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    px = img.load()

    # Palette anchors (linearized visually for D2R dark-gothic brass & wrought iron)
    iron_dark = (24.0, 20.0, 18.0)
    iron_hi = (66.0, 58.0, 52.0)
    brass_shadow = (74.0, 50.0, 20.0)      # deep burnished bronze
    brass_mid = (164.0, 126.0, 62.0)       # antique brass
    brass_hi = (232.0, 198.0, 124.0)       # #E2C17A specular highlight
    obsidian_center = (26.0, 22.0, 20.0)   # #191513
    obsidian_rim = (10.0, 8.0, 8.0)        # #0A0808
    engrave_col = (94.0, 74.0, 40.0)

    lx, ly = -0.68, -0.73  # upper-left gothic key light

    for y in range(sz):
        dy = (y - cy) * 0.5  # radius in 1x (128px) units
        for x in range(sz):
            dx = (x - cx) * 0.5
            r = math.hypot(dx, dy)
            if r > 62.0:
                continue

            # Deterministic subtle metallic hammer grain (zero RNG)
            grain = (((x * 37 + y * 91) ^ (x * 13 - y * 53)) & 31) / 31.0 - 0.5
            inv_r = (1.0 / r) if r > 1e-4 else 0.0
            nx, ny = dx * inv_r, dy * inv_r
            ndotl = nx * lx + ny * ly  # [-1, +1], bright at top-left

            if r > 56.0:
                # Soft ambient outer drop-shadow halo (r = 56..62)
                t = (62.0 - r) / 6.0
                a = _clamp_u8(168.0 * (t * t * (3.0 - 2.0 * t)))
                px[x, y] = (4, 3, 3, a)
            elif r > 50.0:
                # Dark wrought-iron outer casing ring (r = 50..56) with rounded ridge profile
                u = (r - 50.0) / 6.0
                bevel = math.sin(math.pi * u)
                lit = 0.45 + 0.55 * (0.5 + 0.5 * ndotl) * bevel + grain * 0.08
                rgb = _lerp_rgb(iron_dark, iron_hi, lit)
                # Subtle dark forged seam at inner/outer edges
                if r < 50.55 or r > 55.55:
                    rgb = (rgb[0] * 0.55, rgb[1] * 0.55, rgb[2] * 0.55)
                px[x, y] = (_clamp_u8(rgb[0]), _clamp_u8(rgb[1]), _clamp_u8(rgb[2]), 255)
            elif r > 43.0:
                # Sculpted antique-brass torus bevel ring (r = 43..50)
                u = (r - 43.0) / 7.0
                arch = math.sin(math.pi * u)
                slope = math.cos(math.pi * u)  # radial slope for 3D bevel highlight
                lit_dir = 0.5 + 0.5 * ndotl
                # Combine torus curvature + upper-left directional specular
                tone = 0.18 + 0.62 * lit_dir * (0.55 + 0.45 * arch) + 0.22 * max(0.0, -slope * ndotl)
                spec = max(0.0, lit_dir * arch - 0.52) * 1.45
                if tone < 0.55:
                    rgb = _lerp_rgb(brass_shadow, brass_mid, tone / 0.55)
                else:
                    rgb = _lerp_rgb(brass_mid, brass_hi, (tone - 0.55) / 0.45)
                rgb = _lerp_rgb(rgb, (252.0, 232.0, 168.0), min(0.85, spec))
                # Fine forged lathe ring + hammered grain
                lathe = 1.0 + 0.04 * math.sin((r - 43.0) * 5.2) + grain * 0.06
                if r < 43.45 or r > 49.65:
                    lathe *= 0.62
                px[x, y] = (_clamp_u8(rgb[0] * lathe), _clamp_u8(rgb[1] * lathe), _clamp_u8(rgb[2] * lathe), 255)
            elif r > 41.5:
                # Deep recessed wrought-iron inner lip
                px[x, y] = (14, 11, 10, 255)
            else:
                # Deep recessed obsidian dial interior (r = 0..41.5)
                t_rad = r / 41.5
                rgb = _lerp_rgb(obsidian_center, obsidian_rim, t_rad * t_rad)
                # Inner cast shadow along upper-left bezel lip
                if r > 33.0:
                    sh = ((r - 33.0) / 8.5) * max(0.0, ndotl)
                    rgb = (rgb[0] * (1.0 - 0.55 * sh), rgb[1] * (1.0 - 0.55 * sh), rgb[2] * (1.0 - 0.55 * sh))
                # Faint engraved astrolabe concentric rings & subtle degree crosshairs
                ang = math.atan2(dy, dx)
                ring_hit = (abs(r - 22.0) < 0.55) or (abs(r - 33.5) < 0.55) or (abs(r - 39.2) < 0.45)
                # 8 radial hairline spokes between r = 22..39
                spoke_mod = abs(((ang / (math.pi / 4.0)) + 4.5) % 1.0 - 0.5)
                spoke_hit = (22.0 < r < 39.0) and (spoke_mod * r < 0.34)
                # 24 delicate compass degree ticks along r = 36.2..39.2
                tick_mod = abs(((ang / (math.pi / 12.0)) + 12.5) % 1.0 - 0.5)
                tick_hit = (36.2 < r < 39.2) and (tick_mod * r < 0.32)
                if ring_hit:
                    rgb = _lerp_rgb(rgb, engrave_col, 0.28)
                elif tick_hit:
                    rgb = _lerp_rgb(rgb, engrave_col, 0.24)
                elif spoke_hit:
                    rgb = _lerp_rgb(rgb, engrave_col, 0.16)
                rgb = (rgb[0] + grain * 2.5, rgb[1] + grain * 2.0, rgb[2] + grain * 2.0)
                px[x, y] = (_clamp_u8(rgb[0]), _clamp_u8(rgb[1]), _clamp_u8(rgb[2]), 255)

    draw = ImageDraw.Draw(img)

    # 4 Forged-gold cardinal diamond notches (N / E / S / W) at r = 46.5 (93px in 2x space)
    for deg in (0, 90, 180, 270):
        rad = math.radians(deg)
        mx = cx + math.cos(rad) * 93.0
        my = cy + math.sin(rad) * 93.0
        ux, uy = math.cos(rad), math.sin(rad)
        tx, ty = -uy, ux
        # Elongated gothic diamond pointing inward toward the dial
        p_out = (mx + ux * 11.0, my + uy * 11.0)
        p_in = (mx - ux * 13.0, my - uy * 13.0)
        p_l = (mx + tx * 8.0, my + ty * 8.0)
        p_r = (mx - tx * 8.0, my - ty * 8.0)
        # Dark recessed iron bezel outline
        draw.polygon([p_out, p_l, p_in, p_r], fill=(42, 28, 12, 255), outline=(18, 13, 10, 255))
        # Upper-left bright gold facet & lower-right burnished bronze facet
        draw.polygon([p_out, p_l, (mx, my)], fill=(248, 224, 152, 255))
        draw.polygon([p_l, p_in, (mx, my)], fill=(214, 176, 98, 255))
        draw.polygon([p_out, (mx, my), p_r], fill=(198, 156, 78, 255))
        draw.polygon([p_in, (mx, my), p_r], fill=(122, 86, 36, 255))

    # 4 Subtle intercardinal forged brass rivets (NE / SE / SW / NW) at r = 46.5
    for deg in (45, 135, 225, 315):
        rad = math.radians(deg)
        rx = cx + math.cos(rad) * 93.0
        ry = cy + math.sin(rad) * 93.0
        draw.ellipse((rx - 6.5, ry - 6.5, rx + 6.5, ry + 6.5), fill=(26, 18, 12, 255))
        draw.ellipse((rx - 4.8, ry - 4.8, rx + 4.8, ry + 4.8), fill=(154, 118, 58, 255))
        draw.ellipse((rx - 3.6, ry - 3.6, rx + 1.2, ry + 1.2), fill=(242, 214, 140, 255))

    return img.resize((128, 128), Image.Resampling.LANCZOS)


def _add_radial_glow(img: Image.Image, cx: float, cy: float, radius: float, rgb: Tuple[int, int, int], max_alpha: int) -> None:
    """Alpha-composite a soft confined radial glow (zero bleed to corners)."""
    w, h = img.size
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gp = glow.load()
    x0 = max(0, int(cx - radius - 1))
    x1 = min(w - 1, int(cx + radius + 1))
    y0 = max(0, int(cy - radius - 1))
    y1 = min(h - 1, int(cy + radius + 1))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            d = math.hypot(x - cx, y - cy)
            if d < radius:
                t = 1.0 - (d / radius)
                a = _clamp_u8(max_alpha * (t * t))
                gp[x, y] = (rgb[0], rgb[1], rgb[2], a)
    img.alpha_composite(glow)


def _render_compass_crest_png(kind: str) -> Image.Image:
    """Render 64x64 faceted gothic affinity / altar-ready hub crest (2x SSAA 128x128 -> Lanczos)."""
    sz = 128
    cx = cy = 63.5
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))

    if kind == "blood":
        _add_radial_glow(img, cx, cy + 4.0, 52.0, (217, 43, 52), 115)
        dr = ImageDraw.Draw(img)
        # Dark wrought-iron filigree prongs framing the ruby teardrop
        filigree_l = [(cx - 34, cy - 10), (cx - 44, cy + 16), (cx - 28, cy + 40), (cx - 10, cy + 48), (cx - 22, cy + 30), (cx - 30, cy + 10)]
        filigree_r = [(cx + 34, cy - 10), (cx + 44, cy + 16), (cx + 28, cy + 40), (cx + 10, cy + 48), (cx + 22, cy + 30), (cx + 30, cy + 10)]
        dr.polygon(filigree_l, fill=(44, 36, 34, 255), outline=(18, 14, 14, 255))
        dr.polygon(filigree_r, fill=(38, 30, 28, 255), outline=(18, 14, 14, 255))
        # Subtle brass filigree collar at base
        dr.polygon([(cx - 14, cy + 44), (cx + 14, cy + 44), (cx + 8, cy + 54), (cx - 8, cy + 54)], fill=(138, 104, 52, 255), outline=(28, 20, 14, 255))
        # Outer ruby teardrop silhouette (faceted gem)
        top = (cx, cy - 48)
        ul = (cx - 24, cy - 4)
        ur = (cx + 24, cy - 4)
        ll = (cx - 28, cy + 20)
        lr = (cx + 28, cy + 20)
        bot = (cx, cy + 44)
        ctr = (cx, cy + 8)
        inner_top = (cx, cy - 22)
        inner_l = (cx - 14, cy + 14)
        inner_r = (cx + 14, cy + 14)
        inner_bot = (cx, cy + 28)
        dr.polygon([top, ur, lr, bot, ll, ul], fill=(74, 13, 18, 255), outline=(26, 8, 10, 255))
        # Outer gem bevel facets
        dr.polygon([top, ul, inner_top], fill=(255, 122, 112, 255))       # #FF7A70 bright specular
        dr.polygon([top, inner_top, ur], fill=(217, 43, 52, 255))        # #D92B34 crimson core
        dr.polygon([ul, ll, inner_l, inner_top], fill=(232, 68, 72, 255))
        dr.polygon([ur, inner_top, inner_r, lr], fill=(150, 22, 30, 255))
        dr.polygon([ll, bot, inner_bot, inner_l], fill=(122, 18, 24, 255))
        dr.polygon([lr, inner_r, inner_bot, bot], fill=(74, 13, 18, 255))  # #4A0D12 deep shadow
        # Luminous inner table facets
        dr.polygon([inner_top, inner_l, ctr], fill=(255, 148, 136, 255))
        dr.polygon([inner_top, ctr, inner_r], fill=(224, 52, 60, 255))
        dr.polygon([inner_l, inner_bot, ctr], fill=(186, 30, 38, 255))
        dr.polygon([inner_r, ctr, inner_bot], fill=(128, 18, 26, 255))
        # Crisp pinpoint ruby gleam
        dr.polygon([(cx - 6, cy - 16), (cx - 2, cy - 22), (cx + 2, cy - 12), (cx - 5, cy - 6)], fill=(255, 226, 220, 255))

    elif kind == "iron":
        _add_radial_glow(img, cx, cy - 6.0, 50.0, (242, 140, 40), 120)
        dr = ImageDraw.Draw(img)
        # Hammered dark-steel anvil body & horn (#524C48 forged iron)
        anvil_top = [(cx - 46, cy - 6), (cx - 24, cy - 16), (cx + 38, cy - 16), (cx + 44, cy - 6), (cx + 26, cy + 10), (cx - 24, cy + 10)]
        dr.polygon(anvil_top, fill=(82, 76, 72, 255), outline=(24, 22, 20, 255))
        # Top-left forged steel highlight bevel on anvil face
        dr.polygon([(cx - 44, cy - 6), (cx - 24, cy - 15), (cx + 36, cy - 15), (cx + 26, cy - 8), (cx - 22, cy - 8)], fill=(134, 126, 118, 255))
        # Anvil waist & heavy forged base
        dr.polygon([(cx - 18, cy + 10), (cx + 18, cy + 10), (cx + 24, cy + 32), (cx - 24, cy + 32)], fill=(66, 60, 56, 255), outline=(22, 20, 18, 255))
        dr.polygon([(cx - 34, cy + 30), (cx + 34, cy + 30), (cx + 38, cy + 44), (cx - 38, cy + 44)], fill=(96, 88, 82, 255), outline=(22, 20, 18, 255))
        dr.line([(cx - 32, cy + 32), (cx + 32, cy + 32)], fill=(154, 144, 134, 255), width=2)
        # Blazing molten-amber forge crucible core rising from anvil heart
        outer_flame = [(cx, cy - 48), (cx + 22, cy - 18), (cx + 14, cy + 8), (cx, cy + 18), (cx - 14, cy + 8), (cx - 22, cy - 18)]
        mid_flame = [(cx, cy - 36), (cx + 14, cy - 14), (cx + 9, cy + 4), (cx, cy + 12), (cx - 9, cy + 4), (cx - 14, cy - 14)]
        core_flame = [(cx, cy - 22), (cx + 7, cy - 8), (cx, cy + 4), (cx - 7, cy - 8)]
        dr.polygon(outer_flame, fill=(178, 72, 16, 255), outline=(64, 22, 6, 255))
        dr.polygon([(cx, cy - 48), (cx - 22, cy - 18), (cx, cy - 10)], fill=(242, 140, 40, 255))  # #F28C28
        dr.polygon(mid_flame, fill=(248, 162, 52, 255))
        dr.polygon(core_flame, fill=(255, 224, 138, 255))  # #FFE08A crucible heart
        # Twin glowing embers flanking crucible
        dr.polygon([(cx - 28, cy - 26), (cx - 23, cy - 32), (cx - 20, cy - 24)], fill=(255, 206, 108, 255))
        dr.polygon([(cx + 28, cy - 24), (cx + 24, cy - 30), (cx + 21, cy - 22)], fill=(255, 196, 92, 255))

    elif kind == "storm":
        _add_radial_glow(img, cx, cy, 52.0, (72, 196, 255), 125)
        dr = ImageDraw.Draw(img)
        # Tarnished silver rune-spire prongs framing the sapphire crystal
        dr.polygon([(cx - 38, cy), (cx - 22, cy - 22), (cx - 16, cy - 10), (cx - 26, cy), (cx - 16, cy + 10), (cx - 22, cy + 22)], fill=(138, 152, 168, 255), outline=(26, 42, 66, 255))
        dr.polygon([(cx + 38, cy), (cx + 22, cy - 22), (cx + 16, cy - 10), (cx + 26, cy), (cx + 16, cy + 10), (cx + 22, cy + 22)], fill=(104, 118, 136, 255), outline=(26, 42, 66, 255))
        # Faceted sapphire-cyan rune crystal (#1A355E rim, #48C4FF core, #DDF7FF spark)
        top = (cx, cy - 50)
        bot = (cx, cy + 50)
        ml = (cx - 26, cy)
        mr = (cx + 26, cy)
        ctr = (cx, cy)
        dr.polygon([top, mr, bot, ml], fill=(26, 53, 94, 255), outline=(16, 30, 56, 255))
        dr.polygon([top, ml, ctr], fill=(136, 224, 255, 255))
        dr.polygon([top, ctr, mr], fill=(72, 196, 255, 255))      # #48C4FF
        dr.polygon([ml, bot, ctr], fill=(42, 134, 214, 255))
        dr.polygon([mr, ctr, bot], fill=(26, 53, 94, 255))        # #1A355E
        # Razor-sharp crackling lightning bolt carved through crystal heart (#DDF7FF)
        bolt = [
            (cx + 8, cy - 42),
            (cx - 14, cy + 2),
            (cx + 1, cy + 2),
            (cx - 10, cy + 42),
            (cx + 16, cy - 4),
            (cx + 1, cy - 4),
        ]
        dr.polygon(bolt, fill=(221, 247, 255, 255), outline=(72, 196, 255, 255))

    elif kind == "quicksilver":
        _add_radial_glow(img, cx, cy, 52.0, (242, 210, 122), 115)
        dr = ImageDraw.Draw(img)
        # Antique-gold astrolabe meridian ring behind orb (#5C4C28 trim, #F2D27A rim)
        dr.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), outline=(92, 76, 40, 255), width=6)
        dr.ellipse((cx - 36, cy - 36, cx + 36, cy + 36), outline=(228, 192, 102, 255), width=2)
        # Twin sweeping mirror-silver mercury crescents / wings (#DCEAF5 sheen)
        wing_l = [(cx - 52, cy - 22), (cx - 26, cy - 16), (cx - 18, cy), (cx - 28, cy + 18), (cx - 48, cy + 20), (cx - 34, cy + 2)]
        wing_r = [(cx + 52, cy - 22), (cx + 26, cy - 16), (cx + 18, cy), (cx + 28, cy + 18), (cx + 48, cy + 20), (cx + 34, cy + 2)]
        dr.polygon(wing_l, fill=(220, 234, 245, 255), outline=(74, 86, 102, 255))
        dr.polygon(wing_r, fill=(192, 212, 228, 255), outline=(74, 86, 102, 255))
        dr.line([(cx - 48, cy - 18), (cx - 24, cy - 10)], fill=(250, 254, 255, 255), width=2)
        dr.line([(cx + 48, cy - 18), (cx + 24, cy - 10)], fill=(242, 250, 255, 255), width=2)
        # Luminous liquid-gold central astrolabe orb (#F2D27A -> #FFF5D2 specular)
        dr.ellipse((cx - 24, cy - 24, cx + 24, cy + 24), fill=(166, 130, 56, 255), outline=(92, 76, 40, 255), width=3)
        dr.ellipse((cx - 20, cy - 20, cx + 20, cy + 20), fill=(242, 210, 122, 255))
        dr.ellipse((cx - 14, cy - 16, cx + 8, cy + 6), fill=(255, 242, 194, 255))
        dr.ellipse((cx - 9, cy - 12, cx - 1, cy - 4), fill=(255, 255, 248, 255))
        # Cardinal gold finials
        for dx, dy in ((0, -44), (0, 44)):
            dr.polygon([(cx + dx, cy + dy - 6), (cx + dx + 5, cy + dy), (cx + dx, cy + dy + 6), (cx + dx - 5, cy + dy)], fill=(242, 210, 122, 255), outline=(92, 76, 40, 255))

    elif kind == "coven":
        _add_radial_glow(img, cx, cy, 52.0, (46, 200, 104), 125)
        dr = ImageDraw.Draw(img)
        # Emerald ritual hex bezel + horned necromantic skull silhouette
        hex_pts = [(cx + math.cos(math.radians(i * 60 - 90)) * 44, cy + math.sin(math.radians(i * 60 - 90)) * 46) for i in range(6)]
        dr.polygon(hex_pts, fill=(24, 58, 36, 255), outline=(96, 240, 146, 255))
        dr.ellipse((cx - 24, cy - 22, cx + 24, cy + 18), fill=(46, 200, 104, 255), outline=(18, 44, 28, 255), width=3)
        dr.polygon([(cx - 14, cy + 10), (cx + 14, cy + 10), (cx + 10, cy + 34), (cx - 10, cy + 34)], fill=(46, 200, 104, 255), outline=(18, 44, 28, 255))
        dr.polygon([(cx - 20, cy - 14), (cx - 42, cy - 42), (cx - 8, cy - 22)], fill=(142, 255, 182, 255), outline=(18, 44, 28, 255))
        dr.polygon([(cx + 20, cy - 14), (cx + 42, cy - 42), (cx + 8, cy - 22)], fill=(142, 255, 182, 255), outline=(18, 44, 28, 255))
        dr.ellipse((cx - 12, cy - 6, cx - 4, cy + 2), fill=(12, 24, 16, 255))
        dr.ellipse((cx + 4, cy - 6, cx + 12, cy + 2), fill=(12, 24, 16, 255))

    elif kind == "aether":
        _add_radial_glow(img, cx, cy, 52.0, (184, 76, 232), 130)
        dr = ImageDraw.Draw(img)
        # Violet arcane resonance 4-point star + crystalline diamond core
        dr.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), outline=(92, 38, 128, 255), width=5)
        dr.ellipse((cx - 36, cy - 36, cx + 36, cy + 36), outline=(214, 136, 252, 255), width=2)
        star = []
        for idx in range(8):
            ang = math.radians(idx * 45.0 - 90.0)
            rr = 48.0 if (idx % 2 == 0) else 18.0
            star.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
        dr.polygon(star, fill=(184, 76, 232, 255), outline=(56, 18, 86, 255))
        dr.polygon([(cx, cy - 22), (cx + 22, cy), (cx, cy + 22), (cx - 22, cy)], fill=(242, 196, 255, 255), outline=(112, 42, 162, 255))
        dr.polygon([(cx, cy - 10), (cx + 10, cy), (cx, cy + 10), (cx - 10, cy)], fill=(255, 248, 255, 255))

    else:  # "ready" — radiant emerald-and-gold Rift Altar 8-point star/diamond crest
        _add_radial_glow(img, cx, cy, 54.0, (74, 230, 136), 130)
        dr = ImageDraw.Draw(img)
        # Forged-gold 8-point gothic star bezel (#F7DF8A highlight, #9C742C shadow)
        star_pts = []
        for idx in range(16):
            ang = math.radians(idx * 22.5 - 90.0)
            rr = 48.0 if (idx % 2 == 0) else 22.0
            star_pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
        dr.polygon(star_pts, fill=(184, 144, 62, 255), outline=(66, 48, 18, 255))
        # Upper-left gold specular rays
        for idx in (0, 12, 14, 2):
            a0 = math.radians(idx * 22.5 - 90.0)
            a1 = math.radians((idx + 1) * 22.5 - 90.0)
            dr.polygon([
                (cx, cy),
                (cx + math.cos(a0) * 46.0, cy + math.sin(a0) * 46.0),
                (cx + math.cos(a1) * 21.0, cy + math.sin(a1) * 21.0),
            ], fill=(247, 223, 138, 255))
        # Faceted emerald diamond heart (#4AE688 core, #C8FFE0 specular, #166E3C shadow)
        top = (cx, cy - 30)
        right = (cx + 30, cy)
        bot = (cx, cy + 30)
        left = (cx - 30, cy)
        ctr = (cx, cy)
        dr.polygon([top, right, bot, left], fill=(22, 110, 60, 255), outline=(247, 223, 138, 255))
        dr.polygon([top, left, ctr], fill=(186, 255, 214, 255))
        dr.polygon([top, ctr, right], fill=(74, 230, 136, 255))     # #4AE688
        dr.polygon([left, bot, ctr], fill=(42, 178, 98, 255))
        dr.polygon([right, ctr, bot], fill=(22, 110, 60, 255))
        dr.polygon([(cx, cy - 13), (cx + 13, cy), (cx, cy + 13), (cx - 13, cy)], fill=(224, 255, 236, 255))

    return img.resize((64, 64), Image.Resampling.LANCZOS)


def _render_town_forge_automap_png() -> Image.Image:
    """64x64 automap emblem of the town Horadric Forge: a gold-rimmed dark seal holding a
    brass anvil with a hammer raised over it (2x SSAA 128x128 -> Lanczos)."""
    sz = 128
    cx = cy = 63.5
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    _add_radial_glow(img, cx, cy, 60.0, (255, 176, 64), 110)
    dr = ImageDraw.Draw(img)
    gold = (236, 196, 104, 255)
    gold_hi = (255, 232, 160, 255)
    gold_lo = (150, 108, 44, 255)
    ink = (24, 18, 14, 255)
    # Seal: dark disc inside a double gold rim, so the emblem reads on any map colour.
    dr.ellipse((cx - 52, cy - 52, cx + 52, cy + 52), fill=(26, 20, 18, 240), outline=ink, width=3)
    dr.ellipse((cx - 49, cy - 49, cx + 49, cy + 49), outline=gold, width=5)
    dr.ellipse((cx - 41, cy - 41, cx + 41, cy + 41), outline=gold_lo, width=2)
    # Anvil: horn left, flat face, waist, footed base.
    face = [(cx - 36, cy + 2), (cx - 16, cy - 6), (cx + 30, cy - 6), (cx + 30, cy + 6), (cx + 14, cy + 10), (cx - 14, cy + 10)]
    dr.polygon(face, fill=gold, outline=ink)
    dr.polygon([(cx - 34, cy + 1), (cx - 16, cy - 5), (cx + 29, cy - 5), (cx + 29, cy - 1), (cx - 15, cy - 1)], fill=gold_hi)
    dr.polygon([(cx - 10, cy + 10), (cx + 10, cy + 10), (cx + 14, cy + 24), (cx - 14, cy + 24)], fill=gold_lo, outline=ink)
    dr.polygon([(cx - 24, cy + 23), (cx + 24, cy + 23), (cx + 28, cy + 34), (cx - 28, cy + 34)], fill=gold, outline=ink)
    dr.line([(cx - 22, cy + 25), (cx + 22, cy + 25)], fill=gold_hi, width=2)
    # Hammer raised over the face: haft running up to the right, head tilted.
    dr.line([(cx + 2, cy - 12), (cx + 26, cy - 34)], fill=ink, width=9)
    dr.line([(cx + 2, cy - 12), (cx + 26, cy - 34)], fill=(168, 118, 62, 255), width=5)
    head = [(cx - 12, cy - 30), (cx + 2, cy - 44), (cx + 12, cy - 34), (cx - 2, cy - 20)]
    dr.polygon(head, fill=(196, 200, 208, 255), outline=ink)
    dr.line([(cx - 9, cy - 30), (cx + 2, cy - 41)], fill=(240, 244, 250, 255), width=3)
    # Strike sparks between hammer and anvil.
    for sx, sy in ((-20, -14), (-26, -6), (-14, -20)):
        dr.polygon([(cx + sx, cy + sy - 4), (cx + sx + 3, cy + sy), (cx + sx, cy + sy + 4), (cx + sx - 3, cy + sy)], fill=(255, 226, 140, 255))
    return img.resize((64, 64), Image.Resampling.LANCZOS)


def build_compass_textures() -> Dict[Path, bytes]:
    """Generate the 6 bespoke Forged-Brass Event Compass bezel + affinity/ready hub crest PNGs."""
    outputs: Dict[Path, bytes] = {}
    ui_dir = MOD_ROOT / "data/hd/global/ui/season2/ui"
    outputs[ui_dir / "compass_bezel.png"] = encode_png_deterministic(_render_compass_bezel_png())
    for kind in ("blood", "iron", "storm", "quicksilver", "coven", "aether", "ready"):
        outputs[ui_dir / f"compass_crest_{kind}.png"] = encode_png_deterministic(_render_compass_crest_png(kind))
    outputs[ui_dir / "automap_town_forge.png"] = encode_png_deterministic(_render_town_forge_automap_png())
    return outputs


def build_ui_frame_sprites(base_files: Path) -> Dict[Path, bytes]:
    """Generate authentic D2R-themed Season 2 SpA1 v31 UI sprites composited from vanilla base-files art."""
    outputs: Dict[Path, bytes] = {}
    ui_dir = MOD_ROOT / "data/hd/global/ui/season2/ui"

    panel_bg, _, _, _ = _load_base_ui_sprite(base_files, "panel/panel_bg.sprite")
    quest_bg, _, _, _ = _load_base_ui_sprite(base_files, "panel/quest_log/questlog_bg.sprite")
    party_bg, _, _, _ = _load_base_ui_sprite(base_files, "panel/party/party_bg.sprite")
    cube_bg, _, _, _ = _load_base_ui_sprite(base_files, "panel/horadric_cube/horadriccube_bg.sprite")
    modal_bg, _, _, _ = _load_base_ui_sprite(base_files, "panel/modals/modal_bg.sprite")
    slot_list, _, _, _ = _load_base_ui_sprite(base_files, "panel/loot_filter/slot_large_list.sprite")
    ctrl_opt, _, _, _ = _load_base_ui_sprite(base_files, "controller/panel/options/panel_options_bg.sprite")
    fe_small_frames = _extract_base_ui_frames(base_files, "frontend/hd/final/frontend_buttonsmall.sprite")
    modal_btn_frames = _extract_base_ui_frames(base_files, "panel/modals/modalbutton.sprite")

    stone_slab = ctrl_opt.crop((24, 140, 1770, 1390))

    def emit_single(name: str, img: Image.Image) -> None:
        hi = _ensure_transparent_corners(img)
        lo = _ensure_transparent_corners(
            hi.resize((max(2, hi.width // 2), max(2, hi.height // 2)), Image.Resampling.LANCZOS)
        )
        outputs[ui_dir / f"{name}.sprite"] = encode_sprite_v31(hi)
        outputs[ui_dir / f"{name}.lowend.sprite"] = encode_sprite_v31(lo)

    def emit_4frame(name: str, frames: List[Image.Image]) -> None:
        hi_frames = [_ensure_transparent_corners(fr) for fr in frames]
        lo_frames = [
            _ensure_transparent_corners(
                fr.resize((max(2, fr.width // 2), max(2, fr.height // 2)), Image.Resampling.LANCZOS)
            )
            for fr in hi_frames
        ]
        outputs[ui_dir / f"{name}.sprite"] = encode_sprite_v31_frames(hi_frames)
        outputs[ui_dir / f"{name}.lowend.sprite"] = encode_sprite_v31_frames(lo_frames)

    emit_single(
        "crafting_table_bg",
        _build_d2_panel_bg(
            1162, 1507,
            controller=False,
            panel_bg=panel_bg,
            quest_bg=quest_bg,
            party_bg=party_bg,
            stone_slab=stone_slab,
        ),
    )
    emit_single(
        "crafting_table_ctrl_bg",
        _build_d2_panel_bg(
            1305, 1421,
            controller=True,
            panel_bg=panel_bg,
            quest_bg=quest_bg,
            party_bg=party_bg,
            stone_slab=stone_slab,
        ),
    )

    emit_4frame("slot_frame", _build_d2_cube_2x4_slot(cube_bg, FORGE_GRID_SCALE, variant="standard"))
    emit_4frame("slot_frame_graft", _build_d2_cube_2x4_slot(cube_bg, FORGE_GRID_SCALE, variant="graft"))
    emit_4frame("slot_frame_sacrifice", _build_d2_cube_2x4_slot(cube_bg, FORGE_GRID_SCALE, variant="sacrifice"))

    emit_4frame("offer_card_bg", _build_d2_offer_card(984, 248, modal_bg, stone_slab))
    emit_4frame("offer_card_ctrl_bg", _build_d2_offer_card(1177, 244, modal_bg, stone_slab))

    # Primary Forge button: vanilla FrontEnd_ButtonSmall 3-sliced with Diablo crimson rubies
    emit_4frame(
        "btn_forge",
        [
            _tint_blue_gems_to_ruby(
                _slice3_h(fr, 206, 56, 62, 62),
                boost_ruby=1.45 if idx == 0 else (1.15 if idx != 2 else 1.0),
                warm_body=0.45 if idx != 2 else 0.0,
            )
            for idx, fr in enumerate(fe_small_frames)
        ],
    )
    # Secondary Take / Back button: vanilla FrontEnd_ButtonSmall sapphire gems + tarnished pewter trim
    emit_4frame(
        "btn_take",
        [_tint_frame_for_secondary(_slice3_h(fr, 206, 56, 62, 62)) for fr in fe_small_frames],
    )
    # Selectable list rows (Graft candidates & Affix picker): vanilla Slot_Large_List 3-sliced
    emit_4frame("btn_wide_row", _build_d2_row_button(624, 40, slot_list))
    emit_4frame("btn_affix_row", _build_d2_row_button(956, 82, slot_list))
    # Wide Confirm / Stage Sigil button: vanilla ModalButton 3-sliced with crimson rubies
    emit_4frame(
        "btn_forge_token",
        [
            _tint_blue_gems_to_ruby(
                _slice3_h(fr, 340, 56, 68, 68),
                boost_ruby=1.35 if idx == 0 else 1.0,
                warm_body=0.25 if idx != 2 else 0.0,
            )
            for idx, fr in enumerate(modal_btn_frames)
        ],
    )

    return outputs


def build_sprites_and_ground_items(manifest: dict, base_files: Path) -> Dict[Path, bytes]:
    outputs: Dict[Path, bytes] = {}
    fam_by_key = {f["key"]: f for f in manifest["fissure_families"]}

    # 1) 4 Surge HUD 32x32 PNG emblems + 4 Automap 32x32 PNG markers
    for fam in manifest["fissure_families"]:
        outputs[MOD_ROOT / fam["emblem"]["ui_png"]] = encode_png_deterministic(_render_emblem_png(fam, 32, automap=False))
        outputs[MOD_ROOT / fam["emblem"]["automap_png"]] = encode_png_deterministic(_render_emblem_png(fam, 32, automap=True))

    # 2) 25 items: .sprite + .lowend.sprite + ground .json (D2R engine paths + UI mirrors)
    im = manifest["icon_and_sprite_manifest"]
    ui_sprite_root = Path(im["sprite_root"])
    misc_sprite_root = Path(im["misc_sprite_root"])
    armor_sprite_root = Path(im["armor_sprite_root"])
    misc_ground_root = Path(im["ground_json_root"])
    armor_ground_root = Path(im["armor_ground_json_root"])

    for item in im["items"]:
        fam = fam_by_key[item["family"]]
        asset = item["asset"]
        hi_img = _render_item_icon(item, fam)
        lo_authored = _load_authored_item_icon(asset, hi_img.width // 2, hi_img.height // 2)
        lo_img = lo_authored if lo_authored is not None else hi_img.resize((hi_img.width // 2, hi_img.height // 2), Image.Resampling.LANCZOS)
        hi_bytes = encode_sprite_v31(hi_img)
        lo_bytes = encode_sprite_v31(lo_img)

        # UI sprite folder (used by craftingtablehd.json & plugin widgets)
        outputs[MOD_ROOT / ui_sprite_root / f"{asset}.sprite"] = hi_bytes
        outputs[MOD_ROOT / ui_sprite_root / f"{asset}.lowend.sprite"] = lo_bytes

        # Engine HD inventory & ground model folders (items.json / uniques.json)
        is_armor = item.get("hd_class") == "armor"
        eng_sprite_root = armor_sprite_root if is_armor else misc_sprite_root
        eng_ground_root = armor_ground_root if is_armor else misc_ground_root
        outputs[MOD_ROOT / eng_sprite_root / f"{asset}.sprite"] = hi_bytes
        outputs[MOD_ROOT / eng_sprite_root / f"{asset}.lowend.sprite"] = lo_bytes

        clone_spec = item["ground_clone"]
        if clone_spec.startswith("stock:"):
            clone_src = base_files / clone_spec[len("stock:"):]
        else:
            clone_src = MOD_ROOT / clone_spec
        if not clone_src.exists():
            raise FileNotFoundError(f"Missing ground model clone source: {clone_src}")
        ground_bytes = clone_src.read_bytes()
        outputs[MOD_ROOT / eng_ground_root / f"{asset}.json"] = ground_bytes
        # Keep misc/season2 mirror for armor uniques too so Sprint 2 references stay valid.
        if is_armor:
            outputs[MOD_ROOT / misc_ground_root / f"{asset}.json"] = ground_bytes

    # Offer-card icons for the crafts that do not roll affixes (the socket crafts).
    for kind in ("reroll", "add"):
        hi_img = render_socket_icon(kind)
        lo_img = hi_img.resize((hi_img.width // 2, hi_img.height // 2), Image.Resampling.LANCZOS)
        outputs[MOD_ROOT / ui_sprite_root / f"s2_icon_socket_{kind}.sprite"] = encode_sprite_v31(hi_img)
        outputs[MOD_ROOT / ui_sprite_root / f"s2_icon_socket_{kind}.lowend.sprite"] = encode_sprite_v31(lo_img)

    outputs.update(build_ui_frame_sprites(base_files))
    outputs.update(build_compass_textures())
    return outputs


def build_shared_hd_indexes(manifest: dict) -> Dict[Path, bytes]:
    """Idempotently wire Season 2 entries into data/hd/objects/objects.json, items.json, and uniques.json."""
    outputs: Dict[Path, bytes] = {}

    # 1) data/hd/objects/objects.json (strict 1:1 row order with objects.txt tail rows 590..602:
    #    590..593 original fissures, 594 town forge, 595..598 original cracks, 599..600 new fissures, 601..602 new cracks)
    obj_path = MOD_ROOT / "data/hd/objects/objects.json"
    obj_data = json.loads(obj_path.read_text(encoding="utf-8-sig"))
    orig_fams = manifest["fissure_families"][:4]
    extra_fams = manifest["fissure_families"][4:]
    s2_obj_keys = [
        *[f["world_object"]["hd_object_key"] for f in orig_fams],
        manifest["town_horadric_forge"]["hd_object_key"],
        *[f["world_object"]["crack_object_key"] for f in orig_fams],
        *[f["world_object"]["hd_object_key"] for f in extra_fams],
        *[f["world_object"]["crack_object_key"] for f in extra_fams],
    ]
    for k in s2_obj_keys:
        obj_data.pop(k, None)
    for k in s2_obj_keys:
        obj_data[k] = {"asset_path": "season2"}
    obj_lines = [f'  "{k}":   {{ "asset_path": "{v["asset_path"]}" }}' for k, v in obj_data.items()]
    outputs[obj_path] = ("{\n" + ",\n".join(obj_lines) + "\n}\n").encode("utf-8")

    # 2) data/hd/items/items.json (16 Season 2 misc item codes, compact one-line format matching presentation.py)
    items_path = MOD_ROOT / "data/hd/items/items.json"
    items_list = json.loads(items_path.read_text(encoding="utf-8-sig"))
    misc_items = [it for it in manifest["icon_and_sprite_manifest"]["items"] if not it.get("unique_slug")]
    s2_codes = {it["code"] for it in misc_items}
    items_list = [e for e in items_list if not s2_codes.intersection(e)]
    for it in misc_items:
        items_list.append({it["code"]: {"asset": f'season2/{it["asset"]}'}})
    item_lines = [
        "  " + json.dumps(e, separators=(", ", ": ")).replace("{", "{ ").replace("}", " }")
        for e in items_list
    ]
    outputs[items_path] = ("[\n" + ",\n".join(item_lines) + "\n]\n").encode("utf-8")

    # 3) data/hd/items/uniques.json (8 Season 2 boss unique slugs)
    uniques_path = MOD_ROOT / "data/hd/items/uniques.json"
    uniques_list = json.loads(uniques_path.read_text(encoding="utf-8-sig"))
    unique_items = [it for it in manifest["icon_and_sprite_manifest"]["items"] if it.get("unique_slug")]
    s2_slugs = {it["unique_slug"] for it in unique_items}
    uniques_list = [e for e in uniques_list if not s2_slugs.intersection(e)]
    for it in unique_items:
        folder = "uniquearmor" if it.get("hd_class") == "armor" else "season2"
        asset_ref = f'{folder}/{it["asset"]}'
        uniques_list.append({it["unique_slug"]: {"normal": asset_ref, "uber": asset_ref, "ultra": asset_ref}})
    outputs[uniques_path] = (json.dumps(uniques_list, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    return outputs


# ---------------------------------------------------------------------------
# 4. Auto-Generated C++20 Visual & UI Contract Header
# ---------------------------------------------------------------------------

def build_cpp_contract_header(manifest: dict) -> bytes:
    rules = manifest["locked_rules"]
    stats = rules["reserved_itemstatcost_ids"]
    vc = rules["volatile_core_outcomes"]
    arenas = manifest["pinnacle_arenas"]["arenas"]
    fams = manifest["fissure_families"]
    hud = manifest["surge_hud"]

    def rgba_lit(arr: List[int]) -> str:
        return f"{{ {arr[0]:3d}u, {arr[1]:3d}u, {arr[2]:3d}u, {arr[3]:3d}u }}"

    arena_lines = []
    fam_enum_map = {"blood": "Blood", "iron": "Iron", "storm": "Storm", "quicksilver": "Quicksilver", "coven": "Coven", "aether": "Aether"}
    for a in arenas:
        anchors = a["fissure_anchors_subtile"]
        padded = [(x["x"], x["y"]) for x in anchors] + [(0, 0)] * (4 - len(anchors))
        anc_str = ", ".join(f"{{{x:3d}, {y:3d}}}" for x, y in padded)
        arena_lines.append(
            f"    {{ FissureType::{fam_enum_map[a['fissure_family']]:11s}, {a['level_id']}u, {a['lvlprest_def']}u, "
            f"{a['automap_layer']:2d}u, {a['act5_offset']['x']}, {a['act5_offset']['y']}, "
            f"{a['size_tiles'][0]}u, {a['size_tiles'][1]}u, "
            f"{{{a['return_warp_subtile'][0]:3d}, {a['return_warp_subtile'][1]:3d}}}, "
            f"{{{a['boss_spawn_subtile'][0]:2d}, {a['boss_spawn_subtile'][1]:2d}}}, "
            f"{len(anchors)}u, {{ {anc_str} }} }},"
        )

    lines = [
        "#pragma once",
        "// AUTO-GENERATED by scripts/season2/build_s2_assets.py from season2_visuals.json.",
        "// Do NOT hand-edit; edit season2_visuals.json and re-run build_s2_assets.py.",
        "",
        "#include <array>",
        "#include <cstddef>",
        "#include <cstdint>",
        "#include <string_view>",
        "",
        "namespace reimagined::season2::ui {",
        "",
        f'inline constexpr const char* kCraftingTablePanelName   = "{manifest["crafting_table_ui"]["panel_name"]}";',
        f'inline constexpr const char* kCraftingTableLayoutKbm   = "{manifest["crafting_table_ui"]["kbm_layout"]["vfs_path"]}";',
        f'inline constexpr const char* kCraftingTableLayoutCtrl  = "{manifest["crafting_table_ui"]["controller_layout"]["vfs_path"]}";',
        f'inline constexpr const char* kSurgeHudOverlayId        = "{hud["overlay_id"]}";',
        'inline constexpr const char* kCompassBezelVfsPath      = "data/hd/global/ui/season2/ui/compass_bezel.png";',
        f'inline constexpr std::array<const char*, {len(fams)}> kCompassCrestVfsPaths = {{',
        *[f'    "data/hd/global/ui/season2/ui/compass_crest_{f["key"]}.png",' for f in fams],
        '};',
        'inline constexpr const char* kCompassReadyCrestVfsPath = "data/hd/global/ui/season2/ui/compass_crest_ready.png";',
        'inline constexpr const char* kAutomapTownForgeVfsPath  = "data/hd/global/ui/season2/ui/automap_town_forge.png";',
        f'inline constexpr const char* kUiMessageTarget          = "{manifest["crafting_table_ui"]["message_channel"]}";',
        f'inline constexpr const char* kQuickItemizeLabel        = "{rules["quick_itemize_label"]}";',
        "",
        "inline constexpr std::uint32_t kOfferCardCount         = 3u;",
        "inline constexpr std::uint32_t kMaxAffixPickerOptions  = 6u;",
        "inline constexpr std::uint32_t kMaxGraftCandidates     = 5u;",
        f"inline constexpr std::uint32_t kDestructiveHoldMs      = {rules['destructive_hold_confirm_ms']}u;",
        "",
        "enum class FissureType : std::uint8_t {",
        "    Blood       = 0u,",
        "    Iron        = 1u,",
        "    Storm       = 2u,",
        "    Quicksilver = 3u,",
        "    Coven       = 4u,",
        "    Aether      = 5u,",
        "    Count       = 6u,",
        "};",
        "",
        "enum class FissureObjectMode : std::uint8_t {",
        "    Idle       = 0u,",
        "    Surging    = 1u,",
        "    TableReady = 2u,",
        "};",
        "",
        "enum class OfferRarity : std::uint8_t {",
        "    Common   = 0u,",
        "    Uncommon = 1u,",
        "    Rare     = 2u,",
        "    VeryRare = 3u,",
        "    GigaRare = 4u,",
        "    BossOnly = 5u,",
        "};",
        "",
        "enum class TableMode : std::uint8_t {",
        "    FissureTable      = 0u,",
        "    TownHoradricForge = 1u,",
        "};",
        "",
        "enum class SubviewMode : std::uint8_t {",
        "    OffersList   = 0u,",
        "    GraftPreview = 1u,",
        "    AffixPicker  = 2u,",
        "};",
        "",
        "// Destructive crafts requiring 0.6s Hold-to-Forge confirmation (Player UX M1):",
        "inline constexpr std::uint32_t kHoldFlagVolatileCore    = 1u << 0;",
        "inline constexpr std::uint32_t kHoldFlagGraft           = 1u << 1;",
        "inline constexpr std::uint32_t kHoldFlagUpgradeTierSeal = 1u << 2;",
        "",
        "// Base misc item FourCC codes (D6)",
        f"inline constexpr std::array<std::string_view, {len(fams)}> kItemizedCraftCodes = {{",
        *[f'    "{rules["itemized_craft_base_codes"][f["key"]]}",' for f in fams],
        "};",
        f'inline constexpr std::string_view kVolatileCoreCode = "{rules["itemized_craft_base_codes"]["volatile_core"]}";',
        f'inline constexpr std::string_view kFocusedCoreCode  = "{rules["itemized_craft_base_codes"]["focused_core"]}";',
        "",
        "// Finalized itemstatcost IDs (Dev sync 446..452) & corruption gate (T2)",
        f"inline constexpr std::uint16_t kStatIdCraftFlags       = {stats['s2_craft_flags']}u;",
        f"inline constexpr std::uint16_t kStatIdSurgedStat       = {stats['s2_surged_stat']}u;",
        f"inline constexpr std::uint16_t kStatIdSurgedLayered    = {stats['s2_surged_layered']}u;",
        f"inline constexpr std::uint16_t kStatIdGraftedProp      = {stats['s2_grafted_prop']}u;",
        f"inline constexpr std::uint16_t kStatIdCraftToken       = {stats['s2_craft_token']}u;",
        f"inline constexpr std::uint16_t kStatIdCraftTokenParam  = {stats['s2_craft_token_param']}u;",
        f"inline constexpr std::uint16_t kStatIdPinnacleCharm    = {stats['s2_pinnacle_charm']}u;",
        f"inline constexpr std::uint16_t kStatIdCorrupted        = {rules['volatile_core_corruption_gate']['stat_corrupted_id']}u;",
        f"inline constexpr std::uint16_t kStatIdCorruptState     = {rules['volatile_core_corruption_gate']['stat_corrupt_resolved_id']}u;",
        "",
        "// Volatile Core 3-Outcome Contract (D3)",
        "enum class VolatileCoreOutcome : std::uint8_t {",
        "    GreatSurge = 0u,",
        "    Surge      = 1u,",
        "    Ruin       = 2u,",
        "    Count      = 3u,",
        "};",
        "",
        "struct VolatileCoreOddsEntry {",
        "    VolatileCoreOutcome outcome;",
        "    std::uint16_t       basis_points;",
        "    const char*         short_label;",
        "    std::uint8_t        r, g, b, a;",
        "};",
        "",
        "inline constexpr std::array<VolatileCoreOddsEntry, 3> kVolatileCoreOdds = {{",
        f'    {{ VolatileCoreOutcome::GreatSurge, {vc[0]["basis_points"]}u, "{vc[0]["short_label"]}", {vc[0]["color_rgba"][0]}u, {vc[0]["color_rgba"][1]}u, {vc[0]["color_rgba"][2]}u, {vc[0]["color_rgba"][3]}u }},',
        f'    {{ VolatileCoreOutcome::Surge,      {vc[1]["basis_points"]}u, "{vc[1]["short_label"]}", {vc[1]["color_rgba"][0]}u, {vc[1]["color_rgba"][1]}u, {vc[1]["color_rgba"][2]}u, {vc[1]["color_rgba"][3]}u }},',
        f'    {{ VolatileCoreOutcome::Ruin,       {vc[2]["basis_points"]}u, "{vc[2]["short_label"]}", {vc[2]["color_rgba"][0]}u, {vc[2]["color_rgba"][1]}u, {vc[2]["color_rgba"][2]}u, {vc[2]["color_rgba"][3]}u }},',
        "}};",
        "static_assert(kVolatileCoreOdds[0].basis_points + kVolatileCoreOdds[1].basis_points + kVolatileCoreOdds[2].basis_points == 10000u);",
        "",
        "enum class CraftUiCommand : std::uint8_t {",
        "    None = 0u,",
        "    Close, ClickTargetSlot, ClickSacrificeSlot, ClickForgeTokenSlot,",
        "    SelectOffer0, SelectOffer1, SelectOffer2,",
        "    ApplyOffer0, ApplyOffer1, ApplyOffer2,",
        "    ItemizeOffer0, ItemizeOffer1, ItemizeOffer2,",
        "    PickGraftProp0, PickGraftProp1, PickGraftProp2, PickGraftProp3, PickGraftProp4,",
        "    PickAffix0, PickAffix1, PickAffix2, PickAffix3, PickAffix4, PickAffix5,",
        "    ConfirmAffixPick, AffixPickerBack,",
        "    CtrlStageHovered, CtrlStageSacrifice, CtrlApplyFocused, CtrlItemizeFocused, CtrlBackOrClose,",
        "};",
        "",
        "struct CommandBinding {",
        "    CraftUiCommand   opcode;",
        "    std::string_view command_name;",
        "};",
        "",
        "inline constexpr std::array<CommandBinding, 31> kCommandBindings = {{",
        '    { CraftUiCommand::Close,               "Close"               },',
        '    { CraftUiCommand::ClickTargetSlot,     "ClickTargetSlot"     },',
        '    { CraftUiCommand::ClickSacrificeSlot,  "ClickSacrificeSlot"  },',
        '    { CraftUiCommand::ClickForgeTokenSlot, "ClickForgeTokenSlot" },',
        '    { CraftUiCommand::SelectOffer0,        "SelectOffer0"        },',
        '    { CraftUiCommand::SelectOffer1,        "SelectOffer1"        },',
        '    { CraftUiCommand::SelectOffer2,        "SelectOffer2"        },',
        '    { CraftUiCommand::ApplyOffer0,         "ApplyOffer0"         },',
        '    { CraftUiCommand::ApplyOffer1,         "ApplyOffer1"         },',
        '    { CraftUiCommand::ApplyOffer2,         "ApplyOffer2"         },',
        '    { CraftUiCommand::ItemizeOffer0,       "ItemizeOffer0"       },',
        '    { CraftUiCommand::ItemizeOffer1,       "ItemizeOffer1"       },',
        '    { CraftUiCommand::ItemizeOffer2,       "ItemizeOffer2"       },',
        '    { CraftUiCommand::PickGraftProp0,      "PickGraftProp0"      },',
        '    { CraftUiCommand::PickGraftProp1,      "PickGraftProp1"      },',
        '    { CraftUiCommand::PickGraftProp2,      "PickGraftProp2"      },',
        '    { CraftUiCommand::PickGraftProp3,      "PickGraftProp3"      },',
        '    { CraftUiCommand::PickGraftProp4,      "PickGraftProp4"      },',
        '    { CraftUiCommand::PickAffix0,          "PickAffix0"          },',
        '    { CraftUiCommand::PickAffix1,          "PickAffix1"          },',
        '    { CraftUiCommand::PickAffix2,          "PickAffix2"          },',
        '    { CraftUiCommand::PickAffix3,          "PickAffix3"          },',
        '    { CraftUiCommand::PickAffix4,          "PickAffix4"          },',
        '    { CraftUiCommand::PickAffix5,          "PickAffix5"          },',
        '    { CraftUiCommand::ConfirmAffixPick,    "ConfirmAffixPick"    },',
        '    { CraftUiCommand::AffixPickerBack,     "AffixPickerBack"     },',
        '    { CraftUiCommand::CtrlStageHovered,    "CtrlStageHovered"    },',
        '    { CraftUiCommand::CtrlStageSacrifice,  "CtrlStageSacrifice"  },',
        '    { CraftUiCommand::CtrlApplyFocused,    "CtrlApplyFocused"    },',
        '    { CraftUiCommand::CtrlItemizeFocused,  "CtrlItemizeFocused"  },',
        '    { CraftUiCommand::CtrlBackOrClose,     "CtrlBackOrClose"     },',
        "}};",
        "",
        "[[nodiscard]] constexpr CraftUiCommand ParseUiCommand(std::string_view cmd) noexcept {",
        '    constexpr std::string_view kPanelTogglePrefix = "PanelManager:TogglePanel:season2-crafting/";',
        '    constexpr std::string_view kPanelCloseMsg     = "PanelManager:ClosePanel:season2-crafting/CraftingTable";',
        '    constexpr std::string_view kLegacyPrefix      = "S2Craft:";',
        "    if (cmd == kPanelCloseMsg) return CraftUiCommand::Close;",
        "    if (cmd.size() > kPanelTogglePrefix.size() && cmd.substr(0, kPanelTogglePrefix.size()) == kPanelTogglePrefix) {",
        "        cmd = cmd.substr(kPanelTogglePrefix.size());",
        "    } else if (cmd.size() > kLegacyPrefix.size() && cmd.substr(0, kLegacyPrefix.size()) == kLegacyPrefix) {",
        "        cmd = cmd.substr(kLegacyPrefix.size());",
        "    }",
        "    for (const auto& entry : kCommandBindings) {",
        "        if (entry.command_name == cmd) return entry.opcode;",
        "    }",
        "    return CraftUiCommand::None;",
        "}",
        "",
        f"inline constexpr std::array<std::uint16_t, {len(fams)}> kCrackObjectIds = {{",
        *[f"    {f['world_object']['crack_object_id']}u, // {f['world_object']['crack_object_key']}" for f in fams],
        "};",
        "",
        "namespace widgets {",
        'inline constexpr const char* kHeaderEmblem          = "HeaderEmblem";',
        f"inline constexpr std::array<const char*, {len(fams)}> kHeaderEmblemByFamily = {{",
        "    " + ", ".join(f'"HeaderEmblem{fam_enum_map[f["key"]]}"' for f in fams) + ",",
        "};",
        'inline constexpr const char* kHeaderTitle           = "HeaderTitle";',
        'inline constexpr const char* kFavouredPill          = "FavouredPill";',
        'inline constexpr const char* kCloseBtn              = "CloseBtn";',
        'inline constexpr const char* kSingleTargetGroup     = "SingleTargetGroup";',
        'inline constexpr const char* kTargetItemDropCatcher = "SingleTargetGroup/TargetItemDropCatcher";',
        'inline constexpr const char* kTargetItemSprite      = "SingleTargetGroup/TargetItemSprite";',
        'inline constexpr const char* kTargetItemTitle       = "SingleTargetGroup/TargetItemTitle";',
        'inline constexpr const char* kTargetItemStatus      = "SingleTargetGroup/TargetItemStatus";',
        'inline constexpr const char* kTargetItemEligibility = "SingleTargetGroup/TargetItemEligibility";',
        'inline constexpr const char* kTargetItemHint        = "SingleTargetGroup/TargetItemHint";',
        'inline constexpr const char* kForgeGridHolder       = "ForgeGridHolder";',
        'inline constexpr const char* kForgeGrid             = "ForgeGridHolder/ForgeGrid";',
        'inline constexpr const char* kSacrificeGridHolder   = "SacrificeGridHolder";',
        'inline constexpr const char* kSacrificeGrid         = "SacrificeGridHolder/SacrificeGrid";',
        'inline constexpr const char* kGraftPreviewGroup     = "GraftPreviewGroup";',
        'inline constexpr const char* kGraftRareSlot         = "GraftPreviewGroup/GraftRareSlot";',
        'inline constexpr const char* kGraftRareSprite       = "GraftPreviewGroup/GraftRareSprite";',
        'inline constexpr const char* kGraftUniqueSlot       = "GraftPreviewGroup/GraftUniqueSlot";',
        'inline constexpr const char* kGraftUniqueSprite     = "GraftPreviewGroup/GraftUniqueSprite";',
        'inline constexpr const char* kGraftPreviewHeader    = "GraftPreviewGroup/GraftPreviewHeader";',
        'inline constexpr const char* kGraftWarningLine      = "GraftPreviewGroup/GraftWarningLine";',
        "inline constexpr std::array<const char*, kMaxGraftCandidates> kGraftCandidateBtn = {",
        '    "GraftPreviewGroup/GraftCandidateBtn0", "GraftPreviewGroup/GraftCandidateBtn1",',
        '    "GraftPreviewGroup/GraftCandidateBtn2", "GraftPreviewGroup/GraftCandidateBtn3",',
        '    "GraftPreviewGroup/GraftCandidateBtn4",',
        "};",
        'inline constexpr const char* kOffersHeader          = "OffersHeader";',
        'inline constexpr const char* kOffersListGroup       = "OffersListGroup";',
        "inline constexpr std::array<const char*, kOfferCardCount> kOfferSelectHit = {",
        '    "OffersListGroup/OfferCard0/OfferSelectHit0",',
        '    "OffersListGroup/OfferCard1/OfferSelectHit1",',
        '    "OffersListGroup/OfferCard2/OfferSelectHit2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kOfferIcon = {",
        '    "OffersListGroup/OfferCard0/OfferIcon0",',
        '    "OffersListGroup/OfferCard1/OfferIcon1",',
        '    "OffersListGroup/OfferCard2/OfferIcon2",',
        "};",
        f"inline constexpr std::array<std::array<const char*, {len(fams)}>, kOfferCardCount> kOfferEmblemByFamily = {{{{",
        *[
            "    { " + ", ".join(f'"OffersListGroup/OfferCard{i}/Offer{i}Emblem{fam_enum_map[f["key"]]}"' for f in fams) + " },"
            for i in range(3)
        ],
        "}};",
        "inline constexpr std::array<const char*, kOfferCardCount> kOfferUses = {",
        '    "OffersListGroup/OfferCard0/OfferUses0",',
        '    "OffersListGroup/OfferCard1/OfferUses1",',
        '    "OffersListGroup/OfferCard2/OfferUses2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kOfferTitle = {",
        '    "OffersListGroup/OfferCard0/OfferTitle0",',
        '    "OffersListGroup/OfferCard1/OfferTitle1",',
        '    "OffersListGroup/OfferCard2/OfferTitle2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kOfferRarityBadge = {",
        '    "OffersListGroup/OfferCard0/OfferRarityBadge0",',
        '    "OffersListGroup/OfferCard1/OfferRarityBadge1",',
        '    "OffersListGroup/OfferCard2/OfferRarityBadge2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kOfferDesc = {",
        '    "OffersListGroup/OfferCard0/OfferDesc0",',
        '    "OffersListGroup/OfferCard1/OfferDesc1",',
        '    "OffersListGroup/OfferCard2/OfferDesc2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kOfferFamilyTag = {",
        '    "OffersListGroup/OfferCard0/OfferFamilyTag0",',
        '    "OffersListGroup/OfferCard1/OfferFamilyTag1",',
        '    "OffersListGroup/OfferCard2/OfferFamilyTag2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kVolatileOddsStrip = {",
        '    "OffersListGroup/OfferCard0/VolatileOddsStrip0",',
        '    "OffersListGroup/OfferCard1/VolatileOddsStrip1",',
        '    "OffersListGroup/OfferCard2/VolatileOddsStrip2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kVolatileOddsText = {",
        '    "OffersListGroup/OfferCard0/VolatileOddsText0",',
        '    "OffersListGroup/OfferCard1/VolatileOddsText1",',
        '    "OffersListGroup/OfferCard2/VolatileOddsText2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kApplyBtn = {",
        '    "OffersListGroup/OfferCard0/ApplyBtn0",',
        '    "OffersListGroup/OfferCard1/ApplyBtn1",',
        '    "OffersListGroup/OfferCard2/ApplyBtn2",',
        "};",
        "inline constexpr std::array<const char*, kOfferCardCount> kItemizeBtn = {",
        '    "OffersListGroup/OfferCard0/ItemizeBtn0",',
        '    "OffersListGroup/OfferCard1/ItemizeBtn1",',
        '    "OffersListGroup/OfferCard2/ItemizeBtn2",',
        "};",
        'inline constexpr const char* kAffixPickerGroup      = "AffixPickerGroup";',
        'inline constexpr const char* kAffixPickerTitle      = "AffixPickerGroup/AffixPickerTitle";',
        'inline constexpr const char* kAffixPickerBackBtn    = "AffixPickerGroup/AffixPickerBackBtn";',
        'inline constexpr const char* kAffixPickerConfirmBtn = "AffixPickerGroup/AffixPickerConfirmBtn";',
        "inline constexpr std::array<const char*, kMaxAffixPickerOptions> kAffixOptionBtn = {",
        '    "AffixPickerGroup/AffixOptionBtn0", "AffixPickerGroup/AffixOptionBtn1",',
        '    "AffixPickerGroup/AffixOptionBtn2", "AffixPickerGroup/AffixOptionBtn3",',
        '    "AffixPickerGroup/AffixOptionBtn4", "AffixPickerGroup/AffixOptionBtn5",',
        "};",
        'inline constexpr const char* kFooterStatusText      = "FooterStatusText";',
        'inline constexpr const char* kForgeTokenSlotBtn     = "ForgeTokenSlotBtn";',
        "} // namespace widgets",
        "",
        "struct Rgba8 { std::uint8_t r, g, b, a; };",
        "struct RectI { std::int32_t x, y, width, height; };",
        "",
        f"inline constexpr std::array<Rgba8, {len(fams)}> kFissurePrimaryColor = {{{{",
        *[f"    {rgba_lit(f['palette']['primary_rgba'])}, // {f['display_name']}" for f in fams],
        "}};",
        "",
        f"inline constexpr std::array<Rgba8, {len(fams)}> kFissureSecondaryColor = {{{{",
        *[f"    {rgba_lit(f['palette']['secondary_rgba'])}, // {f['display_name']}" for f in fams],
        "}};",
        "",
        f"inline constexpr RectI kSurgeHudNormalRect      = {{ {hud['layouts']['normal']['rect']['x']}, {hud['layouts']['normal']['rect']['y']}, {hud['layouts']['normal']['rect']['width']}, {hud['layouts']['normal']['rect']['height']} }};",
        f"inline constexpr RectI kSurgeHudShiftedRect     = {{ {hud['layouts']['eventguide_shifted']['rect']['x']}, {hud['layouts']['eventguide_shifted']['rect']['y']}, {hud['layouts']['eventguide_shifted']['rect']['width']}, {hud['layouts']['eventguide_shifted']['rect']['height']} }};",
        f"inline constexpr RectI kSurgeHudBossCompactRect = {{ {hud['layouts']['boss_compact_pill']['rect']['x']}, {hud['layouts']['boss_compact_pill']['rect']['y']}, {hud['layouts']['boss_compact_pill']['rect']['width']}, {hud['layouts']['boss_compact_pill']['rect']['height']} }};",
        "",
        "namespace tooltip {",
        'inline constexpr const char* kColorWhite    = "\\xEE\\x81\\xBE" "0";',
        'inline constexpr const char* kColorRed      = "\\xEE\\x81\\xBE" "1";',
        'inline constexpr const char* kColorGreen    = "\\xEE\\x81\\xBE" "2";',
        'inline constexpr const char* kColorProperty = "\\xEE\\x81\\xBE" "3";',
        'inline constexpr const char* kColorGold     = "\\xEE\\x81\\xBE" "4";',
        'inline constexpr const char* kColorGray     = "\\xEE\\x81\\xBE" "5";',
        'inline constexpr const char* kColorOrange   = "\\xEE\\x81\\xBE" "8";',
        'inline constexpr const char* kColorYellow   = "\\xEE\\x81\\xBE" "9";',
        'inline constexpr const char* kColorPurple   = "\\xEE\\x81\\xBE" ";";',
        'inline constexpr const char* kPrefixSurged  = "\\xEE\\x81\\xBE" "4[Surged] \\xEE\\x81\\xBE" "3";',
        'inline constexpr const char* kPrefixGrafted = "\\xEE\\x81\\xBE" "8[Grafted] \\xEE\\x81\\xBE" "3";',
        'inline constexpr const char* kFooterSealed           = "\\xEE\\x81\\xBE" "5Sealed (No Tier Upgrade / Lowest-Tier Removal)";',
        'inline constexpr const char* kFooterGraftedOneOfOne  = "\\xEE\\x81\\xBE" "8Grafted (1/1)";',
        'inline constexpr const char* kFooterCoreSurged       = "\\xEE\\x81\\xBE" "4Volatile Core: Surged (Locked)";',
        'inline constexpr const char* kFooterPinnacleCharmCap = "\\xEE\\x81\\xBE" "9Pinnacle Charm (Limit 1 Equipped)";',
        'inline constexpr const char* kVolatileCoreTooltipBlock =',
        '    "\\xEE\\x81\\xBE" "4" "10% Great Surge (+2 affixes above max)\\n"',
        '    "\\xEE\\x81\\xBE" "2" "65% Surge (+1 affix above max)\\n"',
        '    "\\xEE\\x81\\xBE" "1" "25% RUIN (Destroys Item)\\n"',
        '    "\\xEE\\x81\\xBE" "1" "Corrupted items only • Single use";',
        "} // namespace tooltip",
        "",
        "struct SubtilePos { std::int32_t x; std::int32_t y; };",
        "struct PinnacleArenaContract {",
        "    FissureType   family;",
        "    std::uint16_t level_id;",
        "    std::uint16_t lvlprest_def;",
        "    std::uint8_t  automap_layer;",
        "    std::int32_t  offset_x;",
        "    std::int32_t  offset_y;",
        "    std::uint8_t  size_x;",
        "    std::uint8_t  size_y;",
        "    SubtilePos    return_warp;",
        "    SubtilePos    boss_spawn;",
        "    std::uint8_t  fissure_anchor_count;",
        "    SubtilePos    fissure_anchors[4];",
        "};",
        "",
        "inline constexpr std::array<PinnacleArenaContract, 4> kPinnacleArenas = {{",
        *arena_lines,
        "}};",
        "",
        "// World-space Hellrift earth-crack tendril offsets (inheritOnlyPosition=true, 1 subtile = 2.0 HD units)",
        "struct HellriftTendrilSpec {",
        "    std::uint8_t id;",
        "    float        angle_deg;",
        "    float        radius_hd;",
        "    float        tip_hd_x;",
        "    float        tip_hd_z;",
        "    float        tip_subtile_dx;",
        "    float        tip_subtile_dy;",
        "};",
        "",
        "inline constexpr std::array<HellriftTendrilSpec, 5> kHellriftTendrils = {{",
        *[
            f"    {{ {t['id']}u, {float(t['angle_deg']):5.1f}f, {float(t['radius_hd']):.1f}f, "
            f"{float(t['tip_hd'][0]):6.2f}f, {float(t['tip_hd'][1]):6.2f}f, "
            f"{float(t['tip_subtile'][0]):6.2f}f, {float(t['tip_subtile'][1]):6.2f}f }},"
            for t in manifest["hellrift_geometry"]["tendrils"]
        ],
        "}};",
        "",
        "} // namespace reimagined::season2::ui",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def generate_all(manifest: dict, base_files: Path) -> Dict[Path, bytes]:
    outputs: Dict[Path, bytes] = {}

    kbm_path = MOD_ROOT / manifest["crafting_table_ui"]["kbm_layout"]["vfs_path"]
    ctrl_cfg = manifest["crafting_table_ui"]["controller_layout"]
    ctrl_bytes = (json.dumps(build_controller_layout(manifest), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    outputs[kbm_path] = (json.dumps(build_kbm_layout(manifest), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    outputs[MOD_ROOT / ctrl_cfg["vfs_path"]] = ctrl_bytes
    if ctrl_cfg.get("mirror_vfs_path"):
        outputs[MOD_ROOT / ctrl_cfg["mirror_vfs_path"]] = ctrl_bytes

    outputs.update(build_world_objects_and_vfx(manifest, base_files))
    outputs.update(build_sprites_and_ground_items(manifest, base_files))
    outputs.update(build_shared_hd_indexes(manifest))
    outputs[SCRIPT_DIR / "s2_visual_contract.gen.h"] = build_cpp_contract_header(manifest)
    return outputs


def _prune_empty_dirs(root: Path) -> None:
    if not root.exists():
        return
    for d in sorted((p for p in root.rglob("*") if p.is_dir()), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    if root.exists() and not any(root.iterdir()):
        root.rmdir()


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="Verify all generated files match without writing.")
    ap.add_argument("--base-files", type=Path, default=DEFAULT_BASE_FILES, help="Path to extracted D2R base-files/data/data.")
    args = ap.parse_args(argv)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8-sig"))
    expected = generate_all(manifest, args.base_files)

    managed_roots = (
        MOD_ROOT / "data/hd/objects/season2/vfx",
        MOD_ROOT / "data/hd/vfx/particles/season2",
        MOD_ROOT / "data/hd/vfx/textures/season2",
        MOD_ROOT / "data/hd/global/ui/season2/ui",
        MOD_ROOT / "data/global/ui/layouts/season2",
        MOD_ROOT / "data/global/ui/layouts/controller/season2",
        MOD_ROOT / "data/global/ui/layouts/season2-crafting",
        MOD_ROOT / "data/global/ui/layouts/controller/season2-crafting",
    )
    def _is_boss_vfx_owned(p: Path) -> bool:
        return p.name.startswith("boss_") and p.parent.name == "season2"

    if args.check:
        mismatches = []
        for path, data in sorted(expected.items()):
            if not path.exists():
                mismatches.append(f"MISSING: {path.relative_to(MOD_ROOT)}")
            elif path.read_bytes() != data:
                mismatches.append(f"DRIFT:   {path.relative_to(MOD_ROOT)}")
        for root in managed_roots:
            if root.exists():
                for existing in sorted(root.rglob("*")):
                    if existing.is_file() and existing not in expected and not _is_boss_vfx_owned(existing):
                        mismatches.append(f"STALE:   {existing.relative_to(MOD_ROOT)}")
        if mismatches:
            for m in mismatches:
                print(m, file=sys.stderr)
            print(f"Check FAILED: {len(mismatches)} file(s) out of sync.", file=sys.stderr)
            return 1
        print(f"Check PASSED: {len(expected)} generated files verified byte-for-byte.")
        return 0

    for path, data in sorted(expected.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for root in managed_roots:
        if root.exists():
            for existing in sorted(root.rglob("*")):
                if existing.is_file() and existing not in expected and not _is_boss_vfx_owned(existing):
                    existing.unlink()
            _prune_empty_dirs(root)
    print(f"Generated {len(expected)} Season 2 visual/UI/VFX/contract files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
