"""Bind the scripted Warden encounters to completed map kits and actual room layouts."""
import arenas
import boss_rooms
import catacombs
import dunes
import forge
import frozen
import maps_config as cfg
import sandswept
import steppes
import warden_art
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
# Every kit skill and every arena pose plays one 24-tick cast sequence with exactly one
# release, so a stock S1 clip only ever means the slam. The Abbot's cast is shorter.
CAST_TICKS, CAST_RELEASE = {'catacombs': 16}, {'catacombs': 9}
# These two bodies own a shorter second swing. A skill that borrows its clip takes its
# (length, contact) too, or it would leave the hand well after the visible blow.
OFFHAND = {'worldstone': (19, 8), 'dunes': (14, 10)}
# The older single-spell wrappers. Nothing casts them now, but their rows hold their IDs.
CASTS = {'infernal': ('rmap_hellfire', 16), 'kurast': ('rmap_pyre_bolt', 10),
         'travincal': ('rmap_judgment', 10), 'steppes': ('rmap_ash_skull', 16)}

# Ordinary skills in Action order: Primary, Secondary, Tertiary, Quaternary. Each names
# its Skill slot and the HD clip of the cast sequence. None keeps the row's own mode.
KITS = {
    'infernal': ((1, 'cast'), (2, 'attack2'), (3, 'cast')),
    'worldstone': ((2, 'cast'), (1, 'attack2')),
    'dunes': ((2, 'cast'), (1, 'cast'), (3, 'attack2')),
    'highlands': ((1, 'attack2'), (2, 'attack2'), (3, 'cast')),
    'kurast': ((1, 'cast'), (2, 'attack2'), (4, 'cast'), (3, 'cast')),
    'desert': ((1, 'cast'), (2, 'attack2'), (3, 'cast')),
    'steppes': ((1, 'cast'), (2, 'cast'), (3, 'attack2')),
    'travincal': ((2, 'cast'), (1, 'attack2')),
    'frozen': ((2, 'cast'), (4, 'attack2'), None, (3, None)),  # a blink is always the fourth
    'catacombs': ((1, 'cast'), (2, 'cast'), (3, 'cast'), (5, None)),
}
# The Imp's teleport is an S1 skill, and S1 is the Hierarch's eye. Blink through a clone.
BLINKS = {'kurast': 3}
# The second pose is animation only, like the one in slot 7.
POSE_SLOT = {'catacombs': 8}
# Their older signature already crosses the room. It keeps slot 7, and the slam gets the cast.
ARENA_FIRST = {'desert', 'frozen'}


def cast_sequence(key):
    if key in CASTS:
        return 'seq_rw_' + key
    return sandswept.CAST if key == 'desert' else f'seq_rw_{key}_cast'


def clip_sequence(key, clip):
    """(name, length, release) of the sequence that plays a kit skill's HD clip."""
    if clip == 'attack2' and key in OFFHAND:
        return (f'seq_rw_{key}_off', *OFFHAND[key])
    return cast_sequence(key), CAST_TICKS.get(key, 24), CAST_RELEASE.get(key, 13)


def mode_id(mode):
    """MonMode index of a Skill slot's mode; every sequence runs in SQ."""
    return MODES.index('xx' if mode.startswith('seq_') else mode)


