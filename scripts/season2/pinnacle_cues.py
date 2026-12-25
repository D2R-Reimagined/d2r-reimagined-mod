"""Reapply after a rig export. Tick zero is the first pose, 25 ticks per second.

Native SQ skills have a MonSeq event. Scheduled signatures instead anticipate the
server beat on their final pose. Never add a second gameplay event to a timeline.
"""
import argparse
import json

from underwrought_fx import (
    CHIPS, DIRT, FAMILY, MOD_DATA, POWDER, SLASH, _harvest_particle_deps, burst, sound,
)

ENEMY = MOD_DATA / "hd/character/enemy"
FIRE = "overlays/common/fire_hit/fire_hit"
BLOOD = FAMILY["blood"][0]
SPRAY = "missiles/blood_large_01/vfx_BloodLarge_1"
ICE = "season2/boss_tc_boreal_shatter"
SPARK = FAMILY["storm"][0]
VENOM = FAMILY["coven"][0]
VEIL = FAMILY["aether"][0]
CUT = FAMILY["quicksilver"][0]
GLINT = "season2/boss_mc_chrono_impact"
SWING = "duriel_swing_hd1"
GLASS = "skeleton_cast_cold_hd1"
CHORD = "skeleton_cast_lightning_hd1"
TEAR = "necromancer_poison_cast"


def pair(t, asset, joint):
    return [burst(t, asset, joint + side) for side in ("_l", "_r")]


def forge():
    def strike(t):
        return [burst(t, CHIPS, "sole"), burst(t, "season2/boss_al_burst", "sole"),
                sound(t, "brute_ground_impact_hd_3")]

    return dict(
        emerge=[burst(2, CHIPS, x=-2.5, z=.8), sound(7, "heavy_run_dirt_hd1"),
                burst(22, DIRT), burst(25, POWDER, "helm"), *strike(33),
                sound(46, "siege_beast_stomp_hd2"), burst(46, DIRT), *pair(50, FIRE, "vent")],
        crucible=[burst(6, FIRE, "hearth"), sound(11, SWING), burst(12, FIRE, "hammer"),
                  *strike(15), burst(17, POWDER, "boot_l")],
        slag=[burst(6, FIRE, "hearth"), burst(9, FIRE, "vent_l"), sound(10, SWING),
              burst(12, FIRE, "shield"), sound(12, "diablo_firecircle")],
        tremor=[*pair(8, FIRE, "vent"), sound(13, SWING), burst(14, FIRE, "hammer"),
                *strike(17), burst(17, DIRT)],
        molten=[burst(4, FIRE, "hearth"), *pair(10, FIRE, "vent"),
                burst(14, FIRE, "shield"), burst(17, "season2/boss_al_burst", "shield"),
                sound(17, "sorceress_meteor_impact")],
        pry=[burst(4, POWDER, "boot_r"), burst(7, SLASH, "sole"),
             burst(7, CHIPS, "sole"), sound(7, "heavy_run_dirt_hd1")],
        quench=[burst(6, FIRE, "hearth"), *pair(9, FIRE, "vent"), burst(11, POWDER, "shield")],
        bellows=[*pair(6, FIRE, "vent"), *pair(9, POWDER, "boot"),
                 sound(9, "siege_beast_stomp_hd2"), sound(16, SWING),
                 *strike(19), burst(19, DIRT), *pair(22, FIRE, "vent")])


def bloodwright():
    # One spark per sector of the 90-degree sweep. Do not loop seven beam sounds.
    path = ("hand_r", "claws_r", "censer_r", "heart", "censer_l", "claws_l", "hand_l")
    return dict(
        lance=[burst(4, BLOOD, "heart"), burst(7, BLOOD, "censer_r"),
               burst(10, SPRAY, "claws_r"), sound(10, "necromancer_bone_cast")],
        wall=[burst(5, BLOOD, "heart"), *pair(8, BLOOD, "censer"),
              *pair(12, BLOOD, "claws"), sound(12, TEAR)],
        guillotine=[burst(4, BLOOD, "censer_l"), burst(6, BLOOD, "censer_r"),
                    *pair(9, BLOOD, "claws"), sound(11, SWING),
                    *pair(15, SPRAY, "claws"), sound(15, TEAR)],
        orb=[burst(6, BLOOD, "censer_l"), burst(9, BLOOD, "hand_l"),
             burst(12, SPRAY, "claws_l"), sound(12, "weapon_throw_1")],
        drain=[*pair(4, BLOOD, "claws"), *pair(9, BLOOD, "censer"),
               burst(12, SPRAY, "heart"), burst(15, "season2/boss_bw_guillotine", "heart"),
               sound(15, "necromancer_poisonnova")],
        cage=[burst(2, BLOOD, "claws_r"), burst(4, CHIPS, "hand_r"),
              sound(4, "diablo_boneprison_rise")],
        sweep=[sound(0, "baal_missile_1"),
               *[burst(i * 4, BLOOD, joint) for i, joint in enumerate(path)]])


