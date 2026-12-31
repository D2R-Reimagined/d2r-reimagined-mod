"""Offline Assassin blade ownership and physical pierce check for the pinned 3.4.95032 image.
Run with uv run --with unicorn python ... <captured-image.bin>. No live process or game writes.
Add --player-blades for Fury and Shield instead of Sentinel.
"""

import argparse
import csv
import hashlib
import struct
from pathlib import Path

from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64, Uc
from unicorn.x86_const import (
    UC_X86_REG_R8,
    UC_X86_REG_R9,
    UC_X86_REG_RAX,
    UC_X86_REG_RCX,
    UC_X86_REG_RDX,
    UC_X86_REG_RIP,
    UC_X86_REG_RSP,
)

if not __debug__:
    raise RuntimeError("Assertions must be enabled")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("image", type=Path)
parser.add_argument("bank", nargs="?", type=Path, default=Path(".studio/builds/current/output/Reimagined.mpq/data/global/excel"))
parser.add_argument("--player-blades", action="store_true")
args = parser.parse_args()
check_players = args.player_blades
raw = args.image.read_bytes()
assert (
    hashlib.sha256(raw).hexdigest()
    == "af8bfac1897d13e546797a5dc85d7102c8d47ae075e3f74920700cda72ed9d02"
)
bank = args.bank


def rows(name):
    with (bank / (name + ".txt")).open(encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp, delimiter="\t"))


cost = {
    row["Stat"]: int(row["*ID"])
    for row in rows("itemstatcost")
    if row.get("*ID", "").isdigit()
}
skill = next(r for r in rows("skills") if r["skill"] == "Blade Sentinel")
mastery = next(r for r in rows("skills") if r["skill"] == "Claw Mastery")
ai = next(i for i, r in enumerate(rows("monai")) if r["AI"] == "BladeCreeper")
assert (
    skill["summon"] == "bladecreeper"
    and mastery["passivestat4"] == "passive_dmg_pierce"
)
assert cost["passive_dmg_pierce"] == 366 and cost["item_pierce_damage_immunity"] == 192
assert mastery["passivecalc4"] == "blvl*par7+min((lvl-blvl)/par8,par9)"
assert skill["passivestat2"] == "item_pierce_damage_immunity"
assert skill["passivestat13"] == "passive_dmg_pierce"
assert skill["passivecalc13"] == "stat('passive_dmg_pierce'.accr)"
assert sum(v == "passive_dmg_pierce" for v in skill.values()) == 1
assert next(r for r in rows("properties") if r["code"] == "pierce-dmg")["stat1"] == "passive_dmg_pierce"
assert skill["srvmissilea"] == "blade creeper" and skill["*Id"] == "257"
mon = next(r for r in rows("monstats") if r["Id"] == "bladecreeper")
assert mon["AI"] == "BladeCreeper" and mon["Skill1"] == "Blade Sentinel"
miss = next(r for r in rows("missiles") if r["Missile"] == "blade creeper")
assert miss["*ID"] == "392" and miss["pSrvHitFunc"] == "37"
assert not skill["passivestat14"]
base = 0x140000000
(
    game,
    player,
    blade,
    target,
    missile,
    stats,
    ai_ctx,
    ctrl,
    skillrow,
    monrow,
    missrow,
    bucket,
    dmg,
    diff,
    statrow,
) = range(0x100000, 0x1F0000, 0x10000)
sp = 0x300008
m = Uc(UC_ARCH_X86, UC_MODE_64)
m.mem_map(base, len(raw))
m.mem_write(base, raw)
m.mem_map(0x100000, 0x210000)


def put(addr, data, fmt="I"):
    m.mem_write(addr, struct.pack("<" + fmt, data))


def get(addr, fmt="I"):
    return struct.unpack("<" + fmt, m.mem_read(addr, struct.calcsize(fmt)))[0]


ax, cx, dx, r8, r9, rsp, rip = (
    UC_X86_REG_RAX,
    UC_X86_REG_RCX,
    UC_X86_REG_RDX,
    UC_X86_REG_R8,
    UC_X86_REG_R9,
    UC_X86_REG_RSP,
    UC_X86_REG_RIP,
)
rd = m.reg_read
wr = m.reg_write


# Bounded execution of isolated stages. No live game, DLLs or process access.
def run(start, end, *args):
    wr(rsp, sp)
    for reg, v in zip((cx, dx, r8, r9), args):
        wr(reg, v)
    m.emu_start(base + start, base + end, count=20000)
    assert rd(rip) == base + end


