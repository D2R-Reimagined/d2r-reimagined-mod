"""Offline verification suite for Season 2 M2 visual asset pipeline & UI layouts."""
from __future__ import annotations

import json
import re
import struct
import unittest
from collections import deque
from pathlib import Path
from typing import Dict, List, Set, Tuple

from PIL import Image

import build_s2_arenas as arena_builder
import build_s2_assets as builder

MOD_ROOT = builder.MOD_ROOT
ALLOWED_PREFIXES = (
    "scripts/season2/",
    "data/global/ui/layouts/season2-crafting/",
    "data/global/ui/layouts/controller/season2-crafting/",
    "data/hd/objects/season2/",
    "data/hd/objects/objects.json",
    "data/hd/vfx/particles/season2/",
    "data/hd/vfx/textures/season2/",
    "data/hd/global/ui/season2/",
    "data/hd/global/ui/items/misc/season2/",
    "data/hd/global/ui/items/armor/uniquearmor/",
    "data/hd/items/misc/season2/",
    "data/hd/items/armor/uniquearmor/",
    "data/hd/items/items.json",
    "data/hd/items/uniques.json",
)

# Intentional mutually-exclusive or full-frame backdrop pairs allowed to share space.
INTENTIONAL_OVERLAP_GROUPS = [
    {"ClickCatcher", "Background"},
    {"SingleTargetGroup", "GraftPreviewGroup", "ForgeGridHolder", "SacrificeGridHolder"},
    {"OffersListGroup", "AffixPickerGroup"},
    {"TargetSlotBacking", "TargetItemDropCatcher", "TargetItemSprite"},
    {"GraftRareBacking", "GraftRareSlot", "GraftRareSprite"},
    {"GraftUniqueBacking", "GraftUniqueSlot", "GraftUniqueSprite"},
]


def _rects_overlap(a: dict, b: dict) -> bool:
    ax0, ay0 = a["x"], a["y"]
    ax1, ay1 = ax0 + a["width"], ay0 + a["height"]
    bx0, by0 = b["x"], b["y"]
    bx1, by1 = bx0 + b["width"], by0 + b["height"]
    return ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0


def _collect_paths(node: dict, prefix: str = "") -> Set[str]:
    paths: Set[str] = set()
    for ch in node.get("children", []):
        name = ch["name"]
        full = f"{prefix}/{name}" if prefix else name
        paths.add(full)
        paths.update(_collect_paths(ch, full))
    return paths


def _collect_widgets_by_name(node: dict) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for ch in node.get("children", []):
        out[ch["name"]] = ch
        out.update(_collect_widgets_by_name(ch))
    return out


def _is_intentional_overlap(n1: str, n2: str) -> bool:
    if n1 in ("ClickCatcher", "Background") or n2 in ("ClickCatcher", "Background"):
        return True
    if n1.startswith(("OfferCardBg", "OfferSelectHit")) or n2.startswith(("OfferCardBg", "OfferSelectHit")):
        return True
    # Stacked 4-affinity emblem ImageWidgets (only 1 visible at runtime).
    if n1.startswith("HeaderEmblem") and n2.startswith("HeaderEmblem"):
        return True
    if (n1.startswith("OfferIcon") or "Emblem" in n1) and (n2.startswith("OfferIcon") or "Emblem" in n2):
        return True
    # OfferFamilyTag/OfferUses and VolatileOddsStrip/Text are mutually exclusive (safe vs Volatile Core).
    if (n1.startswith(("OfferFamilyTag", "OfferUses")) and n2.startswith("VolatileOdds")) or (
        n2.startswith(("OfferFamilyTag", "OfferUses")) and n1.startswith("VolatileOdds")
    ):
        return True
    # Passive slot frames sit under the slot buttons (which are hidden when real grids are bound).
    if n1 in ("TargetSlotFrame", "GraftRareFrame", "GraftUniqueFrame") or n2 in (
        "TargetSlotFrame", "GraftRareFrame", "GraftUniqueFrame"
    ):
        return True
    for grp in INTENTIONAL_OVERLAP_GROUPS:
        if n1 in grp and n2 in grp:
            return True
    return False


