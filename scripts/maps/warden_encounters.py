"""Bind the scripted Warden encounters to completed map kits and actual room layouts."""
import arenas
import boss_rooms
import catacombs
import dunes
import forge
import frozen
import maps_config as cfg
import steppes
import worldstone


# Enum order is independent of map order. Each plan still emits at its Maps[] index.
ENCOUNTERS = {
    'infernal': (arenas.INFERNAL, 'fire'),
    'worldstone': (arenas.WORLDSTONE, 'physical'),
    'dunes': (arenas.DUNES, 'ltng'),
    'highlands': (arenas.HIGHLANDS, 'fire'),
    'kurast': (arenas.DURANCE, 'fire'),
    'desert': (arenas.SANDSWEPT, 'physical'),
    'steppes': (arenas.STEPPES, 'fire'),
    'travincal': (arenas.TRAVINCAL, 'ltng'),
    'frozen': (arenas.FROZEN, 'cold'),
    'catacombs': (arenas.CATACOMBS, 'pois'),
}
# Stock MonMode code order, shared by base and top-level monmode.txt.
MODES = 'DT NU WL GH A1 A2 BL SC S1 S2 S3 S4 DD KB xx RN'.split()


# Six vessels lack an S1 contact. Match their 42-tick HD signatures with
# private Season 2-style sequences. Legacy references valid A1 frames only.
# No frame events. The server decides whether an impact still applies.
SEQUENCES = {'worldstone': 19, 'dunes': 16, 'highlands': 13, 'desert': 14,
             'frozen': 8, 'catacombs': 16}
SIGNATURE_TICKS = 42
# Keep the four native S1 tells exclusive to their signature. Their ordinary
# spells get an independent 24-tick cast with exactly one release at F13.
CASTS = {'infernal': ('rmap_hellfire', 16), 'kurast': ('rmap_pyre_bolt', 10),
         'travincal': ('rmap_judgment', 10), 'steppes': ('rmap_ash_skull', 16)}