def ret(v=0):
    wr(ax, v)
    a = rd(rsp)
    wr(rsp, a + 8)
    wr(rip, get(a, "Q"))


def lookup(kind, ident):
    unit = next(u for u in (player, blade) if get(u) == kind and get(u + 8) == ident)
    put(bucket, unit, "Q")
    return bucket


def oncode(mu, addr, size, unused):
    a = addr - base
    if a == 0x12D1150:
        return ret(rd(ax))  # preserve the engine function result
    if a in fixed:
        return ret(fixed[a])
    if a == 0x3E2B496:
        return wr(
            rip, base + 0x4523E0
        )  # default resistance component via loader slot 1128
    if a == 0x34B9D0:
        return ret(get(rd(cx)))
    if a == 0x34FB00:
        return ret(get(rd(cx) + 0x128) & rd(dx))
    if a == 0x4925B0:
        return ret(lookup(rd(cx), rd(r8)))
    if a == 0x3AF240:
        return ret(int(rd(cx) == blade))
    if a == 0x433700 and not check_players:
        assert rd(dx) == player and rd(r8) == 257
        put(missile + 0xE8, 0)
        put(missile + 0xEC, get(player + 8))
        return ret(missile)
    if a == 0x3B5160:
        assert rd(dx) == player
        return ret(values.get((player, rd(r8)), 0))
    if a == 0x2F34F0:
        assert rd(cx) == blade
        values[(rd(cx), rd(dx))] = rd(r8)
        return ret()
    if a in (0x2F5020, 0x2F48C0):
        if rd(dx) == 366:
            reads.append(rd(cx))
        return ret(values.get((rd(cx), rd(dx)), 0))
    if a == 0x2F45F0:
        return ret()
    if a == 0x450670:
        return ret(rd(r8))
    if a == 0x44DF10:
        attackers.append(rd(dx))
    if a == 0x4523E0 and get(rd(dx) + 8) == 36:
        assert get(rd(dx) + 16) == 366
    if a == 0x538F00:
        raise AssertionError("Unexpected game event")


# Test doubles for game data access, event dispatch, animation, and combat checks.
# One successful physical hit on an ordinary monster. No flat DR, block or absorb.
fixed = {
    0x97790: skillrow,
    0x300A90: stats,
    0x2D9730: statrow,
    0x34A330: 1,
    0x438570: 0,
    0x33DD40: skillrow,
    0x33D1E0: 25,
    0x4A53C0: player,
    0x3E2B64C: 1,
    0x3483C0: 100,
    0x4242B0: 0,
    0x349860: 392,
    0x166040: missrow,
    0x3351B0: 0,
    0x44B930: 0,
    0x3BB260: 0,
    0x5889E0: 0,
    0x3BB080: 0,
    0x34B6C0: 1,
    0x3E2B652: 0,
    0x48E060: 1,
    0x976E0: monrow,
    0x34C2C0: 0,
    0x34DB60: 0,
    0x300830: diff,
    0x44D570: 0,
    0x3AF2C0: 0,
    0x3AF190: 0,
    0x427150: 0,
    0x426980: 0,
    0x3AEFF0: 0,
    0x3B0250: 0,
    0x34FB40: 0,
}
m.hook_add(UC_HOOK_CODE, oncode)
put(game + 0x106, 3, "B")
for i, u in enumerate((player, blade, target, missile)):
    put(u, [0, 1, 1, 3][i])
    put(u + 8, 1000 + i)
put(stats + 0x1128, 2000, "Q")
put(stats + 0x1260, 1000, "Q")
put(ai_ctx, ctrl, "Q")
put(ai_ctx + 0x28, monrow, "Q")
put(monrow + 0x3D, raw[0x1D996EC], "B")
put(monrow + 0x1C4, 257, "h")
put(skillrow + 0x68, 392, "h")
think = get(base + 0x2396E90 + 32 * ai + 16, "Q") - base
assert think == 0x5C7900


