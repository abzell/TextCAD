#!/usr/bin/env python3
"""Corpus cases for couplings and unwrapped angles (spec/assembly.md § Couplings; issue #36).

The expected poses are built in closed form: each driven joint from its driving value, and each
coupled joint from the coupling equations applied to the driving values (`F_a = F_b · J(q)`). They are
then checked independently of that construction:

- every joint's equations, every drive and every coupling hold at the expected poses, the couplings
  for the unwrapped values, and every unwrapped value equals the angle of the poses up to whole turns;
- the gear train's output is the product of the ratios times the input, the rack's travel is the
  pinion's radius times its angle, and the screw's travel the lead times the turns;
- the degrees of freedom and the redundant mates are rank figures of a numerical Jacobian, as for the
  joints.

Usage: python3 corpus/tools/gen_couplings.py   (needs numpy; no build123d)
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_joints import JOINTS, LENGTHS, JAsm, coordinates, joint_frame, wrap  # noqa: E402
from gen_mates import SLAB, fmt, frame, instances_json, place, placement, pose_for, rot  # noqa: E402

COUPLINGS = ("gear", "rack_pinion", "screw", "couple")
SLAB_FILE = "parts/slab.tcad"


def pm180(d):
    """`d` (degrees) taken into (−180, 180]."""
    w = (d + 180.0) % 360.0 - 180.0
    return 180.0 if w == -180.0 else w


class CAsm(JAsm):
    """An assembly with joints and couplings. A coupling is a mate (name, kind, c1, c2, kw) whose
    arguments are `(mate, coordinate)` pairs and whose kw holds `k` and `c`: `c1 = k · c2 + c` in mm and
    radians. `unwrapped` maps the unwrapped coordinates to the value (degrees) each is expected to have:
    the coordinate is reported as the value congruent to the poses' angle that is nearest it."""

    def __init__(self):
        super().__init__()
        self.unwrapped = {}

    def coords(self, poses, name):
        for n, kind, a, b, kw in self.mates:
            if n != name:
                continue
            fa, fb = self.frames(poses, n, a, b, kw)
            q = coordinates(kind, fa, fb)
            for c in q:
                if c in LENGTHS:
                    continue
                if (n, c) in self.unwrapped:
                    ref = self.unwrapped[(n, c)]
                    q[c] = ref + pm180(q[c] - ref)
                else:
                    lo, hi = kw.get("limits", {}).get(c, (None, None))
                    q[c] = wrap(q[c], lo, hi)
            return q
        sys.exit(name)

    def value(self, poses, ref):
        """A coupled coordinate in mm or radians."""
        mate, c = ref
        v = self.coords(poses, mate)[c]
        return v if c in LENGTHS else math.radians(v)

    def mate_residuals(self, poses, mate):
        name, kind, a, b, kw = mate
        if kind not in COUPLINGS:
            return super().mate_residuals(poses, mate)
        return np.array([self.value(poses, a) - kw["k"] * self.value(poses, b) - kw["c"]])

    def check(self, case, poses):
        super().check(case, poses)
        for (mate, c), v in self.unwrapped.items():
            if abs(self.coords(poses, mate)[c] - v) > 1e-9:
                sys.exit(f"{case}: {mate}.{c} is {self.coords(poses, mate)[c]}, not {v}")

    def freedom(self, poses):
        # couplings name mates, not instances: count the bodies of the joints only
        saved = self.mates
        self.mates = [m for m in saved if m[1] not in COUPLINGS]
        mated = {m[2].split(".")[0] for m in self.mates} | {m[3].split(".")[0] for m in self.mates}
        self.mates = saved
        free = [n for n, v in self.inst.items() if not v[2] and n in mated]

        def moved(x):
            p = dict(poses)
            for i, n in enumerate(free):
                r, t = poses[n]
                w = x[6 * i + 3:6 * i + 6]
                ang = np.linalg.norm(w)
                q = rot(w, math.degrees(ang)) if ang > 0 else np.eye(3)
                p[n] = (q @ r, t + x[6 * i:6 * i + 3])
            return p

        n, h = 6 * len(free), 1e-6
        cols = []
        for k in range(n):
            e = np.zeros(n)
            e[k] = h
            cols.append((self.residuals(moved(e)) - self.residuals(moved(-e))) / (2 * h))
        jac = np.array(cols).T
        _, s, vt = np.linalg.svd(jac)
        rank = int(np.sum(s > 1e-7))
        null = vt[rank:].T
        per = {}
        for i, nm in enumerate(free):
            block = null[6 * i:6 * i + 6]
            dof = np.linalg.matrix_rank(block, tol=1e-7) if block.size else 0
            rots = np.linalg.matrix_rank(block[3:], tol=1e-7) if block.size else 0
            if dof:
                per[nm] = {"translations": int(dof - rots), "rotations": int(rots)}
        return n - rank, per

    def redundant(self, poses):
        mated = {m[2].split(".")[0] for m in self.mates if m[1] not in COUPLINGS}
        saved = self.inst
        self.inst = {n: v for n, v in saved.items() if n in mated or v[2]}
        out = super().redundant(poses)
        self.inst = saved
        return out