def sequences(api, bodies, themes):
    table = api.Table(api.EXCEL / 'monseq.txt')
    base = api.Table(api.EXCEL / 'base/monseq.txt')
    if table.rows != base.rows or table.header != base.header:
        raise ValueError('MonSeq banks diverged. Preserve each bank before adding sequences.')
    table.drop_tagged(0, 'seq_rw_')
    for key, length in SEQUENCES.items():
        for t in range(SIGNATURE_TICKS):
            table.append(['seq_rw_' + key, 'A1', str(t * length // SIGNATURE_TICKS), '', '', '0'])
    for key in ENCOUNTERS:
        length = CASTS[key][1] if key in CASTS else SEQUENCES[key]
        for name, ticks, release in dict.fromkeys(clip_sequence(key, clip) for clip in ('cast', 'attack2')):
            for t in range(ticks):
                table.append([name, 'A1', str(t * length // ticks), '', '2' if t == release else '', '0'])
    for tp in themes:
        body = bodies.find(0, f"rmap_{tp['theme']['key']}_boss")
        body[bodies.col('mSQ')] = '1'
    return table


# Retired floor cues. Their rows stay so that later skill and missile IDs do not move.
CUES = {
    'physical': ('dust', 'teethexplode'),
    'ltng': ('sparkle', 'nova'),
    'cold': ('icesparkle', 'iceexplode'),
    'pois': ('corpsepoisoncloud', 'plaguejavlinexplode'),
}


SEQUENCED = {'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': ''}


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
    for key, (source, _) in CASTS.items():
        kit.skill(source, 'rwarden_cast_' + key, SEQUENCED)
    kit.missiles.insert_at = None
    kit.missiles.drop_tagged(0, 'rwarden_')
    for element, pair in CUES.items():
        for art, phase, frames in zip(pair, ('warn', 'strike'), (8, 7)):
            forge.marker(kit, f'rwarden_{element}_{phase}', art, frames)
    blink, arena_pose, mend, runtime['warden_arts'] = warden_art.rows(kit)
    runtime['warden_last_skill'] = max(i for i,row in enumerate(kit.skills.rows) if row[0].startswith('rwart_'))
    ai = _ai_names(api, api.EXCEL)
    base_ai = _ai_names(api, api.EXCEL / 'base')
    skills = {row[0]: i for i, row in enumerate(kit.skills.rows)}
    runtime['warden_skills'] = {
        'KnightBurst': skills[steppes.BURST], 'MatronMend': mend,
        'MatronBlink': skills[frozen.BLINK], 'HierarchBlink': blink, 'AbbotBolt': skills[catacombs.BOLT],
    }
    ids = api.monster_indices(monsters)
    bosses = {r[0]: r for r in monsters.rows if r[0].endswith('_boss')}
    # Only these bodies own a second swing. The plugin strikes with the others instead.
    bodies = api.Table(api.EXCEL / 'monstats2.txt')
    runtime['warden_sweeps'] = [key for key in ENCOUNTERS
                                if bodies.find(0, f'rmap_{key}_boss')[bodies.col('mA2')] == '1']
    result = runtime['warden_bindings'] = []
    for tp in themes:
        key = tp['theme']['key']
        row = bosses[f"rmap_{key}_boss"]
        name_of_ai = row[monsters.col('AI')]
        if (ai.count(name_of_ai) != 1 or base_ai.count(name_of_ai) != 1
                or ai.index(name_of_ai) != base_ai.index(name_of_ai)):
            raise ValueError(f'{row[0]}: missing, ambiguous or inconsistent AI {name_of_ai}')
        escorts = tuple(ids[row[monsters.col(c)]] for c in ('minion1', 'minion2'))
        counts = tuple(int(row[monsters.col(c)]) for c in ('MinGrp', 'MaxGrp'))
        if counts != boss_rooms.escort_count(tp):
            raise ValueError(f'{row[0]}: unexpected escort size {counts}')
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
        spare = POSE_SLOT.get(key, 5)
        if any(row[monsters.col(field)] for field in (f'Skill{spare}', f'Sk{spare}mode', f'Sk{spare}lvl')):
            raise ValueError(f'{row[0]}: occupied arena pose slot')
        cast = cast_sequence(key)
        api.set_cells(row, monsters, {f'Skill{spare}': 'rwart_pose', f'Sk{spare}mode': cast, f'Sk{spare}lvl': '1'})
        if key in BLINKS:
            api.set_cells(row, monsters, {f'Skill{BLINKS[key]}': 'rwart_blink'})
        moves = []
        for move in KITS[key]:
            if not move:
                moves.append((0, 0, 0))
                continue
            number, clip = move
            name = row[monsters.col(f'Skill{number}')]
            if not name or row[monsters.col(f'Sk{number}mode')] == 'DT':
                raise ValueError(f'{row[0]}: kit slot {number} is empty')
            if clip and key != 'desert':  # the Serpent's rows already play sequences of their own
                if name.startswith('rmap_'):
                    api.set_cells(kit.skills.rows[skills[name]], kit.skills, SEQUENCED)
                elif name != 'rwart_blink':
                    raise ValueError(f'{row[0]}: {name} is not map-owned')
                api.set_cells(row, monsters, {f'Sk{number}mode': clip_sequence(key, clip)[0]})
            moves.append((skills.get(name, blink), number, mode_id(row[monsters.col(f'Sk{number}mode')])))
        moves += [(0, 0, 0)] * (4 - len(moves))
        slam, arena = (pose, 7, MODES.index(stance)), (arena_pose, spare, MODES.index('xx'))
        if key in ARENA_FIRST:
            slam, arena = arena, slam
        result.append((ai.index(name_of_ai), impacts[element], *escorts, *counts, moves, (slam, arena)))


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
                '// slot is the 1-based Skill column. An unused one has skill 0. pose[0] is the slam.',
                'struct WardenSlot { uint32_t skill, slot, mode; };',
                'struct WardenArena { ' + identity + ' WardenKind kind; ' + coords +
                ' uint32_t impactSkill, escort1, escort2, minEscorts, maxEscorts;' +
                ' WardenSlot kit[4], pose[2]; };',
                'inline constexpr uint32_t WardenAiIds[] = { ' + ', '.join(map(str, ai_ids)) + ' };',
                'inline constexpr WardenArena WardenArenas[ThemeCount] = {'))
    pilot = []
    for i, tp in enumerate(themes):
        key = tp['theme']['key']
        first = (i, runtime['warden_ids'][i], bindings[i][0])
        court = _court(key, runtime['world_rects'][i][1])
        *numbers, moves, poses = bindings[i][1:]
        groups = ('{ ' + ', '.join('{ %d, %d, %d }' % m for m in slots) + ' }' for slots in (moves, poses))
        fields = (*first, 'WardenKind::' + key.capitalize(), *court, *numbers, *groups)
        out.append('    { ' + ', '.join(map(str, fields)) + ' },')
        if key == 'infernal':
            pilot.append((*first, *court))
    out.append('};')
    mask = sum(1 << list(ENCOUNTERS).index(key) for key in runtime['warden_sweeps'])
    out.extend((f'// Bodies with an A2 of their own, by WardenKind: {", ".join(runtime["warden_sweeps"])}.',
                f'inline constexpr uint32_t WardenSweeps = {mask:#x};'))
    for label, number in runtime['warden_skills'].items():
        out.append(f'inline constexpr uint32_t {label}Skill = {number};')
    out.append(f"inline constexpr uint32_t WardenLastSkill = {runtime['warden_last_skill']};")
    found = runtime['warden_arts']
    starts = [sum(len(found[k]) for k in warden_art.KEYS[:n]) for n in range(len(warden_art.KEYS) + 1)]
    out.extend(('', '// In-world effects, in the order of warden_art.gen.h.',
                'struct WardenArt { uint32_t skill, missile; };',
                'inline constexpr WardenArt WardenArts[] = {'))
    for key in warden_art.KEYS:
        out.extend('    { %d, %d },' % pair for pair in found[key])
    out.extend(('    { 0, 0 }, // end', '};',
                'inline constexpr uint32_t WardenArtStart[] = { ' + ', '.join(map(str, starts)) + ' };',
                'inline std::span<const WardenArt> ArtsOf(WardenKind kind) noexcept {',
                '    const auto k = static_cast<size_t>(kind);',
                '    return std::span(WardenArts).subspan(WardenArtStart[k], WardenArtStart[k + 1] - WardenArtStart[k]);',
                '}'))

    # Retain the pilot API for the isolated Forgemaster harness.
    out.extend(('', '// Forgemaster pilot. World subtiles, inclusive court bounds.',
                'struct ForgeArena { ' + identity + ' ' + coords + ' };',
                'inline constexpr ForgeArena ForgeArenas[] = {'))
    for row in pilot:
        out.append('    { ' + ', '.join(map(str, row)) + ' },')
    out.append('};')
    for label, number in runtime['forge_skills'].items():
        out.append(f'inline constexpr uint32_t Forge{label}Skill = {number};')