class Season2AssetsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(builder.MANIFEST_PATH.read_text(encoding="utf-8-sig"))
        cls.generated = builder.generate_all(cls.manifest, builder.DEFAULT_BASE_FILES)

    def test_strict_ownership_boundaries(self) -> None:
        for path in self.generated:
            rel = path.relative_to(MOD_ROOT).as_posix()
            self.assertTrue(
                any(rel.startswith(p) for p in ALLOWED_PREFIXES),
                f"Generated file outside ownership boundary: {rel}",
            )

    def test_manifest_locked_invariants(self) -> None:
        rules = self.manifest["locked_rules"]
        outcomes = rules["volatile_core_outcomes"]
        self.assertEqual(len(outcomes), 3)
        self.assertEqual(sum(o["basis_points"] for o in outcomes), 10000)
        self.assertEqual([o["id"] for o in outcomes], ["great_surge", "surge", "ruin"])

        stats = rules["reserved_itemstatcost_ids"]
        self.assertEqual(stats["s2_craft_flags"], 446)
        self.assertEqual(stats["s2_surged_stat"], 447)
        self.assertEqual(stats["s2_surged_layered"], 448)
        self.assertEqual(stats["s2_grafted_prop"], 449)
        self.assertEqual(stats["s2_craft_token"], 450)
        self.assertEqual(stats["s2_craft_token_param"], 451)
        self.assertEqual(stats["s2_pinnacle_charm"], 452)

        arenas = self.manifest["pinnacle_arenas"]["arenas"]
        self.assertEqual(len(arenas), 4)
        used_ids = set()
        rects: List[Tuple[int, int, int, int]] = []
        for a in arenas:
            self.assertLess(a["automap_layer"], 100)
            self.assertGreaterEqual(a["act5_offset"]["y"], 5600)
            self.assertNotIn(a["level_id"], used_ids)
            used_ids.add(a["level_id"])
            rx, ry = a["act5_offset"]["x"], a["act5_offset"]["y"]
            rw, rh = a["size_tiles"]
            for ox, oy, ow, oh in rects:
                self.assertFalse(rx < ox + ow and rx + rw > ox and ry < oy + oh and ry + rh > oy)
            rects.append((rx, ry, rw, rh))

    def _assert_tree_bounds_and_overlaps(self, node: dict, parent_w: int, parent_h: int, tag: str) -> None:
        children = node.get("children", [])
        rects: List[Tuple[str, dict]] = []
        for ch in children:
            name = ch["name"]
            r = ch.get("fields", {}).get("rect")
            self.assertIsNotNone(r, f"{tag}: missing rect on {name}")
            self.assertGreaterEqual(r["x"], 0, f"{tag}: {name} x < 0 ({r})")
            self.assertGreaterEqual(r["y"], 0, f"{tag}: {name} y < 0 ({r})")
            # A scaled widget states its rect in unscaled units and is drawn at rect * scale.
            inner = float(r.get("scale", 1.0))
            self.assertLessEqual(r["x"] + r["width"] * inner, parent_w + 0.5, f"{tag}: {name} overflows width {parent_w} ({r})")
            self.assertLessEqual(r["y"] + r["height"] * inner, parent_h + 0.5, f"{tag}: {name} overflows height {parent_h} ({r})")
            rects.append((name, r))
            self._assert_tree_bounds_and_overlaps(ch, r["width"], r["height"], f"{tag}/{name}")

            # Verify D2R color-code / dropShadow safety rule.
            style = ch.get("fields", {}).get("style", {})
            if isinstance(style, dict) and style.get("options", {}).get("pipeCharacterBehavior") == "handle":
                self.assertNotIn("dropShadow", style, f"{tag}: {name} mixes pipeCharacterBehavior=handle with dropShadow")

        for i in range(len(rects)):
            n1, r1 = rects[i]
            for j in range(i + 1, len(rects)):
                n2, r2 = rects[j]
                if _is_intentional_overlap(n1, n2):
                    continue
                self.assertFalse(
                    _rects_overlap(r1, r2),
                    f"{tag}: unintended sibling overlap between {n1} {r1} and {n2} {r2}",
                )

    def test_kbm_and_controller_layout_bounds_and_overlaps(self) -> None:
        kbm_path = MOD_ROOT / self.manifest["crafting_table_ui"]["kbm_layout"]["vfs_path"]
        ctrl_path = MOD_ROOT / self.manifest["crafting_table_ui"]["controller_layout"]["vfs_path"]
        kbm = json.loads(self.generated[kbm_path].decode("utf-8"))
        ctrl = json.loads(self.generated[ctrl_path].decode("utf-8"))

        self._assert_tree_bounds_and_overlaps(kbm, 1162, 1507, "KBM")
        self._assert_tree_bounds_and_overlaps(ctrl, 1305, 1421, "CTRL")

    def test_controller_navigation_targets_and_reachability(self) -> None:
        ctrl_path = MOD_ROOT / self.manifest["crafting_table_ui"]["controller_layout"]["vfs_path"]
        ctrl = json.loads(self.generated[ctrl_path].decode("utf-8"))
        by_name = _collect_widgets_by_name(ctrl)

        default_widget = ctrl["fields"]["defaultWidget"]
        self.assertIn(default_widget, by_name)

        adj: Dict[str, Set[str]] = {}
        nav_nodes: Set[str] = set()
        for name, widget in by_name.items():
            nav = widget.get("fields", {}).get("navigation")
            if not nav:
                continue
            nav_nodes.add(name)
            adj.setdefault(name, set())
            for direction, target in nav.items():
                self.assertIn(direction, ("up", "down", "left", "right"))
                if target.get("panelBoundary"):
                    continue
                tname = target.get("name")
                self.assertIn(tname, by_name, f"Broken controller nav target: {name}.{direction} -> {tname}")
                adj[name].add(tname)

        # Verify main Offers + Target view reachability from defaultWidget.
        def reachable(start: str) -> Set[str]:
            seen = {start}
            q = deque([start])
            while q:
                cur = q.popleft()
                for nxt in adj.get(cur, ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        q.append(nxt)
            return seen

        main_reach = reachable(default_widget)
        for required in ("TargetItemDropCatcher", "OfferSelectHit0", "OfferSelectHit1", "OfferSelectHit2", "ForgeTokenSlotBtn"):
            self.assertIn(required, main_reach, f"{required} not reachable from {default_widget}")

        # Verify Graft subview reachability from GraftRareSlot.
        graft_reach = reachable("GraftRareSlot")
        for required in ("GraftUniqueSlot", *(f"GraftCandidateBtn{k}" for k in range(5))):
            self.assertIn(required, graft_reach, f"{required} not reachable in Graft subview")

        # Verify AffixPicker subview reachability from AffixPickerBackBtn.
        affix_reach = reachable("AffixPickerBackBtn")
        for required in (*(f"AffixOptionBtn{k}" for k in range(6)), "AffixPickerConfirmBtn"):
            self.assertIn(required, affix_reach, f"{required} not reachable in AffixPicker subview")

    def test_cpp_header_widget_paths_match_both_layouts(self) -> None:
        header_text = self.generated[builder.SCRIPT_DIR / "s2_visual_contract.gen.h"].decode("utf-8")
        kbm_paths = _collect_paths(json.loads(self.generated[MOD_ROOT / self.manifest["crafting_table_ui"]["kbm_layout"]["vfs_path"]].decode("utf-8")))
        ctrl_paths = _collect_paths(json.loads(self.generated[MOD_ROOT / self.manifest["crafting_table_ui"]["controller_layout"]["vfs_path"]].decode("utf-8")))

        widgets_block = header_text.split("namespace widgets {", 1)[1].split("} // namespace widgets", 1)[0]
        paths_in_header = re.findall(r'"([A-Za-z0-9_/]+)"', widgets_block)
        self.assertGreater(len(paths_in_header), 40)
        for p in paths_in_header:
            self.assertIn(p, kbm_paths, f"Header widget path missing from KBM layout: {p}")
            self.assertIn(p, ctrl_paths, f"Header widget path missing from Controller layout: {p}")

    def test_sprites_emblems_and_particles_valid(self) -> None:
        sprite_count = 0
        png_count = 0
        particle_count = 0
        for path, raw in self.generated.items():
            if path.suffix == ".json":
                json.loads(raw.decode("utf-8"))
            elif path.suffix == ".sprite":
                sprite_count += 1
                magic, ver, w1, w2, h, _u0, frames, _u1, _u2, byte_len, bpp = struct.unpack_from("<4sHH8I", raw)
                self.assertEqual(magic, b"SpA1")
                self.assertEqual(ver, 31)
                self.assertIn(frames, (1, 4))
                self.assertEqual(w2, w1 * frames)
                self.assertEqual(bpp, 4)
                self.assertEqual(byte_len, w2 * h * 4)
                self.assertEqual(len(raw), 40 + byte_len)
                # Ensure genuine alpha transparency (corner pixel alpha == 0).
                self.assertEqual(raw[40 + 3], 0, f"Opaque corner alpha in {path.name}")
            elif path.suffix == ".png":
                png_count += 1
                with Image.open(path) as img:
                    if path.name == "compass_bezel.png":
                        self.assertEqual(img.size, (128, 128))
                    elif path.name.startswith("compass_crest_") or path.name == "automap_town_forge.png":
                        self.assertEqual(img.size, (64, 64))
                    else:
                        self.assertEqual(img.size, (32, 32))
                    self.assertEqual(img.mode, "RGBA")
                    self.assertEqual(img.getchannel("A").getextrema()[0], 0)
                    # Verify outer corners are fully transparent (alpha == 0)
                    self.assertEqual(img.getpixel((0, 0))[3], 0, f"Non-transparent corner in {path.name}")
                    self.assertEqual(img.getpixel((img.width - 1, img.height - 1))[3], 0, f"Non-transparent corner in {path.name}")
            elif path.suffix == ".particles":
                particle_count += 1
                self.assertTrue(
                    path.relative_to(MOD_ROOT).as_posix().startswith("data/hd/vfx/particles/season2/"),
                    f"Particle not in canonical data/hd/vfx/particles/season2/: {path}",
                )
                strings = builder.extract_particle_strings(raw)
                self.assertTrue(
                    any(s.startswith("data/hd/vfx/textures/season2/") for s in strings),
                    f"Particle missing redirected Season 2 texture under data/hd/vfx/textures/season2/: {path.name}",
                )
                # Guard: never accidentally recolor/redirect UV distortion maps!
                self.assertFalse(
                    any("textures/season2/" in s and "distortion" in s.lower() for s in strings),
                    f"Distortion map must not be recolored in {path.name}",
                )

        self.assertEqual(sprite_count, 136)  # 108 item sprites (27 items x 4) + 4 socket-craft card icons + 24 bespoke gothic UI frame/slot/card/button sprites
        self.assertEqual(png_count, 21)      # 12 legacy 32x32 emblems/automap + 1 compass bezel (128x128) + 7 compass crests + 1 town forge automap emblem (64x64)
        self.assertEqual(particle_count, 27) # Lean Mode-0-always-on + Mode-1-escalating set across 6 affinities

        # Verify all 6 forged-brass compass VFS paths are exported in s2_visual_contract.gen.h
        header_text = self.generated[builder.SCRIPT_DIR / "s2_visual_contract.gen.h"].decode("utf-8")
        for expected_vfs in (
            "data/hd/global/ui/season2/ui/compass_bezel.png",
            "data/hd/global/ui/season2/ui/compass_crest_blood.png",
            "data/hd/global/ui/season2/ui/compass_crest_iron.png",
            "data/hd/global/ui/season2/ui/compass_crest_storm.png",
            "data/hd/global/ui/season2/ui/compass_crest_quicksilver.png",
            "data/hd/global/ui/season2/ui/compass_crest_coven.png",
            "data/hd/global/ui/season2/ui/compass_crest_aether.png",
            "data/hd/global/ui/season2/ui/compass_crest_ready.png",
            "data/hd/global/ui/season2/ui/automap_town_forge.png",
        ):
            self.assertIn(f'"{expected_vfs}"', header_text)
            self.assertIn(MOD_ROOT / expected_vfs, self.generated)

    def test_hellrift_fragment_authored_art(self) -> None:
        for family in ("blood", "iron", "storm", "quicksilver"):
            asset = f"s2_frag_{family}"
            art_path = builder.ART_DIR / f"{asset}.png"
            self.assertTrue(art_path.exists(), f"Missing authored fragment art: {art_path}")
            with Image.open(art_path) as img:
                self.assertEqual(img.mode, "RGBA")
                self.assertEqual(img.size, (256, 256))
                self.assertEqual(img.getpixel((0, 0))[3], 0)
                self.assertEqual(img.getpixel((255, 255))[3], 0)
            for rel in (
                f"data/hd/global/ui/items/misc/season2/{asset}.sprite",
                f"data/hd/global/ui/items/misc/season2/{asset}.lowend.sprite",
                f"data/hd/global/ui/season2/items/{asset}.sprite",
                f"data/hd/global/ui/season2/items/{asset}.lowend.sprite",
            ):
                p = MOD_ROOT / rel
                self.assertIn(p, self.generated)
                self.assertEqual(p.read_bytes(), self.generated[p], f"Stale generated fragment sprite: {rel}")

    def test_pinnacle_trophy_authored_art(self) -> None:
        for family in ("blood", "iron", "storm"):
            asset = f"s2_trophy_{family}"
            art_path = builder.ART_DIR / f"{asset}.png"
            self.assertTrue(art_path.exists(), f"Missing authored trophy art: {art_path}")
            with Image.open(art_path) as img:
                self.assertEqual(img.mode, "RGBA")
                self.assertEqual(img.size, (256, 256))
                self.assertEqual(img.getpixel((0, 0))[3], 0)
                self.assertEqual(img.getpixel((255, 255))[3], 0)
            for rel in (
                f"data/hd/global/ui/items/misc/season2/{asset}.sprite",
                f"data/hd/global/ui/items/misc/season2/{asset}.lowend.sprite",
                f"data/hd/global/ui/season2/items/{asset}.sprite",
                f"data/hd/global/ui/season2/items/{asset}.lowend.sprite",
            ):
                p = MOD_ROOT / rel
                self.assertIn(p, self.generated)
                self.assertEqual(p.read_bytes(), self.generated[p], f"Stale generated trophy sprite: {rel}")

    def test_season2_unique_authored_art(self) -> None:
        unique_items = [
            it for it in self.manifest["icon_and_sprite_manifest"]["items"] if it.get("unique_slug")
        ]
        self.assertEqual(len(unique_items), 8)
        for it in unique_items:
            asset = it["asset"]
            gw, gh = it["grid"]
            art_path = builder.ART_DIR / f"{asset}.png"
            self.assertTrue(art_path.exists(), f"Missing authored unique art: {art_path}")
            with Image.open(art_path) as img:
                self.assertEqual(img.mode, "RGBA")
                self.assertEqual(img.size, (gw * 196, gh * 196))
                self.assertEqual(img.getpixel((0, 0))[3], 0)
                self.assertEqual(img.getpixel((img.width - 1, img.height - 1))[3], 0)
            eng_dir = "armor/uniquearmor" if it.get("hd_class") == "armor" else "misc/season2"
            for rel, expected_size in (
                (f"data/hd/global/ui/items/{eng_dir}/{asset}.sprite", (gw * 98, gh * 98)),
                (f"data/hd/global/ui/items/{eng_dir}/{asset}.lowend.sprite", (gw * 49, gh * 49)),
                (f"data/hd/global/ui/season2/items/{asset}.sprite", (gw * 98, gh * 98)),
                (f"data/hd/global/ui/season2/items/{asset}.lowend.sprite", (gw * 49, gh * 49)),
            ):
                p = MOD_ROOT / rel
                self.assertIn(p, self.generated)
                raw = p.read_bytes()
                self.assertEqual(raw, self.generated[p], f"Stale generated unique sprite: {rel}")
                _magic, _ver, w1, w2, h, *_rest = struct.unpack_from("<4sHH8I", raw)
                self.assertEqual((w1, h), expected_size, f"Unexpected dimensions for {rel}")
                self.assertEqual((w2, h), expected_size, f"Unexpected atlas dimensions for {rel}")

        # Verify uniqueitems.json rows have non-empty invfile (required by D2R to route through
        # hd/items/uniques.json) and no invtransform tint washing out authored full-color sprites.
        tbl = json.loads((MOD_ROOT / "source/tables/uniqueitems.json").read_text(encoding="utf-8-sig"))
        rows_by_slug = {
            (r["fields"].get("index") or "").lower().replace(" ", "_").replace("'", ""): r["fields"]
            for r in tbl["records"]
        }
        for it in unique_items:
            slug = it["unique_slug"]
            self.assertIn(slug, rows_by_slug, f"Missing uniqueitems.json row for {slug}")
            fields = rows_by_slug[slug]
            self.assertTrue(
                (fields.get("invfile") or "").strip(),
                f"uniqueitems.json row '{slug}' must set non-empty invfile so D2R loads its uniques.json HD sprite",
            )
            self.assertFalse(
                (fields.get("invtransform") or "").strip(),
                f"uniqueitems.json row '{slug}' must omit invtransform so authored HD sprite colors are not tinted",
            )

    def test_hellrift_earth_crack_tendrils_and_dependencies(self) -> None:
        stock_fissure = builder._load_stock_json(builder.DEFAULT_BASE_FILES, "hd/objects/vfx_only/fissure.json")
        stock_fissure_skels = {e["path"] for e in stock_fissure["dependencies"].get("skeletons", [])}

        for fam in self.manifest["fissure_families"]:
            key = fam["key"]
            wo = fam["world_object"]

            # 1) Verify lean vanilla-compliant Hellrift Centerpiece (<= 4 VFX, 1 PointLight, 0 SpotLight, 0 town_portal!)
            unit_path = MOD_ROOT / wo["hd_json_path"]
            unit_raw = self.generated[unit_path].decode("utf-8")
            unit = json.loads(unit_raw)

            self.assertNotIn("SpotLightDefinitionComponent", unit_raw)
            self.assertNotIn("vfx_town_portal_newstuff", unit_raw)
            self.assertNotIn('"inheritOnlyPosition": true', unit_raw)
            self.assertNotIn("objects/season2/vfx/", unit_raw)

            all_comps = [c for e in unit["entities"] for c in e["components"]]
            self.assertFalse(any(c["type"] == "VfxVariantComponent" for c in all_comps))
            vfx_comps = [c for c in all_comps if c["type"] == "VfxDefinitionComponent"]
            point_lights = [c for c in all_comps if c["type"] == "PointLightDefinitionComponent"]
            self.assertLessEqual(len(vfx_comps), 4)
            # Iron carries three altar effects (its fourth, a tall flat portal plane, was removed).
            want_vfx = 3 if key == "iron" else 4
            self.assertEqual(len(vfx_comps), want_vfx)
            self.assertEqual(len(point_lights), 1)

            by_name = {e["name"]: e for e in unit["entities"]}
            for vn in ("entity_vfx", "entity_vfx_2", "entity_vfx_3", "entity_vfx_4")[:want_vfx]:
                self.assertIn(vn, by_name)
            self.assertEqual([c["type"] for c in by_name["entity_vfx"]["components"]], ["VfxDefinitionComponent"])

            # Verify EVERY .texture and .model inside EVERY referenced .particles is auto-harvested!
            dep_tex = {e["path"].lower() for e in unit["dependencies"]["textures"]}
            dep_mdl = {e["path"].lower() for e in unit["dependencies"]["models"]}
            for pe in unit["dependencies"]["particles"]:
                p_raw = builder._load_particle_bytes(pe["path"], builder.DEFAULT_BASE_FILES, self.generated)
                for s in builder.extract_particle_strings(p_raw):
                    if s.startswith("data/hd/") and s.lower().endswith(".texture"):
                        self.assertIn(s.lower(), dep_tex, f"Missing harvested texture {s} in {key}")
                    elif s.startswith("data/hd/") and s.lower().endswith(".model"):
                        self.assertIn(s.lower(), dep_mdl, f"Missing harvested model {s} in {key}")

            stock_unit = builder._load_stock_json(builder.DEFAULT_BASE_FILES, wo["stock_object_json"])
            stock_skels = {e["path"] for e in stock_unit["dependencies"].get("skeletons", [])}
            builder.validate_unit_dependencies(unit, wo["hd_json_path"], builder.DEFAULT_BASE_FILES, self.generated, stock_skels)

            # 2) Verify real 3D Earth-Crack Tendril Object (hellrift_crack_<key>, <= 2 VFX, 0 SpotLight, fissure.skeleton!)
            crack_raw = self.generated[MOD_ROOT / wo["crack_json_path"]].decode("utf-8")
            self.assertNotIn("SpotLightDefinitionComponent", crack_raw)
            self.assertNotIn('"inheritOnlyPosition": true', crack_raw)
            crack_unit = json.loads(crack_raw)
            crack_comps = [c for e in crack_unit["entities"] for c in e["components"]]
            crack_vfx = [c for c in crack_comps if c["type"] == "VfxDefinitionComponent"]
            self.assertEqual(len(crack_vfx), 2)
            crack_by_name = {e["name"]: e for e in crack_unit["entities"]}
            self.assertIn("entity_vfx_lava", crack_by_name)
            self.assertIn("entity_vfx_ember", crack_by_name)
            self.assertIn("entity_torso", crack_by_name)
            builder.validate_unit_dependencies(crack_unit, wo["crack_json_path"], builder.DEFAULT_BASE_FILES, self.generated, stock_fissure_skels)

        # 3) Verify Town Horadric Forge (<= 2 VFX, 1 PointLight, 0 SpotLight, 0 inheritOnlyPosition=true)
        tf = self.manifest["town_horadric_forge"]
        forge_raw = self.generated[MOD_ROOT / tf["hd_json_path"]].decode("utf-8")
        self.assertNotIn('"inheritOnlyPosition": true', forge_raw)
        self.assertNotIn("SpotLightDefinitionComponent", forge_raw)
        forge_unit = json.loads(forge_raw)
        forge_comps = [c for e in forge_unit["entities"] for c in e["components"]]
        self.assertEqual(len([c for c in forge_comps if c["type"] == "VfxDefinitionComponent"]), 2)
        self.assertEqual(len([c for c in forge_comps if c["type"] == "PointLightDefinitionComponent"]), 1)
        forge_stock = builder._load_stock_json(builder.DEFAULT_BASE_FILES, tf["stock_object_json"])
        forge_skels = {e["path"] for e in forge_stock["dependencies"].get("skeletons", [])}
        builder.validate_unit_dependencies(forge_unit, tf["hd_json_path"], builder.DEFAULT_BASE_FILES, self.generated, forge_skels)

        # 4) Verify CraftingTable layouts: season2-crafting/, PanelManager messages, zero @s2_ missing strings, bespoke sprites!
        kbm_raw = self.generated[MOD_ROOT / "data/global/ui/layouts/season2-crafting/craftingtablehd.json"].decode("utf-8")
        ctrl_raw = self.generated[MOD_ROOT / "data/global/ui/layouts/season2-crafting/craftingtablecontrollerhd.json"].decode("utf-8")
        ctrl_mirror_raw = self.generated[MOD_ROOT / "data/global/ui/layouts/controller/season2-crafting/craftingtablehd.json"].decode("utf-8")
        self.assertEqual(ctrl_raw, ctrl_mirror_raw)
        for tag, raw_txt in (("KBM", kbm_raw), ("CTRL", ctrl_raw)):
            self.assertNotIn('"S2Craft:', raw_txt, f"{tag} still contains unregistered S2Craft message")
            self.assertNotIn("@s2_", raw_txt, f"{tag} still contains unregistered @s2_ string key")
            self.assertNotIn("HoradricCube_BG2", raw_txt, f"{tag} still uses HoradricCube_BG2")
            self.assertNotIn("FrontEnd_ButtonMed", raw_txt, f"{tag} still uses FrontEnd_ButtonMed")
            self.assertIn("PanelManager:ClosePanel:season2-crafting/CraftingTable", raw_txt)
            self.assertIn("PanelManager:TogglePanel:season2-crafting/ApplyOffer0", raw_txt)
            self.assertIn("PanelManager:TogglePanel:season2-crafting/ItemizeOffer0", raw_txt)
        kbm_layout = json.loads(kbm_raw)
        ctrl_layout = json.loads(ctrl_raw)
        self.assertEqual(kbm_layout["name"], "season2-crafting/CraftingTable")
        self.assertEqual(ctrl_layout["name"], "season2-crafting/CraftingTable")
        self.assertEqual(ctrl_layout["basedOn"], "season2-crafting/craftingtablehd.json")

    def test_focused_soulstone_contract_and_no_c2078_regression(self) -> None:
        header_text = self.generated[builder.SCRIPT_DIR / "s2_visual_contract.gen.h"].decode("utf-8")
        self.assertIn('inline constexpr std::string_view kFocusedCoreCode  = "2fc";', header_text)
        # Guard against MSVC C2078 double-brace regression on SubtilePos fissure_anchors[4]
        arenas_block = header_text.split("kPinnacleArenas", 1)[1]
        self.assertNotIn("{{ {", arenas_block)
        self.assertIn(", { {", arenas_block)

    def test_shared_hd_indexes_wired_1_to_1(self) -> None:
        # 1) objects.json exact 1:1 count with objects.txt native rows
        hd_obj = json.loads((MOD_ROOT / "data/hd/objects/objects.json").read_text(encoding="utf-8-sig"))
        tbl_obj = json.loads((MOD_ROOT / "source/tables/objects.json").read_text(encoding="utf-8-sig"))
        native_rows = [
            r for r in tbl_obj["records"]
            if not any((v or "").strip() == "Expansion" for v in r["fields"].values())
        ]
        self.assertEqual(len(hd_obj), len(native_rows))
        tail_keys = list(hd_obj.keys())[-13:]
        self.assertEqual(
            tail_keys,
            [
                "hellrift_fissure_blood",
                "hellrift_fissure_iron",
                "hellrift_fissure_storm",
                "hellrift_fissure_quicksilver",
                "hellrift_town_horadric_forge",
                "hellrift_crack_blood",
                "hellrift_crack_iron",
                "hellrift_crack_storm",
                "hellrift_crack_quicksilver",
                "hellrift_fissure_coven",
                "hellrift_fissure_aether",
                "hellrift_crack_coven",
                "hellrift_crack_aether",
            ],
        )
        for k in tail_keys:
            self.assertEqual(hd_obj[k]["asset_path"], "season2")
            self.assertTrue((MOD_ROOT / "data/hd/objects/season2" / f"{k}.json").exists())

        # 2) items.json 16 misc codes & files on disk
        items_list = json.loads((MOD_ROOT / "data/hd/items/items.json").read_text(encoding="utf-8-sig"))
        items_map = {next(iter(e)): next(iter(e.values()))["asset"] for e in items_list}
        for it in self.manifest["icon_and_sprite_manifest"]["items"]:
            if it.get("unique_slug"):
                continue
            code = it["code"]
            self.assertIn(code, items_map)
            asset_rel = items_map[code]
            self.assertTrue((MOD_ROOT / "data/hd/items/misc" / f"{asset_rel}.json").exists())
            self.assertTrue((MOD_ROOT / "data/hd/global/ui/items/misc" / f"{asset_rel}.sprite").exists())
            self.assertTrue((MOD_ROOT / "data/hd/global/ui/items/misc" / f"{asset_rel}.lowend.sprite").exists())

        # 3) uniques.json 8 boss unique slugs & files on disk
        uniques_list = json.loads((MOD_ROOT / "data/hd/items/uniques.json").read_text(encoding="utf-8-sig"))
        uniques_map = {next(iter(e)): next(iter(e.values()))["normal"] for e in uniques_list}
        for it in self.manifest["icon_and_sprite_manifest"]["items"]:
            slug = it.get("unique_slug")
            if not slug:
                continue
            self.assertIn(slug, uniques_map)
            asset_rel = uniques_map[slug]
            cls_dir = "armor" if it.get("hd_class") == "armor" else "misc"
            self.assertTrue((MOD_ROOT / "data/hd/items" / cls_dir / f"{asset_rel}.json").exists())
            self.assertTrue((MOD_ROOT / "data/hd/global/ui/items" / cls_dir / f"{asset_rel}.sprite").exists())
            self.assertTrue((MOD_ROOT / "data/hd/global/ui/items" / cls_dir / f"{asset_rel}.lowend.sprite").exists())

    def test_crafting_config_valshift_8_matches_itemstatcost(self) -> None:
        cfg = json.loads((MOD_ROOT / "data/global/season2/crafting_config.json").read_text(encoding="utf-8-sig"))
        ceilings = cfg["volatileCore"]["saveBitsCeilings"]
        for sid, expected_name in (("7", "maxhp"), ("9", "maxmana"), ("11", "maxstamina"), ("216", "item_hp_perlevel"), ("217", "item_mana_perlevel")):
            self.assertIn(sid, ceilings)
            self.assertEqual(ceilings[sid]["stat"], expected_name)
            self.assertEqual(ceilings[sid].get("valShift"), 8)
        self.assertEqual(ceilings["11"]["saveBits"], 8)
        self.assertEqual(ceilings["11"]["saveAdd"], 32)
        self.assertEqual(ceilings["11"]["maxSaveVal"], 223)
        self.assertTrue(ceilings["11"]["surgeEligible"])
        self.assertEqual(ceilings["11"]["surgeRule"], "percent_20")

    def test_pinnacle_arenas_ds1_hd_world_rects_and_soft_mod_strings(self) -> None:
        import boss_rooms  # loaded onto sys.path by build_s2_arenas

        arenas = self.manifest["pinnacle_arenas"]["arenas"]
        for a in arenas:
            ds1_path = MOD_ROOT / "data/global/tiles" / a["ds1_rel"]
            hd_path = MOD_ROOT / a["hd_scene_rel"]
            self.assertTrue(ds1_path.exists(), f"Missing arena DS1: {ds1_path}")
            self.assertTrue(hd_path.exists(), f"Missing arena HD scene: {hd_path}")

            # Validate v18 DS1 structure & size
            raw_ds1 = ds1_path.read_bytes()
            _off, objs, w, h = boss_rooms.objects(raw_ds1)
            self.assertEqual(w + 1, a["size_tiles"][0])
            self.assertEqual(h + 1, a["size_tiles"][1])
            act = struct.unpack_from("<I", raw_ds1, 12)[0]
            self.assertEqual(act, 4, f"{a['key']} DS1 must be Act 5 (act=4)")
            # Server AI places the boss at the authored anchor. A DS1 preset at
            # index zero would place Larzuk in these Act V rooms.
            self.assertFalse(any(o[0] == 1 for o in objs), f"{a['key']} unexpected preset monster")
            bx, by = a["boss_spawn_subtile"]
            self.assertTrue(0 <= bx < 5*(w+1) and 0 <= by < 5*(h+1), a["key"])

            # Validate HD scene JSON structure & red return portal
            scene = json.loads(hd_path.read_text(encoding="utf-8"))
            self.assertEqual(scene["type"], "Preset")
            self.assertTrue(any(e["name"] == "FX_TownPortal_Red_01" for e in scene["entities"]))

        # Validate empty standardTranslations for all 12 arena string keys
        lvl_str = json.loads((MOD_ROOT / "source/strings/levels.json").read_text(encoding="utf-8-sig"))
        by_key = {r["Key"]: r for r in lvl_str["records"]}
        for a in arenas:
            sk = a["string_key"]
            for suffix in ("", "Warp", "Entry"):
                rec = by_key.get(sk + suffix)
                self.assertIsNotNone(rec, f"Missing string key {sk + suffix}")
                self.assertTrue(all(v == "" for v in rec["standardTranslations"].values()))

        # Validate --check passes cleanly
        self.assertEqual(arena_builder.main(["--check"]), 0)

    def test_check_mode_passes_byte_for_byte(self) -> None:
        rc = builder.main(["--check"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