def joints_json(a, poses):
    return {n: {c: float(v) for c, v in a.coords(poses, n).items()} for n, kind, *_ in a.mates if kind in JOINTS}


def revolute_pose(frames, conn, base_frame, angle):
    return pose_for(frames[conn], joint_frame("revolute", base_frame, {"angle": angle}))


# --- parts --------------------------------------------------------------------------------------------

GEAR = """tcad 0.2

part gear "Gear blank" {
  param r = 20 mm

  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=r
  }
  extrude body from s.c distance=5 mm

  connector hub origin=(0 mm, 0 mm, 0 mm) z=+Z
}
"""
GEAR_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "hub": frame([0, 0, 0], [0, 0, 1])}

P1, P2, P3 = (0.0, 0.0, 5.0), (60.0, 0.0, 5.0), (125.0, 0.0, 5.0)
PLATE = """tcad 0.2

part plate "Gear plate" {
  sketch s on plane.XY {
    rect r corner=(-30 mm, -30 mm) w=190 mm h=60 mm
  }
  extrude body from s.r distance=5 mm

  connector p1 origin=(0 mm, 0 mm, 5 mm) z=+Z
  connector p2 origin=(60 mm, 0 mm, 5 mm) z=+Z
  connector p3 origin=(125 mm, 0 mm, 5 mm) z=+Z
}
"""
PLATE_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "p1": frame(P1, [0, 0, 1]),
                "p2": frame(P2, [0, 0, 1]), "p3": frame(P3, [0, 0, 1])}

# --- 1. asm_gear_train: three gears through two turns of the input -------------------------------------

R_IN, R_MID, R_OUT = 20.0, 40.0, 25.0
G1, G2 = R_IN / R_MID, R_MID / R_OUT     # mid = −G1 · input, output = −G2 · mid

GEAR_TRAIN = f"""tcad 0.2

assembly asm_gear_train "Three gears on a plate" {{
  param turn = 30 deg doc "The input gear's angle"

  instance plate = part("../parts/plate.tcad")
  instance input = part("../parts/gear.tcad") at=(0 mm, 0 mm, 5 mm) rotate=[(+Z, 5 deg)] {{
    r = {fmt(R_IN)} mm
  }}
  instance mid = part("../parts/gear.tcad") at=(60 mm, 0 mm, 5 mm) rotate=[(+Z, -3 deg)] {{
    r = {fmt(R_MID)} mm
  }}
  instance output = part("../parts/gear.tcad") at=(125 mm, 0 mm, 5 mm) rotate=[(+Z, 12 deg)] {{
    r = {fmt(R_OUT)} mm
  }}

  ground plate

  mate input_rev revolute(input.hub, plate.p1) drive=turn
  mate mid_rev revolute(mid.hub, plate.p2)
  mate out_rev revolute(output.hub, plate.p3)
  mate g1 gear(mid_rev, input_rev) = {fmt(G1)} opposed
  mate g2 gear(out_rev, mid_rev) = {fmt(G2)} opposed

  config default start {{ }}
  config two_turns {{ turn = 720 deg }}
  config back {{ turn = -450 deg }}
}}
"""


