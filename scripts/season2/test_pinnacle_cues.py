"""Check the shipped rig, skill and sequence contracts without a running game."""
import json
import sys
import unittest

from pinnacle_cues import ENEMY, MOD_DATA, render, scores

sys.path.insert(0, str(MOD_DATA.parent / "scripts/studio"))
from studio_tables import StudioProject


class PinnacleCues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        project = StudioProject(MOD_DATA.parent)

        def table(name):
            columns, rows = project.read_table(f"global/excel/{name}.txt")
            return [dict(zip(columns, row)) for row in rows]

        cls.monsters = {r["Id"]: r for r in table("monstats")}
        cls.skills = {r["skill"]: r for r in table("skills")}
        cls.banks = [table(k) for k in ("monseq", "base/monseq")]

    def test_authored_cues_and_joint_names(self):
        for unit, score in scores().items():
            folder = ENEMY / unit
            timeline = folder / "animation/combined.timelines"
            self.assertEqual(json.loads(timeline.read_bytes()), json.loads(render(folder, score)), unit)

    def test_native_contacts_and_server_only_signatures(self):
        native = dict(crucible=15, slag=12, lance=10, wall=12, orb=12, cage=4,
                      rime=11, voltaic=7, glacial=13, blight=12, lash=8,
                      needles=7, timeorb=10, blink=5, fracture=9)
        last_pose = {"tremor", "molten", "guillotine", "drain", "nova", "deluge",
                     "starfall", "shatter", "beam"}
        for unit in scores():
            folder = ENEMY / unit
            tracks = json.loads((folder / "animation/combined.timelines").read_bytes())["timelines"]
            machine = json.loads((folder / (unit + "_state_machine.json")).read_bytes())
            bindings = {s["skillIndex"]: s["animationBindings"]["hth"]
                        for s in machine["states"] if s["modeId"] == 14}
            row = self.monsters[unit]
            for slot in range(1, len(bindings) + 1):
                skill = self.skills[row[f"Skill{slot}"]]
                clip, = bindings[int(skill["*Id"])]
                with self.subTest(unit=unit, clip=clip):
                    self.assertEqual(skill["anim"], "SQ")
                    self.assertFalse(skill["stsound"])
                    track = tracks[clip]
                    ticks = round(25 * track["duration"])
                    for bank in self.banks:
                        seq = [s for s in bank if s["sequence"] == row[f"Sk{slot}mode"]]
                        self.assertEqual(len(seq), ticks)
                        actual = [(i, s["event"]) for i, s in enumerate(seq) if s["event"]]
                        self.assertEqual(actual, [(native[clip], "2")] if clip in native else [])
                    cues = track["animationEvents"]
                    flashes = [round(25 * e["eventTimestamp"]) for e in cues if e["type"] == "SpawnVFX"]
                    audio = [round(25 * e["eventTimestamp"]) for e in cues if e["type"] == "PlaySoundById"]
                    if clip == "sweep":
                        self.assertEqual(flashes, list(range(0, 25, 4)))
                        self.assertEqual(audio, [0])
                    elif clip in native or clip in last_pose or clip == "bellows":
                        contact = 19 if clip == "bellows" else native.get(clip, ticks - 1)
                        self.assertIn(contact, flashes)
                        self.assertEqual(audio.count(contact), 1)


if __name__ == "__main__":
    unittest.main()