def choir():
    colors = dict(cold=ICE, light=SPARK, boreal=ICE, poison=VENOM)

    def solo(spire, t, voice):
        fx = colors[spire]
        return [burst(t - 6, fx, spire + "1"), burst(t - 3, fx, spire + "3"),
                burst(t, fx, spire), sound(t, voice)]

    return dict(
        rime=solo("boreal", 11, GLASS), voltaic=solo("light", 7, CHORD),
        glacial=solo("cold", 13, "sorceress_frostnova"),
        blight=solo("poison", 12, "necromancer_poisonnova"),
        lash=[burst(2, VENOM, "poison"), burst(5, VENOM, "heart"),
              burst(8, VENOM, "hand_r"), sound(8, "skeleton_cast_poison_hd1")],
        nova=[*[burst(2 + 2*i, fx, joint) for i, (joint, fx) in enumerate(colors.items())],
              burst(11, SPARK, "heart"), sound(11, "sorceress_nova")],
        deluge=[burst(3, ICE, "diadem"), burst(7, SPARK, "heart"),
                *[burst(11, fx, joint) for joint, fx in colors.items()],
                sound(11, "sorceress_frostnova")])


def mercurial(echo=False):
    side = "_l" if echo else "_r"
    flurry = dict(
        needles=[burst(2, VEIL, "fan" + side), burst(5, CUT, "quill8" + side),
                 burst(7, CUT, "hand_l" if echo else "edge"),
                 sound(7, "weapon_onehandthrust_hd_4" if echo else "necromancer_teeth_1")],
        timeorb=[burst(4, VEIL, "diadem"), burst(7, VEIL, "heart"),
                 burst(10, GLINT, "hand_r" if echo else "hand_l"), sound(10, GLASS)],
        shatter=[burst(3, VEIL, "heart"), *pair(6, VEIL, "fan"),
                 *pair(9, CUT, "quill8"), *pair(11, GLINT, "quill1"),
                 sound(11, GLASS if echo else "sorceress_nova")])
    if not echo:
        flurry.update(
            blink=[*pair(2, VEIL, "fan"), burst(5, GLINT, "heart"),
                   sound(5, "sorceress_teleport"), *pair(7, CUT, "fan")],
            fracture=[*pair(2, CUT, "quill8"), *pair(5, VEIL, "fan"),
                      burst(9, GLINT, "diadem"), sound(9, "necromancer_curse_cast")],
            starfall=[sound(3, GLASS), burst(4, VEIL, "heart"), burst(7, VEIL, "diadem"),
                      burst(11, GLINT, "hand_l"), sound(11, CHORD)],
            beam=[*pair(2, VEIL, "fan"), burst(5, VEIL, "heart"), burst(8, CUT, "blade"),
                  burst(11, SPARK, "edge"), sound(11, "baal_missile_1")])
    return flurry


def scores():
    return dict(s2_anvillord=forge(), s2_bloodwright=bloodwright(), s2_tempestchoir=choir(),
                s2_mercurial=mercurial(), s2_mercurial_copy=mercurial(True))


def render(folder, clips):
    timeline = json.loads((folder / "animation/combined.timelines").read_bytes())
    skeleton = next((folder / "skeleton").glob("*.skeleton")).read_bytes()
    for name, events in clips.items():
        track = timeline["timelines"][name]
        for i, event in enumerate(events):
            event["name"] += f"{i:03}"
            for arg in event["eventParams"]:
                arg["name"] += f"{i:03}"
        track["animationEvents"] = sorted(events, key=lambda e: e["eventTimestamp"])

    paths = []
    for clip, track in timeline["timelines"].items():
        for event in track["animationEvents"]:
            if not 0 <= event["eventTimestamp"] < track["duration"]:
                raise ValueError(f"{folder.name}/{clip}: cue outside animation")
            for arg in event["eventParams"]:
                value = arg["value"]
                if arg["parameterName"] == "boneName" and value.encode() + b"\0" not in skeleton:
                    raise ValueError(f"{folder.name}/{clip}: missing joint {value}")
                if arg["parameterName"] == "filename" and value not in paths:
                    paths.append(value)
    models, textures = _harvest_particle_deps({}, paths)
    for key, files in (("particles", paths), ("textures", textures), ("models", models)):
        timeline["dependencies"][key] = [dict(path=p) for p in files]
    return (json.dumps(timeline, indent=2) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for unit, score in scores().items():
        dest = ENEMY / unit / "animation/combined.timelines"
        data = render(ENEMY / unit, score)
        if args.check and dest.read_bytes().replace(b"\r\n", b"\n") != data:
            raise SystemExit(f"Stale cues in {unit}")
        if not args.check:
            dest.write_bytes(data)
        print(unit, len(score), "synchronized clips")