def gear_train_assembly(turn):
    a = CAsm()
    a.add("plate", PLATE_FRAMES, placement(), grounded=True)
    a.add("input", GEAR_FRAMES, placement([((0, 0, 1), 5)], P1))
    a.add("mid", GEAR_FRAMES, placement([((0, 0, 1), -3)], P2))
    a.add("output", GEAR_FRAMES, placement([((0, 0, 1), 12)], P3))
    a.mate("input_rev", "revolute", "input.hub", "plate.p1", drive={"angle": turn})
    a.mate("mid_rev", "revolute", "mid.hub", "plate.p2")
    a.mate("out_rev", "revolute", "output.hub", "plate.p3")
    a.mate("g1", "gear", ("mid_rev", "angle"), ("input_rev", "angle"), k=-G1, c=0.0)
    a.mate("g2", "gear", ("out_rev", "angle"), ("mid_rev", "angle"), k=-G2, c=0.0)
    mid, out = -G1 * turn, G1 * G2 * turn
    if abs(out - turn * R_IN / R_OUT) > 1e-9:
        sys.exit("gear train: the output is not the input times the ratio of the outer radii")
    a.unwrapped = {("input_rev", "angle"): turn, ("mid_rev", "angle"): mid, ("out_rev", "angle"): out}
    plate = placement()
    poses = {"plate": plate,
             "input": revolute_pose(GEAR_FRAMES, "hub", place(plate, PLATE_FRAMES["p1"]), turn),
             "mid": revolute_pose(GEAR_FRAMES, "hub", place(plate, PLATE_FRAMES["p2"]), mid),
             "output": revolute_pose(GEAR_FRAMES, "hub", place(plate, PLATE_FRAMES["p3"]), out)}
    a.check("asm_gear_train", poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    assert dof == 0 and not per and not red, (dof, per, red)
    return a, poses


def gear_train():
    case = "asm_gear_train"
    files = {"plate": "parts/plate.tcad", "input": "parts/gear.tcad", "mid": "parts/gear.tcad",
             "output": "parts/gear.tcad"}

    def result(turn):
        a, poses = gear_train_assembly(turn)
        return {"instances": instances_json(a, poses, files), "joints": joints_json(a, poses), "active": []}

    base = result(30.0)
    expected = {
        "note": "Three gears on revolutes about +Z: the input (r 20 mm) is driven by `turn`; `g1` turns the "
                "middle gear (r 40 mm) by -0.5 times the input (`opposed`), `g2` the output (r 25 mm) by "
                "-1.6 times the middle one, so the output turns 0.8 times the input, as the ratio of the "
                "outer radii says. Every angle a coupling uses is unwrapped: `two_turns` drives the input "
                "to 720 deg, the middle gear to -360 deg and the output to 576 deg, not to their remainders "
                "(spec/assembly.md § Couplings). `sweep` turns the input through two turns in 8 steps.",
        "codes": [],
        "info": [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["start", "two_turns", "back"],
        "configs": {"start": result(30.0), "two_turns": result(720.0), "back": result(-450.0)},
        "sweep": {"param": "turn", "from": 0.0, "to": 720.0, "steps": 8,
                  "results": [{"value": 90.0 * k, **result(90.0 * k)} for k in range(9)]},
    }
    bundle(case, {"parts/plate.tcad": PLATE, "parts/gear.tcad": GEAR, f"assemblies/{case}.tcad": GEAR_TRAIN},
           f"assemblies/{case}.tcad", expected)


# --- 2. asm_rack_pinion: a pinion drives a rack, the rack a dial (linear to rotary) ----------------------

RADIUS, DIAL_RATIO, DIAL_OFFSET = 20.0, 2.0, 10.0    # dial = 2 deg/mm · travel + 10 deg
PIVOT, TRACK, DIAL_PIVOT = (0.0, 0.0, 5.0), (-100.0, -20.0, 5.0), (0.0, 80.0, 5.0)
FRAME = """tcad 0.2

part frame "Rack frame" {
  sketch s on plane.XY {
    rect r corner=(-120 mm, -40 mm) w=560 mm h=150 mm
  }
  extrude body from s.r distance=5 mm

  connector pivot origin=(0 mm, 0 mm, 5 mm) z=+Z
  connector track origin=(-100 mm, -20 mm, 5 mm) z=+X
  connector dial_pivot origin=(0 mm, 80 mm, 5 mm) z=+Z
}
"""
FRAME_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "pivot": frame(PIVOT, [0, 0, 1]),
                "track": frame(TRACK, [1, 0, 0]), "dial_pivot": frame(DIAL_PIVOT, [0, 0, 1])}
RACK = """tcad 0.2

part rack "Rack" {
  sketch s on plane.XY {
    rect r corner=(0 mm, -10 mm) w=200 mm h=10 mm
  }
  extrude body from s.r distance=5 mm

  connector guide origin=(0 mm, 0 mm, 0 mm) z=+X
}
"""
RACK_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "guide": frame([0, 0, 0], [1, 0, 0])}

