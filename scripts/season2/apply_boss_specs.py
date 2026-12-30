"""Atomically merges per-boss Season 2 declarative specs into Mod Studio tables & HD registries.

Each boss subagent writes its own isolated spec file:
    scripts/season2/bosses/s2_<boss>.json

This orchestrator script reads all specs in sorted order and applies:
  1. Custom missiles  -> source/tables/missiles.json  (appended at tail; idempotent)
  2. Custom skills    -> source/tables/skills.json    (appended at tail; idempotent)
  3. Boss rows        -> source/tables/monstats.json  (STRICTLY blocks HP & Velocity/Run edits!)
                      -> source/tables/monstats2.json (clones vessel modes/components + patch)
  4. HD registries    -> data/hd/character/monsters.json
                      -> data/hd/missiles/missiles.json
  5. HD LOD index     -> data/hd/model_lod_desc.bin + .json via d2rr.mod_hd.register_lods
  6. Asset validation -> checks every referenced HD missile JSON, .particles, .texture, .model
                         exists in mod data/ or base-files/data/data/.

Usage:
    python scripts/season2/apply_boss_specs.py           # apply all specs
    python scripts/season2/apply_boss_specs.py --check   # verify already applied & valid
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

MOD_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = MOD_ROOT.parent
SPECS_DIR = Path(__file__).resolve().parent / "bosses"
BASE_DATA = WORKSPACE_ROOT / "base-files" / "data" / "data"
MOD_DATA = MOD_ROOT / "data"
D2RR_ROOT = WORKSPACE_ROOT / "d2rr-models"

sys.path.insert(0, str(MOD_ROOT / "scripts" / "studio"))
from studio_tables import StudioProject  # noqa: E402

FORBIDDEN_MONSTATS_COLS = {
    "minhp",
    "maxhp",
    "minhp(n)",
    "maxhp(n)",
    "minhp(h)",
    "maxhp(h)",
    "velocity",
    "run",
}


def _read_json_bom(path: Path) -> Tuple[Any, bool]:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    return json.loads(raw.decode("utf-8-sig")), bom


def _write_json_bom(path: Path, data: Any, bom: bool) -> None:
    text = json.dumps(data, indent=4, ensure_ascii=False) + "\n"
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


def _resolve_vfs_asset(vfs_path: str) -> Path | None:
    rel = vfs_path.replace("\\", "/").lstrip("/")
    if rel.startswith("data/"):
        rel = rel[5:]
    for root in (MOD_DATA, BASE_DATA):
        cand = root / rel
        if cand.is_file():
            return cand
    return None


def _collect_asset_refs(obj: Any, refs: Set[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "filename" and isinstance(v, str) and v.strip():
                refs.add(v.strip())
            elif k == "path" and isinstance(v, str) and v.strip() and ("/" in v or "\\" in v):
                if v.strip().lower().endswith((".model", ".particles", ".texture", ".skeleton", ".json", ".animations")):
                    refs.add(v.strip())
            else:
                _collect_asset_refs(v, refs)
    elif isinstance(obj, list):
        for item in obj:
            _collect_asset_refs(item, refs)


def _validate_hd_json_deps(json_path: Path, label: str, errors: List[str]) -> None:
    if not json_path.is_file():
        errors.append(f"Missing HD JSON for {label}: {json_path}")
        return
    try:
        doc = json.loads(json_path.read_bytes().decode("utf-8-sig"))
    except Exception as exc:
        errors.append(f"Invalid JSON in {json_path}: {exc}")
        return
    refs: Set[str] = set()
    _collect_asset_refs(doc, refs)
    for ref in sorted(refs):
        # Ignore empty or logical-only paths without a file extension
        low = ref.lower()
        if not any(low.endswith(ext) for ext in (".model", ".particles", ".texture", ".skeleton", ".json", ".animations", ".sprite", ".flac", ".wav")):
            continue
        if _resolve_vfs_asset(ref) is None:
            # For .model, also check _lod0.model
            if low.endswith(".model"):
                lod0 = ref[:-6] + "_lod0.model"
                if _resolve_vfs_asset(lod0) is not None:
                    continue
            errors.append(f"Broken VFS ref in {json_path.relative_to(MOD_ROOT).as_posix()}: {ref}")


def load_specs() -> List[Tuple[Path, dict]]:
    if not SPECS_DIR.is_dir():
        return []
    out: List[Tuple[Path, dict]] = []
    for p in sorted(SPECS_DIR.glob("s2_*.json")):
        doc = json.loads(p.read_bytes().decode("utf-8-sig"))
        out.append((p, doc))
    return out


def _idx_map(header: List[str], rows: List[List[str]], key_col: str) -> Dict[str, int]:
    ci = header.index(key_col)
    return {r[ci]: i for i, r in enumerate(rows) if r[ci]}


def _max_int_col(header: List[str], rows: List[List[str]], col: str) -> int:
    ci = header.index(col)
    best = 0
    for r in rows:
        try:
            v = int(r[ci])
            if v > best:
                best = v
        except (ValueError, TypeError):
            pass
    return best


def apply_specs(check_only: bool = False) -> int:
    specs = load_specs()
    if not specs:
        print(f"[apply_boss_specs] No specs found in {SPECS_DIR}; nothing to do.")
        return 0

    print(f"[apply_boss_specs] Loaded {len(specs)} boss spec(s): {[p.name for p, _ in specs]}")

    # 0. Guardrail pre-check across all specs before touching anything.
    errors: List[str] = []
    for sp, doc in specs:
        for mon in doc.get("monsters", []):
            patch = mon.get("monstats_patch", {})
            for col in patch:
                if col.strip().lower() in FORBIDDEN_MONSTATS_COLS:
                    errors.append(
                        f"GUARDRAIL VIOLATION in {sp.name} monster {mon.get('id')!r}: "
                        f"column {col!r} (HP / Movement Speed) MUST NOT be modified!"
                    )
    if errors:
        for e in errors:
            print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    proj = StudioProject(MOD_ROOT)

    # 1. Missiles
    m_hdr, m_rows = proj.read_table("global/excel/missiles.txt")
    m_col = {name: i for i, name in enumerate(m_hdr)}
    m_index = _idx_map(m_hdr, m_rows, "Missile")
    next_missile_star_id = _max_int_col(m_hdr, m_rows, "*ID") + 1
    missiles_added = 0
    missiles_updated = 0

    for sp, doc in specs:
        for mdef in doc.get("missiles", []):
            name = mdef["Missile"]
            clone_from = mdef["clone_from"]
            if clone_from not in m_index:
                errors.append(f"{sp.name}: missile {name!r} clone_from {clone_from!r} not found in missiles.txt")
                continue
            new_row = list(m_rows[m_index[clone_from]])
            new_row[m_col["Missile"]] = name
            if name in m_index:
                existing_id = m_rows[m_index[name]][m_col["*ID"]]
                new_row[m_col["*ID"]] = existing_id
            else:
                new_row[m_col["*ID"]] = str(next_missile_star_id)
                next_missile_star_id += 1
            for k, v in mdef.get("fields", {}).items():
                if k not in m_col:
                    errors.append(f"{sp.name}: missile {name!r} unknown column {k!r}")
                    continue
                new_row[m_col[k]] = str(v)
            if name in m_index:
                m_rows[m_index[name]] = new_row
                missiles_updated += 1
            else:
                m_index[name] = len(m_rows)
                m_rows.append(new_row)
                missiles_added += 1

    # 2. Skills
    s_hdr, s_rows = proj.read_table("global/excel/skills.txt")
    s_col = {name: i for i, name in enumerate(s_hdr)}
    s_index = _idx_map(s_hdr, s_rows, "skill")
    skills_added = 0
    skills_updated = 0

    for sp, doc in specs:
        for sdef in doc.get("skills", []):
            name = sdef["skill"]
            clone_from = sdef["clone_from"]
            if clone_from not in s_index:
                errors.append(f"{sp.name}: skill {name!r} clone_from {clone_from!r} not found in skills.txt")
                continue
            new_row = list(s_rows[s_index[clone_from]])
            # Preserve the boss cap on player-skill clones unless the spec overrides it.
            if new_row[s_col["charclass"]]:
                new_row[s_col["maxlvl"]] = "25"
            new_row[s_col["skill"]] = name
            if name in s_index:
                row_idx = s_index[name]
                new_row[s_col["*Id"]] = str(row_idx)
            else:
                row_idx = len(s_rows)
                new_row[s_col["*Id"]] = str(row_idx)
            for k, v in sdef.get("fields", {}).items():
                if k not in s_col:
                    errors.append(f"{sp.name}: skill {name!r} unknown column {k!r}")
                    continue
                new_row[s_col[k]] = str(v)
            if name in s_index:
                s_rows[s_index[name]] = new_row
                skills_updated += 1
            else:
                s_index[name] = len(s_rows)
                s_rows.append(new_row)
                skills_added += 1

    # 3. MonStats & MonStats2
    ms_hdr, ms_rows = proj.read_table("global/excel/monstats.txt")
    ms_col = {name: i for i, name in enumerate(ms_hdr)}
    ms_index = _idx_map(ms_hdr, ms_rows, "Id")
    next_compiled_mon_id = sum(1 for r in ms_rows if r[ms_col["Id"]] and r[ms_col["Id"]] != "Expansion")

    ms2_hdr, ms2_rows = proj.read_table("global/excel/monstats2.txt")
    ms2_col = {name: i for i, name in enumerate(ms2_hdr)}
    ms2_index = _idx_map(ms2_hdr, ms2_rows, "Id")

    # 4. HD registries
    hd_monsters_path = MOD_DATA / "hd" / "character" / "monsters.json"
    hd_monsters, hd_monsters_bom = _read_json_bom(hd_monsters_path)
    hd_monsters_orig = json.dumps(hd_monsters, sort_keys=False)

    hd_missiles_path = MOD_DATA / "hd" / "missiles" / "missiles.json"
    hd_missiles, hd_missiles_bom = _read_json_bom(hd_missiles_path)
    hd_missiles_orig = json.dumps(hd_missiles, sort_keys=False)

    lod_folders: List[Tuple[str, str]] = []
    seen_lod_folders: Set[str] = set()

    for sp, doc in specs:
        for mkey, stem in doc.get("hd_missiles", {}).items():
            hd_missiles[mkey.lower()] = stem
            if stem and stem.lower() != "null":
                _validate_hd_json_deps(MOD_DATA / "hd" / "missiles" / f"{stem}.json", f"missile {mkey}", errors)

        for mon in doc.get("monsters", []):
            mid = mon["id"]
            ms_clone = mon.get("monstats_clone_from")
            if ms_clone:
                if ms_clone not in ms_index:
                    errors.append(f"{sp.name}: monstats_clone_from {ms_clone!r} not found")
                    continue
                row = list(ms_rows[ms_index[ms_clone]])
                row[ms_col["Id"]] = mid
                if mid in ms_index:
                    row[ms_col["*hcIdx"]] = ms_rows[ms_index[mid]][ms_col["*hcIdx"]]
                else:
                    row[ms_col["*hcIdx"]] = str(next_compiled_mon_id)
                    next_compiled_mon_id += 1
            elif mid in ms_index:
                row = list(ms_rows[ms_index[mid]])
            else:
                errors.append(f"{sp.name}: monstats Id {mid!r} not found")
                continue

            for k, v in mon.get("monstats_patch", {}).items():
                if k not in ms_col:
                    errors.append(f"{sp.name}: monstats {mid!r} unknown column {k!r}")
                    continue
                row[ms_col[k]] = str(v)

            if mid in ms_index:
                ms_rows[ms_index[mid]] = row
            else:
                ms_index[mid] = len(ms_rows)
                ms_rows.append(row)

            ms2_clone = mon.get("monstats2_clone_from")
            if ms2_clone:
                if ms2_clone not in ms2_index:
                    errors.append(f"{sp.name}: monstats2_clone_from {ms2_clone!r} not found")
                    continue
                row2 = list(ms2_rows[ms2_index[ms2_clone]])
                row2[ms2_col["Id"]] = mid
            elif mid in ms2_index:
                row2 = list(ms2_rows[ms2_index[mid]])
            else:
                errors.append(f"{sp.name}: monstats2 Id {mid!r} not found")
                continue

            for k, v in mon.get("monstats2_patch", {}).items():
                if k not in ms2_col:
                    errors.append(f"{sp.name}: monstats2 {mid!r} unknown column {k!r}")
                    continue
                row2[ms2_col[k]] = str(v)

            if mid in ms2_index:
                ms2_rows[ms2_index[mid]] = row2
            else:
                ms2_index[mid] = len(ms2_rows)
                ms2_rows.append(row2)

            hd_entry = mon.get("hd_monster_entry")
            if hd_entry:
                hd_monsters[mid] = hd_entry
                _validate_hd_json_deps(
                    MOD_DATA / "hd" / "character" / "enemy" / f"{hd_entry}.json",
                    f"monster unit {mid}",
                    errors,
                )

            model_folder = mon.get("model_folder")
            vessel_folder = mon.get("vessel_folder")
            if model_folder and vessel_folder:
                norm_folder = model_folder.replace("\\", "/").lstrip("/")
                if norm_folder.startswith("data/"):
                    norm_folder = norm_folder[5:]
                norm_vessel = vessel_folder.replace("\\", "/").lstrip("/")
                if norm_vessel.startswith("data/"):
                    norm_vessel = norm_vessel[5:]
                # Verify torso_lod0.model exists inside the custom folder
                model_dir = MOD_DATA / norm_folder
                if not any(model_dir.glob("*_lod0.model")):
                    errors.append(f"Missing *_lod0.model in {norm_folder} for monster {mid}")
                if norm_folder not in seen_lod_folders:
                    seen_lod_folders.add(norm_folder)
                    lod_folders.append((norm_folder, norm_vessel))

    if errors:
        for e in errors:
            print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    proj.write_table("global/excel/missiles.txt", m_hdr, m_rows)
    proj.write_table("global/excel/skills.txt", s_hdr, s_rows)
    proj.write_table("global/excel/monstats.txt", ms_hdr, ms_rows)
    proj.write_table("global/excel/monstats2.txt", ms2_hdr, ms2_rows)

    if check_only:
        dirty = list(proj.check())
        if json.dumps(hd_monsters, sort_keys=False) != hd_monsters_orig:
            dirty.append(str(hd_monsters_path))
        if json.dumps(hd_missiles, sort_keys=False) != hd_missiles_orig:
            dirty.append(str(hd_missiles_path))
        if dirty:
            print(f"[apply_boss_specs] --check FAILED; drift in: {dirty}", file=sys.stderr)
            return 1
        # Verify all boss model folders are registered in model_lod_desc.json
        lod_json_path = MOD_DATA / "hd" / "model_lod_desc.json"
        if lod_folders and lod_json_path.is_file():
            lod_keys = set(json.loads(lod_json_path.read_bytes().decode("utf-8-sig")))
            for folder, _ in lod_folders:
                prefix = f"data/{folder}/"
                if not any(k.lower().startswith(prefix.lower()) for k in lod_keys):
                    print(f"[apply_boss_specs] --check FAILED; no LOD entries for {prefix}", file=sys.stderr)
                    return 1
        print(
            f"[apply_boss_specs] --check PASSED ({len(specs)} specs, "
            f"{len(lod_folders)} model folders, all VFS deps verified)."
        )
        return 0

    proj.flush()
    _write_json_bom(hd_monsters_path, hd_monsters, hd_monsters_bom)
    _write_json_bom(hd_missiles_path, hd_missiles, hd_missiles_bom)

    if lod_folders:
        sys.path.insert(0, str(D2RR_ROOT))
        from d2rr import mod_hd  # noqa: E402

        res = mod_hd.register_lods(lod_folders, mod_root=str(MOD_DATA), vanilla_root=str(BASE_DATA))
        print(
            f"[apply_boss_specs] Registered LODs: added={len(res['added'])} "
            f"kept={len(res['kept'])} dropped={len(res['dropped'])}"
        )

    print(
        f"[apply_boss_specs] DONE: missiles +{missiles_added}/~{missiles_updated}, "
        f"skills +{skills_added}/~{skills_updated}, model_folders={len(lod_folders)}"
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Apply Season 2 boss specs atomically.")
    ap.add_argument("--check", action="store_true", help="Verify specs match tables and all assets exist.")
    args = ap.parse_args()
    return apply_specs(check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