# Control 1 removes the new passive from the exported skill.
# Control 2 enters the same damage pipeline with a player as the direct attacker.
def trial(pierce, copy, resist, direct=False):
    global values, reads, attackers
    reads = []
    attackers = []
    values = {(player, 366): pierce, (target, 36): resist}
    for i in range(14):
        stat = skill["passivestat" + str(i + 1)]
        sid = -1 if i == 12 and not copy else cost.get(stat, -1)
        put(skillrow + 0xBA + 2 * i, sid, "h")
        # Synthetic formulas return the corresponding player stat. Only pierce is nonzero.
        put(skillrow + 0xD8 + 4 * i, max(sid, 0))
    put(sp + 0x28, 25)
    # Apply the 14 passive slots. End before the separate aura-stat loop.
    run(0x55EF80, 0x55F0D3, game, player, blade, 257)
    assert values.get((blade, 366), 0) == (pierce if copy else 0)
    # The real AI assigns the missile owner after the mocked creation call.
    run(think, 0x5C7B4D, game, blade, ai_ctx)
    assert get(missile + 0xE8) == 1 and get(missile + 0xEC) == get(blade + 8)
    m.mem_write(dmg, bytes(512))
    put(dmg + 0x18, 1000 * 256)
    if direct:
        put(dmg + 4, 1)
        put(sp + 0x28, dmg, "Q")
        run(0x44CE80, 0x44CF98, game, player, target, 1)
    else:
        run(0x462E40, 0x44CF98, game, missile, target, dmg)
    unit = player if direct else blade
    assert attackers == [unit] and set(reads) == {unit}
    out = get(dmg + 0x18) / 256
    assert out == 10 * (100 - resist + (pierce if direct or copy else 0))
    return out