RACK_PINION = f"""tcad 0.2

assembly asm_rack_pinion "Rack, pinion and dial" {{
  param turn = 90 deg doc "The pinion's angle"

  instance frame = part("../parts/frame.tcad")
  instance pinion = part("../parts/gear.tcad") at=(0 mm, 0 mm, 5 mm) rotate=[(+Z, 4 deg)] {{
    r = {fmt(RADIUS)} mm
  }}
  instance rack = part("../parts/rack.tcad") at=(-90 mm, -20 mm, 5 mm)
  instance dial = part("../parts/gear.tcad") at=(0 mm, 80 mm, 5 mm) rotate=[(+Z, 20 deg)] {{
    r = 15 mm
  }}

  ground frame

  mate spin revolute(pinion.hub, frame.pivot) drive=turn
  mate slide slider(rack.guide, frame.track) min=-100 mm max=400 mm
  mate rp rack_pinion(spin, slide) radius={fmt(RADIUS)} mm
  mate dial_rev revolute(dial.hub, frame.dial_pivot)
  mate link couple(dial_rev.angle, slide.distance) ratio={fmt(DIAL_RATIO)} deg/mm offset={fmt(DIAL_OFFSET)} deg

  config default start {{ }}
  config three_turns {{ turn = 1080 deg }}
  config reverse {{ turn = -45 deg }}
}}
"""


def rack_pinion_assembly(turn):
    a = CAsm()
    a.add("frame", FRAME_FRAMES, placement(), grounded=True)
    a.add("pinion", GEAR_FRAMES, placement([((0, 0, 1), 4)], PIVOT))
    a.add("rack", RACK_FRAMES, placement((), (-90, -20, 5)))
    a.add("dial", GEAR_FRAMES, placement([((0, 0, 1), 20)], DIAL_PIVOT))
    a.mate("spin", "revolute", "pinion.hub", "frame.pivot", drive={"angle": turn})
    a.mate("slide", "slider", "rack.guide", "frame.track", limits={"distance": (-100.0, 400.0)})
    a.mate("rp", "rack_pinion", ("slide", "distance"), ("spin", "angle"), k=RADIUS, c=0.0)
    a.mate("dial_rev", "revolute", "dial.hub", "frame.dial_pivot")
    # 2 deg/mm is (2π/180) rad/mm; the offset 10 deg in radians
    a.mate("link", "couple", ("dial_rev", "angle"), ("slide", "distance"), k=math.radians(DIAL_RATIO),
           c=math.radians(DIAL_OFFSET))
    travel = RADIUS * math.radians(turn)
    dial = DIAL_RATIO * travel + DIAL_OFFSET
    a.unwrapped = {("spin", "angle"): turn, ("dial_rev", "angle"): dial}
    fr = placement()
    poses = {"frame": fr,
             "pinion": revolute_pose(GEAR_FRAMES, "hub", place(fr, FRAME_FRAMES["pivot"]), turn),
             "rack": pose_for(RACK_FRAMES["guide"], joint_frame("slider", place(fr, FRAME_FRAMES["track"]),
                                                                  {"distance": travel})),
             "dial": revolute_pose(GEAR_FRAMES, "hub", place(fr, FRAME_FRAMES["dial_pivot"]), dial)}
    # the contact point of the pinion (its bottom, on the rack's pitch line) moves with the rack: r · θ
    if abs(poses["rack"][1][0] - (TRACK[0] + RADIUS * math.radians(turn))) > 1e-9:
        sys.exit("rack and pinion: the rack does not move by r · θ")
    a.check("asm_rack_pinion", poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    assert dof == 0 and not per and not red, (dof, per, red)
    return a, poses


def rack_pinion():
    case = "asm_rack_pinion"
    files = {"frame": "parts/frame.tcad", "pinion": "parts/gear.tcad", "rack": "parts/rack.tcad",
             "dial": "parts/gear.tcad"}

    def result(turn):
        a, poses = rack_pinion_assembly(turn)
        return {"instances": instances_json(a, poses, files), "joints": joints_json(a, poses),
                "active": a.active(poses)}

    base = result(90.0)
    expected = {
        "note": "A pinion (r 20 mm, on a revolute driven by `turn`) drives a rack on a slider along +X: "
                "`rack_pinion` makes the rack's travel 20 mm times the pinion's angle in radians. A dial "
                "follows the rack: `couple(dial_rev.angle, slide.distance) ratio=2 deg/mm offset=10 deg`, a "
                "linear-to-rotary coupling. The pinion's and the dial's angles are unwrapped: "
                "`three_turns` turns the pinion 1080 deg, moves the rack 376.99 mm and turns the dial "
                "763.98 deg (spec/assembly.md § Couplings).",
        "codes": [],
        "info": ["I6203"] if base["active"] else [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["start", "three_turns", "reverse"],
        "configs": {"start": result(90.0), "three_turns": result(1080.0), "reverse": result(-45.0)},
    }
    bundle(case, {"parts/frame.tcad": FRAME, "parts/gear.tcad": GEAR, "parts/rack.tcad": RACK,
                  f"assemblies/{case}.tcad": RACK_PINION}, f"assemblies/{case}.tcad", expected)


# --- 3. asm_lead_screw: a nut on a lead screw through ten turns ------------------------------------------

BASE = """tcad 0.2

part base "Screw base" {
  sketch s on plane.XY {
    rect r corner=(-30 mm, -30 mm) w=60 mm h=60 mm
  }
  extrude body from s.r distance=10 mm

  connector bore origin=(0 mm, 0 mm, 10 mm) z=+Z
}
"""
BASE_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "bore": frame([0, 0, 10], [0, 0, 1])}
NUT = """tcad 0.2

part nut "Nut" {
  sketch s on plane.XY {
    rect r corner=(-12 mm, -12 mm) w=24 mm h=24 mm
  }
  extrude body from s.r distance=8 mm

  connector thread origin=(0 mm, 0 mm, 0 mm) z=+Z
}
"""
NUT_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "thread": frame([0, 0, 0], [0, 0, 1])}