def sequences(api, bodies, themes):
    table = api.Table(api.EXCEL / 'monseq.txt')
    base = api.Table(api.EXCEL / 'base/monseq.txt')
    if table.rows != base.rows or table.header != base.header:
        raise ValueError('MonSeq banks diverged. Preserve each bank before adding sequences.')
    table.drop_tagged(0, 'seq_rw_')
    for key, length in SEQUENCES.items():
        for t in range(SIGNATURE_TICKS):
            table.append(['seq_rw_' + key, 'A1', str(t * length // SIGNATURE_TICKS), '', '', '0'])
    for key, (_, length) in CASTS.items():
        for t in range(24):
            table.append(['seq_rw_' + key, 'A1', str(t * length // 24), '', '2' if t == 13 else '', '0'])
    for tp in themes:
        body = bodies.find(0, f"rmap_{tp['theme']['key']}_boss")
        body[bodies.col('mSQ')] = '1'
    return table


# Animation-only warning / discharge pairs. Steam always means opportunity.
CUES = {
    'physical': ('dust', 'teethexplode'),
    'ltng': ('sparkle', 'nova'),
    'cold': ('icesparkle', 'iceexplode'),
    'pois': ('corpsepoisoncloud', 'plaguejavlinexplode'),
}


def _impacts(kit, runtime):
    # Separate tail block so existing map, Fractured and pilot IDs do not move.
    forge.generate(kit, runtime)
    kit.skills.insert_at = None
    kit.skills.drop_tagged(0, 'rwarden_')
    return {
        'fire': runtime['forge_skills']['Impact'],
        'physical': forge.impact(kit, 'rwarden_physical', worldstone._physical(worldstone.WAVE_DAMAGE)),
        'ltng': forge.impact(kit, 'rwarden_lightning', {
            'HitClass': '109', **forge.elemental('ltng', dunes.PULSE_DAMAGE)}),
        # One cold impact rather than multiple damaging Blizzard shards.
        'cold': forge.impact(kit, 'rwarden_cold', {
            'ELen': '25', **forge.elemental('cold', frozen.ORB_DAMAGE)}),
        # Blight Bolt's 50-frame dose, without its projectile fan.
        'pois': forge.impact(kit, 'rwarden_poison', catacombs._poison(catacombs.BOLT)),
    }


def _ai_names(api, bank):
    # Studio's MonAI uses LF, unlike the CRLF tables edited by the maps generator.
    lines = api.native_bytes(bank / 'monai.txt').decode('utf-8-sig').splitlines()
    return [line.split('\t', 1)[0] for line in lines[1:]]


def generate(api, kit, themes, monsters, runtime):
    impacts = _impacts(kit, runtime)
    poses = {
        'S1': kit.skill('VampireFireball', 'rwarden_pose_s1', forge.POSE_BASE),
        'xx': kit.skill('VampireFireball', 'rwarden_pose_sq', {
            **forge.POSE_BASE, 'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': '',
            'stsound': '', 'dosound': '', 'castoverlay': ''}),
    }
    casts = {key: kit.skill(source, 'rwarden_cast_' + key, {
        'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': ''})
        for key, (source, _) in CASTS.items()}
    kit.missiles.insert_at = None
    kit.missiles.drop_tagged(0, 'rwarden_')
    cues = {'fire': (runtime['forge_skills']['Warning'], runtime['forge_skills']['Band'])}
    for element, pair in CUES.items():
        cues[element] = tuple(forge.marker(kit, f'rwarden_{element}_{phase}', art, frames)
                              for art, phase, frames in zip(pair, ('warn', 'strike'), (8, 7)))
    runtime['warden_last_skill'] = max(max(pair) for pair in cues.values())
    ai = _ai_names(api, api.EXCEL)
    base_ai = _ai_names(api, api.EXCEL / 'base')
    skills = {row[0]: i for i, row in enumerate(kit.skills.rows)}
    runtime['warden_skills'] = {
        'KnightBurst': skills[steppes.BURST], 'MatronMend': skills[frozen.MEND],
        'MatronBlink': skills[frozen.BLINK], 'AbbotBolt': skills[catacombs.BOLT],
    }
    ids = api.monster_indices(monsters)
    bosses = {r[0]: r for r in monsters.rows if r[0].endswith('_boss')}
    result = runtime['warden_bindings'] = []
    for tp in themes:
        key = tp['theme']['key']
        row = bosses[f"rmap_{key}_boss"]
        name = row[monsters.col('AI')]
        if ai.count(name) != 1 or base_ai.count(name) != 1 or ai.index(name) != base_ai.index(name):
            raise ValueError(f'{row[0]}: missing, ambiguous or inconsistent AI {name}')
        escorts = tuple(ids[row[monsters.col(c)]] for c in ('minion1', 'minion2'))
        counts = tuple(int(row[monsters.col(c)]) for c in ('MinGrp', 'MaxGrp'))
        if counts != boss_rooms.escort_count(tp):
            raise ValueError(f'{row[0]}: unexpected escort size {counts}')
        skill, mode = (row[monsters.col(c)] for c in ('Skill1', 'Sk1mode'))
        if bool(skill) != bool(mode) or mode == 'DT':
            raise ValueError(f'{row[0]}: invalid combat slot {skill!r} / {mode!r}')
        slot = (skills[skill], MODES.index(mode)) if skill else (0, 0)
        element = ENCOUNTERS[key][1]
        stance = 'xx' if key in SEQUENCES else 'S1'
        motion = 'seq_rw_' + key if key in SEQUENCES else 'S1'
        if key != 'infernal':
            if any(row[monsters.col(field)] for field in ('Skill7', 'Sk7mode', 'Sk7lvl')):
                raise ValueError(f'{row[0]}: occupied Warden pose slot')
            api.set_cells(row, monsters, {'Skill7': kit.skills.rows[poses[stance]][0],
                                         'Sk7mode': motion, 'Sk7lvl': '1'})
        pose = runtime['forge_skills']['Pose'] if key == 'infernal' else poses[stance]
        if skills[row[monsters.col('Skill7')]] != pose or row[monsters.col('Sk7mode')] != motion:
            raise ValueError(f'{row[0]}: wrong pose or mode')
        if key in CASTS:
            if any(row[monsters.col(field)] for field in ('Skill6', 'Sk6mode', 'Sk6lvl')):
                raise ValueError(f'{row[0]}: occupied Warden cast slot')
            api.set_cells(row, monsters, {'Skill6': 'rwarden_cast_' + key, 'Sk6mode': 'seq_rw_' + key,
                                         'Sk6lvl': str(cfg.WARDEN_KIT_BASE_LEVEL)})
        # Only these short, directed skills are eligible from slot 2. Never
        # activate an early tier's filler, a sequence, or an autonomous storm.
        alternate = {'worldstone': worldstone.WAVE, 'travincal': 'rmap_judgment',
                     'dunes': 'rmap_static_spray', 'frozen': frozen.ORB}.get(key)
        second = (0, 0)
        if alternate and row[monsters.col('Skill2')] == alternate:
            second = (skills[alternate], MODES.index(row[monsters.col('Sk2mode')]))
        result.append((ai.index(name), impacts[element], *escorts, *counts, *slot,
                       pose, MODES.index(stance), *second, casts.get(key, 0), *cues[element]))


def _court(key, rect):
    room = ENCOUNTERS[key][0]
    cx, cy = room['warden']
    if key == 'catacombs':
        # The Abbot starts before the throne, west of the nave's center.
        x0, x1 = room['lo'] + 1, room['hi'] - 1
        y0, y1 = room['pillar_rows'][0] + 1, room['pillar_rows'][1] - 1
        cx = room['pillar_cols'][1] * 5 + 2
    else:
        x0, x1 = y0, y1 = room['court']
    if 'portal' in room:
        px, py = room['portal']
        if x0 <= px <= x1 and y0 <= py <= y1:
            raise ValueError(f'{key}: court overlaps return')
    x, y, w, h = rect
    if not (0 <= x0 <= x1 < w and 0 <= y0 <= y1 < h):
        raise ValueError(f'{key}: court outside arena')
    left, top, right, bottom = x0 * 5, y0 * 5, x1 * 5 + 4, y1 * 5 + 4
    if min(cx - left, cy - top, right - cx, bottom - cy) <= 16:
        raise ValueError(f'{key}: no safe margin around the center')
    x, y = x * 5, y * 5
    return x + cx, y + cy, x + left, y + top, x + right, y + bottom


def header(out, themes, runtime):
    bindings = runtime['warden_bindings']
    ai_ids = sorted({b[0] for b in bindings})
    coords = 'int32_t centerX, centerY, minX, minY, maxX, maxY;'
    identity = 'uint16_t mapIndex, monstatsId, monaiId;'
    out.extend(('', '// One entry per ThemeCount row. World subtiles, inclusive court bounds.',
                'enum class WardenKind : uint8_t { ' + ', '.join(k.capitalize() for k in ENCOUNTERS) + ' };',
                'struct WardenArena { ' + identity + ' WardenKind kind; ' + coords +
                ' uint32_t impactSkill, escort1, escort2, minEscorts, maxEscorts, slot1Skill, slot1Mode; '+
                'uint32_t poseSkill, poseMode, slot2Skill, slot2Mode, castSkill, warningSkill, strikeSkill; };',
                'inline constexpr uint32_t WardenAiIds[] = { ' + ', '.join(map(str, ai_ids)) + ' };',
                'inline constexpr WardenArena WardenArenas[ThemeCount] = {'))
    pilot = []
    for i, tp in enumerate(themes):
        key = tp['theme']['key']
        first = (i, runtime['warden_ids'][i], bindings[i][0])
        court = _court(key, runtime['world_rects'][i][1])
        fields = (*first, 'WardenKind::' + key.capitalize(), *court, *bindings[i][1:])
        out.append('    { ' + ', '.join(map(str, fields)) + ' },')
        if key == 'infernal':
            pilot.append((*first, *court))
    out.append('};')
    for label, number in runtime['warden_skills'].items():
        out.append(f'inline constexpr uint32_t {label}Skill = {number};')
    out.append(f"inline constexpr uint32_t WardenLastSkill = {runtime['warden_last_skill']};")

    # Retain the pilot API for the isolated Forgemaster harness.
    out.extend(('', '// Forgemaster pilot. World subtiles, inclusive court bounds.',
                'struct ForgeArena { ' + identity + ' ' + coords + ' };',
                'inline constexpr ForgeArena ForgeArenas[] = {'))
    for row in pilot:
        out.append('    { ' + ', '.join(map(str, row)) + ' },')
    out.append('};')
    for label, number in runtime['forge_skills'].items():
        out.append(f'inline constexpr uint32_t Forge{label}Skill = {number};')