# The two player-owned skills share the same hit-submissile handler.
# Exercise one successful target selection per fork. Skip unrelated game services,
# spatial searches and allocation, preserving the actual spawn arguments.
def player_routes():
    from unicorn.x86_const import UC_X86_REG_R14, UC_X86_REG_R15

    skills = {r["skill"]: r for r in rows("skills")}
    missiles = {r["Missile"]: r for r in rows("missiles")}
    states = {r["state"]: r for r in rows("states")}
    shield = skills["Blade Shield"]
    assert shield["srvdofunc"] == "124" and shield["aurastate"] == "bladeshield"
    state = states[shield["aurastate"]]
    assert state["srvactivefunc"] == "146"

    def spawn(row):
        # Both the caster's and child missile's create structures store owner at +8.
        params = rd(dx)
        mid = int(row["*ID"])
        assert rd(cx) == game and get(params + 0x20) == mid
        assert get(params + 8, "Q") == player
        fixed[0x349860] = mid
        # Model the allocated missile, then run the actual owner assignment.
        put(missile + 0xE8, 0xFFFFFFFFFFFFFFFF, "Q")
        wr(UC_X86_REG_R14, params)
        wr(UC_X86_REG_R15, missile)
        run(0x537A8E, 0x537A9A)
        assert get(missile + 0xE8) == 0 and get(missile + 0xEC) == get(player + 8)

    def child(parent):
        assert parent["pSrvHitFunc"] == "20"
        row = missiles[parent["HitSubMissile1"]]
        put(missrow + 0x46, int(row["*ID"]), "h")
        for i in range(2):
            put(missrow + 0x70 + 4 * i, int(parent[f"sHitPar{i+1}"]))
        # Resolve parent owner and build the target-search callback context.
        run(0x45EC20, 0x45EEBB, game, missile, target)
        stack = rd(rsp)
        callback = get(stack + 0x30, "Q") - base
        assert callback == 0x464FE0 and rd(dx) == player
        # Preserve callback data outside the emulated stack between isolated runs.
        context = 0x200000
        m.mem_write(context, bytes(m.mem_read(get(stack + 0x38, "Q"), 0x28)))
        search = context + 0x100
        put(search, game, "Q")
        put(search + 0x18, context, "Q")
        run(callback, 0x5371A0, search, target)
        spawn(row)
        return row

    fixed.update({
        0x34E790: 0, 0x432B70: 1, 0x341A20: 100, 0x341A30: 100,
        0x3376D0: 0, 0x337750: 0, 0x34B340: 1, 0x1B89A0: 2000,
        0x2141A0: 1000, 0x34A0E0: 3, 0x34B440: 0x210000, 0x2F0750: 0,
        0x34A1E0: 0x220000, 0x48B890: 0, 0x48B720: 0, 0x367110: 0,
        0x33A870: 1, 0x38DFB0: 0x210000, 0x364B10: 0, 0x325370: 1,
        0x432C40: 0,
    })
    put(player + 0x38, 0x230000, "Q")
    put(missile + 0x38, 0x230000, "Q")
    for name, key, chain in (
        ("Blade Fury", 8, [789, 790, 791]),
        ("Blade Shield", 146, [553, 552]),
    ):
        s = skills[name]
        sid = int(s["*Id"])
        assert not s["summon"] and "passive_dmg_pierce" not in s.values()
        assert len({s["srvmissile" + suffix] for suffix in "abc"}) == 1
        assert (sid, s["srvdofunc"]) == ((266, "8") if key == 8 else (277, "124"))
        start = get(base + 0x238EA00 + 8 * key, "Q") - base
        assert start == (0x557840 if key == 8 else 0x574E90)
        for i, suffix in enumerate("abc"):
            put(skillrow + 0x68 + i * 2, int(missiles[s["srvmissile" + suffix]]["*ID"]), "h")
        put(skillrow + 0xA0, int(state["*ID"]), "h")
        put(skillrow + 0x1C4, int(s["Param4"]))
        # Simulate a fully invested cast with no bonus ranks.
        rank = int(s["maxlvl"])
        fixed[0x3BB470] = rank
        if key == 8:
            assert s["calc1"] == "max(ln12/par4, par5)"
            total = int(s["Param1"]) + (rank - 1) * int(s["Param2"])
            count = max(total // int(s["Param4"]), int(s["Param5"]))
        else:
            assert s["calc1"] == "par5+blvl/par6"
            count = int(s["Param5"]) + rank // int(s["Param6"])
        assert (rank, count) == (20, 2 if key == 8 else 5)
        put(skillrow + 0x190, 10001)
        put(skillrow + 0x84, 10002)
        values[player, 10001] = count
        values[player, 10002] = int(s["Param3"])
        fixed[0x3BC450] = sid
        fixed[0x3351B0] = int(key == 146)  # active Shield state
        run(start, 0x5371A0, game, player, sid, rank)
        fixed[0x3351B0] = 0
        row = missiles[s["srvmissilea"]]
        spawn(row)
        for mid in chain:
            assert int(row["*ID"]) == mid
            if mid != 553:
                assert row["CollideType"] == "3"
                yield row["Missile"]
            if mid != chain[-1]:
                assert row["HitSubMissile1"]
                row = child(row)
        assert not row["HitSubMissile1"]


def cases():
    for resist in (0, 50, 75):
        for hard, soft, gear, expected in (
            (0, 0, 0, 0), (20, 0, 0, 20), (0, 0, 10, 10),
            (20, 0, 10, 30), (20, 15, 0, 25), (20, 30, 10, 40),
        ):
            v = gear + hard * int(mastery["Param7"]) + min(
                soft // int(mastery["Param8"]), int(mastery["Param9"])
            )
            assert v == expected
            yield resist, hard, soft, gear, v


def check_player_blades():
    print("missile,target_resist,hard,soft,gear,player_pierce,damage")
    routes = []
    for route in player_routes():
        routes.append(route)
        for r, hard, soft, gear, v in cases():
            reads.clear()
            attackers.clear()
            # Vary only the player's stat at impact. A lookup on the missile,
            # parent or a summon would miss it. Hold pre-resist damage fixed.
            values[player, 366] = v
            values[target, 36] = r
            m.mem_write(dmg, bytes(512))
            put(dmg + 0x18, 1000 * 256)
            run(0x462E40, 0x44CF98, game, missile, target, dmg)
            assert attackers == [player] and set(reads) == {player}
            out = get(dmg + 0x18) / 256
            assert out == 10 * (100 - r + v)
            print(route, r, hard, soft, gear, v, out, sep=",")
    assert routes == ["ri_bladefury", "ri_bladefuryspread", "ri_bladefuryspread_2", "blade shield missile"]


values, reads, attackers = {}, [], []
try:
    if check_players:
        check_player_blades()
    else:
        print("target_resist,hard,soft,gear,player_pierce,old_blade,exported_blade,direct_player")
        for r, hard, soft, gear, v in cases():
            print(
                r,
                hard,
                soft,
                gear,
                v,
                trial(v, False, r),
                trial(v, True, r),
                trial(v, False, r, True),
                sep=",",
            )
except Exception:
    print(
        "stopped at",
        hex(rd(rip) - base),
        "return",
        hex(get(rd(rsp), "Q") - base),
        reads,
        attackers,
    )
    raise