LEAD_SCREW = """tcad 0.2

assembly asm_lead_screw "Nut on a lead screw" {
  param lead = 5 mm
  param spin = 1800 deg doc "The nut's angle: five turns"

  instance base = part("../parts/base.tcad")
  instance nut = part("../parts/nut.tcad") at=(1 mm, -1 mm, 30 mm) rotate=[(+Z, 15 deg)]

  ground base

  mate lift cylindrical(nut.thread, base.bore) drive_angle=spin min_angle=0 deg max_angle=7200 deg
  mate pitch screw(lift) lead=lead

  config default start { }
  config ten { spin = 3600 deg }
  config left { lead = -5 mm }
}
"""


def lead_screw_assembly(spin, lead=5.0):
    a = CAsm()
    a.add("base", BASE_FRAMES, placement(), grounded=True)
    a.add("nut", NUT_FRAMES, placement([((0, 0, 1), 15)], (1, -1, 30)))
    a.mate("lift", "cylindrical", "nut.thread", "base.bore", drive={"angle": spin},
           limits={"angle": (0.0, 7200.0)})
    a.mate("pitch", "screw", ("lift", "distance"), ("lift", "angle"), k=lead / (2 * math.pi), c=0.0)
    a.unwrapped = {("lift", "angle"): spin}
    travel = lead * spin / 360.0
    poses = {"base": placement(),
             "nut": pose_for(NUT_FRAMES["thread"], joint_frame("cylindrical", place(placement(), BASE_FRAMES["bore"]),
                                                               {"distance": travel, "angle": spin}))}
    a.check("asm_lead_screw", poses)
    if abs(a.coords(poses, "lift")["distance"] - travel) > 1e-9:
        sys.exit("lead screw: the travel is not lead times turns")
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    assert dof == 0 and not per and not red, (dof, per, red)
    return a, poses


def lead_screw():
    case = "asm_lead_screw"
    files = {"base": "parts/base.tcad", "nut": "parts/nut.tcad"}

    def result(spin, lead=5.0):
        a, poses = lead_screw_assembly(spin, lead)
        return {"instances": instances_json(a, poses, files), "joints": joints_json(a, poses),
                "active": a.active(poses)}

    base = result(1800.0)
    expected = {
        "note": "A nut on a cylindrical joint about the base's +Z, its angle driven by `spin`, and a "
                "`screw` with a lead of 5 mm: five turns (1800 deg) lift it 25 mm, `ten` turns 50 mm. The "
                "angle is unwrapped, so its drive is not taken modulo 360 deg and its limits (0 to 7200 "
                "deg) may be twenty turns apart. `left` makes the lead -5 mm, a left-hand thread: the nut "
                "goes down 25 mm; it changes a parameter that is not a drive, so it is not a pose. `sweep` "
                "turns the nut from 0 to 3600 deg in 4 steps; at 0 deg the angle is at its minimum (I6203).",
        "codes": [],
        "info": ["I6203"] if base["active"] else [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["start", "ten"],
        "configs": {"start": result(1800.0), "ten": result(3600.0), "left": result(1800.0, -5.0)},
        "sweep": {"param": "spin", "from": 0.0, "to": 3600.0, "steps": 4,
                  "results": [{"value": 900.0 * k, **result(900.0 * k)} for k in range(5)]},
    }
    bundle(case, {"parts/base.tcad": BASE, "parts/nut.tcad": NUT, f"assemblies/{case}.tcad": LEAD_SCREW},
           f"assemblies/{case}.tcad", expected)


# --- 4. asm_gear_free: a free gear pair, and a coupling it already has --------------------------------

GEAR_FREE = f"""tcad 0.2

assembly asm_gear_free "A free gear pair" {{
  instance plate = part("../parts/plate.tcad")
  instance a = part("../parts/gear.tcad") at=(0 mm, 0 mm, 5 mm) rotate=[(+Z, 10 deg)]
  instance b = part("../parts/gear.tcad") at=(60 mm, 0 mm, 5 mm) rotate=[(+Z, -5 deg)] {{ r = 40 mm }}

  ground plate

  mate a_rev revolute(a.hub, plate.p1)
  mate b_rev revolute(b.hub, plate.p2)
  mate mesh gear(b_rev, a_rev) = 0.5 opposed
  mate again couple(a_rev, b_rev) ratio=-2
}}
"""


def gear_free():
    case = "asm_gear_free"
    a = CAsm()
    a.add("plate", PLATE_FRAMES, placement(), grounded=True)
    a.add("a", GEAR_FRAMES, placement([((0, 0, 1), 10)], P1))
    a.add("b", GEAR_FRAMES, placement([((0, 0, 1), -5)], P2))
    a.mate("a_rev", "revolute", "a.hub", "plate.p1")
    a.mate("b_rev", "revolute", "b.hub", "plate.p2")
    a.mate("mesh", "gear", ("b_rev", "angle"), ("a_rev", "angle"), k=-0.5, c=0.0)
    a.mate("again", "couple", ("a_rev", "angle"), ("b_rev", "angle"), k=-2.0, c=0.0)
    a.unwrapped = {("a_rev", "angle"): 10.0, ("b_rev", "angle"): -5.0}
    # the start holds every mate (b = -0.5 a), so the nearest solution is the start
    poses = {n: a.inst[n][1] for n in a.inst}
    a.check(case, poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    if (dof, red) != (1, ["again"]):
        sys.exit(f"{case}: dof {dof}, redundant {red}")
    expected = {
        "note": "Two gears on revolutes (r 20 and 40 mm); nothing is driven. `mesh` turns `b` by -0.5 "
                "times `a`, so the pair keeps one rotation, shared by both gears (I6201: each has 1 "
                "rotation). The start already holds the coupling (a at 10 deg, b at -5 deg), so the gears "
                "stay where they start, and the unwrapped angles start in their windows. `again` says the "
                "same as `mesh` (a = -2 b): W6103.",
        "codes": ["W6103"],
        "info": ["I6201"],
        "fails": False,
        "dof": dof,
        "free": per,
        "instances": instances_json(a, poses, {"plate": "parts/plate.tcad", "a": "parts/gear.tcad",
                                               "b": "parts/gear.tcad"}),
        "joints": joints_json(a, poses),
    }
    bundle(case, {"parts/plate.tcad": PLATE, "parts/gear.tcad": GEAR, f"assemblies/{case}.tcad": GEAR_FREE},
           f"assemblies/{case}.tcad", expected)


# --- 5. errors -------------------------------------------------------------------------------------------

JOINT_LINES = {
    "ja": "  mate ja revolute(a.origin, base.top)\n",
    "jb": "  mate jb revolute(b.origin, base.top)\n",
    "js": "  mate js slider(b.origin, base.top)\n",
    "jc": "  mate jc cylindrical(b.origin, base.top)\n",
}


def three_slabs(name, body):
    return (f"tcad 0.2\n\nassembly {name} \"Invalid\" {{\n"
            "  instance base = part(\"../parts/slab.tcad\")\n"
            "  instance a = part(\"../parts/slab.tcad\") at=(0 mm, 0 mm, 10 mm)\n"
            "  instance b = part(\"../parts/slab.tcad\") at=(0 mm, 0 mm, 10 mm)\n\n  ground base\n\n"
            + body + "}\n")


def diagnostics():
    J = JOINT_LINES
    cases = [
        ("asm_err_coupling_unknown", ["E6001"], J["ja"] + "  mate g gear(ja, nope) = 2\n",
         "`nope` is no mate of the assembly."),
        ("asm_err_coupling_kind", ["E6101"], J["ja"] + J["js"] + "  mate g gear(ja, js) = 2\n",
         "A slider has no angle, so it cannot be geared; the message lists its coordinate `distance`."),
        ("asm_err_coupling_classic", ["E6101"],
         J["ja"] + "  mate seat coincident(b.bottom, base.top)\n  mate g gear(ja, seat) = 2\n",
         "`seat` is a classic mate, not a joint."),
        ("asm_err_coupling_bare", ["E6101"], J["ja"] + J["jc"] + "  mate c couple(jc, ja) ratio=2\n",
         "`jc` is cylindrical, with two coordinates: `couple` must name one (`jc.angle`)."),
        ("asm_err_coupling_coordinate", ["E6101"], J["ja"] + J["jb"] + "  mate c couple(ja.distance, jb) ratio=2\n",
         "A revolute has no coordinate `distance`."),
        ("asm_err_coupling_screw", ["E6101"], J["ja"] + "  mate s screw(ja) lead=5 mm\n",
         "`screw` takes a cylindrical joint, whose distance and angle it relates."),
        ("asm_err_coupling_value", ["E5001"], J["ja"] + J["jb"] + "  mate g gear(ja, jb)\n",
         "`gear` needs its ratio: `= 2`."),
        ("asm_err_coupling_zero", ["E5001"], J["ja"] + J["jb"] + "  mate g gear(ja, jb) = 0\n",
         "A ratio of 0 would hold the first joint still: drive it instead."),
        ("asm_err_coupling_same", ["E5001"], J["ja"] + "  mate c couple(ja.angle, ja) ratio=2\n",
         "Both arguments are the same coordinate."),
        ("asm_err_coupling_radius", ["E5001"], J["ja"] + J["js"] + "  mate rp rack_pinion(ja, js) radius=0 mm\n",
         "A rack and pinion needs a positive radius."),
        ("asm_err_coupling_lead", ["E5001"], J["jc"] + "  mate s screw(jc)\n",
         "`screw` needs its lead: `lead=5 mm`."),
        ("asm_err_coupling_drive", ["E5001"], J["ja"] + J["jb"] + "  mate g gear(ja, jb) = 2 drive=10 deg\n",
         "`drive=` belongs to joints; a coupling has no coordinate."),
        ("asm_err_coupling_dimension", ["E2202"], J["ja"] + J["js"] + "  mate c couple(js, ja) ratio=2\n",
         "A distance coupled to an angle needs a ratio in length per angle (`2 mm/deg`), not a number."),
        ("asm_err_coupling_conflict", ["E6102"],
         "  mate ja revolute(a.origin, base.top) drive=10 deg\n"
         "  mate jb revolute(b.origin, base.top) drive=10 deg\n"
         "  mate g gear(jb, ja) = 2\n",
         "Both gears are driven to 10 deg, but `g` needs `jb` at twice `ja`: the minimal set is all three "
         "(`g` the primary location)."),
    ]
    for name, codes, body, note in cases:
        expected = {"codes": codes, "fails": True, "note": note}
        if name == "asm_err_coupling_conflict":
            expected["conflict"] = ["ja", "jb", "g"]
        bundle(name, {SLAB_FILE: SLAB, f"assemblies/{name}.tcad": three_slabs(name, body)},
               f"assemblies/{name}.tcad", expected)


def main():
    gear_train()
    rack_pinion()
    lead_screw()
    gear_free()
    diagnostics()


if __name__ == "__main__":
    main()
