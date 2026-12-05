#!/usr/bin/env python3
"""Corpus cases for instance patterns and mirrored instances (spec/assembly.md § Repetition and
variation; issue #40).

The seeds are placed by fastened mates in closed form and every mate is checked at the expected poses.
The copies are then built by the rules of the section and checked independently of that construction:

- a copy that follows a connector must satisfy the seed's mates with their argument re-bound to the
  connector's `k`-th instance (the residuals of the re-bound mates are zero);
- a linear copy's points are the seed's moved by `(k - 1) * spacing` along the direction, and a
  circular copy's points keep their distance to the axis and their height along it and are turned by
  the step about it (checked point by point with Rodrigues' formula on the copy's frame);
- a mirror copy's frame is the seed's reflected point by point (`p - 2 ((p - o) . n) n`), so its
  transform has determinant -1;
- an opposite-hand part's every connector lands on the seed's connector of that name, reflected and
  with x reversed (no `W6015`), except in the mismatch case, where exactly one is off by 1 mm.

Usage: python3 corpus/tools/gen_patterns.py   (needs numpy; no build123d)
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_joints import JAsm  # noqa: E402
from gen_mates import KNOB, KNOB_FRAMES, SLAB, SLAB_FRAMES, as_json, frame, place, placement, pose_for, primitive, rot  # noqa: E402,E501

def target(fb, rotate=0.0, offset=(0, 0, 0)):
    """Where `fastened(a, b) rotate= offset=` puts a's frame, given b's frame."""
    o = fb[0] + offset[0] * fb[1] + offset[1] * fb[2] + offset[2] * fb[3]
    c, s = math.cos(math.radians(rotate)), math.sin(math.radians(rotate))
    return frame(o, fb[3], c * fb[1] + s * fb[2])


class PAsm(JAsm):
    """Mates whose connector names contain dots (`seat.i3`, `side.m2`)."""

    def body_of(self, text):
        # the longest instance name that starts the path (`arm.plate` before `arm`)
        return max((n for n in self.inst if text.startswith(n + ".")), key=len)

    def ref(self, poses, text, kind):
        # the longest instance name that starts the path (`clamp.base` before `clamp`)
        name = max((n for n in self.inst if text.startswith(n + ".")), key=len)
        rest = text[len(name) + 1:]
        frames = self.inst[name][0]
        if rest in frames:
            return primitive(place(poses[name], frames[rest]), None)
        head, suffix = rest.rsplit(".", 1)
        return primitive(place(poses[name], frames[head]), suffix)


def compose(a, b):
    return a[0] @ b[0], a[0] @ b[1] + a[1]


def inverse(p):
    return p[0].T, -p[0].T @ p[1]


def frame_pose(f):
    """The rigid motion that takes the assembly frame to `f`."""
    return np.column_stack([f[1], f[2], f[3]]), np.asarray(f[0], float)


def follow(seed, f1, fk):
    """The pose of a copy that follows the connector from instance `f1` to `fk`: F_k F_1^-1 P."""
    return compose(frame_pose(fk), compose(inverse(frame_pose(f1)), seed))


def same_pose(case, a, b, tol=1e-9):
    if np.max(np.abs(a[0] - b[0])) > tol or np.max(np.abs(a[1] - b[1])) > tol:
        sys.exit(f"{case}: poses differ:\n{a}\n{b}")


def entry(file, pose, config=None, mirrored=False):
    out = {"file": file, "config": config, **as_json(pose)}
    if mirrored:
        out["mirrored"] = True
    return out


# --- parts ---------------------------------------------------------------------------------------

FLANGE = """tcad 0.2

part bolt_flange "Flange with six bolt holes" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=60 mm
  }
  extrude disc from s.c distance=10 mm
  hole bore on=disc.cap_end at=(0 mm, 0 mm) d=30 mm end=through_all
  hole bolt on=disc.cap_end at=(45 mm, 0 mm) d=10 mm end=through_all
  circular_pattern bolts of=bolt axis=axis.Z count=6

  connector seat from=bolts
}
"""


def bolt_circle(k):
    a = math.radians(60 * (k - 1))
    return frame([45 * math.cos(a), 45 * math.sin(a), 10], [0, 0, 1])


FLANGE_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]),
                 **{f"seat.i{k}": bolt_circle(k) for k in range(1, 7)}}

BOLT = """tcad 0.2

part bolt "Bolt M10 x 30" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=5 mm
  }
  extrude shank from s.c distance=30 mm
  sketch h on shank.cap_end {
    circle c center=(0 mm, 0 mm) r=8 mm
  }
  extrude head from h.c distance=6 mm

  connector under_head origin=(0 mm, 0 mm, 30 mm) z=+Z
}
"""

BOLT_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "under_head": frame([0, 0, 30], [0, 0, 1])}

WASHER = """tcad 0.2

part washer "Washer 10.5 x 18 x 2" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=9 mm
  }
  extrude ring from s.c distance=2 mm
  hole bore on=ring.cap_end at=(0 mm, 0 mm) d=10.5 mm end=through_all

  connector bottom origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector top origin=ring.cap_end z=ring.cap_end
}
"""

WASHER_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "bottom": frame([0, 0, 0], [0, 0, 1]),
                 "top": frame([0, 0, 2], [0, 0, 1])}

# con_mirror_holes: four top holes from two mirrors (v4.m1.m1 ... v4.m2.m2) and two side holes
BLOCK = """tcad 0.2

part block "Block with mirrored holes" {
  sketch s on plane.XY {
    rect r corner=(-30 mm, -20 mm) w=60 mm h=40 mm
  }
  extrude plate from s.r distance=20 mm
  hole v on=plate.cap_end at=(20 mm, 10 mm) d=6 mm end=through_all
  mirror vx of=v plane=plane.YZ
  mirror vxy of=vx plane=plane.XZ
  hole sp on=plate.side(s.r.right) at=(0 mm, 10 mm) d=5 mm depth=8 mm
  mirror sm of=sp plane=plane.YZ

  connector v4 from=vxy
  connector side from=sm
}
"""

BLOCK_FRAMES = {
    "origin": frame([0, 0, 0], [0, 0, 1]),
    "v4.m1.m1": frame([20, 10, 20], [0, 0, 1]),
    "v4.m1.m2": frame([-20, 10, 20], [0, 0, 1]),
    "v4.m2.m1": frame([20, -10, 20], [0, 0, 1]),
    "v4.m2.m2": frame([-20, -10, 20], [0, 0, 1]),
    "side.m1": frame([30, 0, 10], [1, 0, 0]),
    "side.m2": frame([-30, 0, 10], [-1, 0, 0]),
}

PIN = """tcad 0.2

part pin "Pin 5 x 20" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=2.5 mm
  }
  extrude body from s.c distance=20 mm

  connector end origin=(0 mm, 0 mm, 0 mm) z=-Z
}
"""

PIN_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "end": frame([0, 0, 0], [0, 0, -1])}

# --- 1. asm_bolted_flange ------------------------------------------------------------------------

BOLTED = """tcad 0.2

assembly asm_bolted_flange "Bolts following the holes of a flange and of a block" {
  instance plate = part("../parts/flange.tcad") at=(0 mm, 0 mm, 100 mm) rotate=[(+X, 20 deg)]
  instance washer = part("../parts/washer.tcad")
  instance bolt = part("../parts/bolt.tcad")
  instance block = part("../parts/block.tcad") at=(200 mm, 0 mm, 0 mm) rotate=[(+Z, 30 deg)]
  instance stud = part("../parts/pin.tcad")
  instance side_pin = part("../parts/pin.tcad")

  ground plate
  ground block

  mate washer_on fastened(washer.bottom, plate.seat.i1)
  mate bolt_in fastened(bolt.under_head, washer.top) rotate=30 deg
  mate stud_in fastened(stud.end, block.v4.m1.m1)
  mate side_in fastened(side_pin.end, block.side.m1) rotate=90 deg

  pattern bolts of=[washer, bolt] follow=plate.seat skip=[4]
  pattern studs of=[stud] follow=block.v4
  pattern side_pins of=[side_pin] follow=block.side

  tag third_bolt = bolts.i3.bolt.under_head
}
"""


def bolted_flange():
    case = "asm_bolted_flange"
    a = PAsm()
    flange = placement([((1, 0, 0), 20)], (0, 0, 100))
    block = placement([((0, 0, 1), 30)], (200, 0, 0))
    a.add("plate", FLANGE_FRAMES, flange, grounded=True)
    a.add("block", BLOCK_FRAMES, block, grounded=True)
    poses = {"plate": flange, "block": block}
    poses["washer"] = pose_for(WASHER_FRAMES["bottom"], place(flange, FLANGE_FRAMES["seat.i1"]))
    poses["bolt"] = pose_for(BOLT_FRAMES["under_head"],
                             target(place(poses["washer"], WASHER_FRAMES["top"]), rotate=30))
    poses["stud"] = pose_for(PIN_FRAMES["end"], place(block, BLOCK_FRAMES["v4.m1.m1"]))
    poses["side_pin"] = pose_for(PIN_FRAMES["end"], target(place(block, BLOCK_FRAMES["side.m1"]), rotate=90))
    for n, fr in (("washer", WASHER_FRAMES), ("bolt", BOLT_FRAMES), ("stud", PIN_FRAMES),
                  ("side_pin", PIN_FRAMES)):
        a.add(n, fr, poses[n])
    a.mate("washer_on", "fastened", "washer.bottom", "plate.seat.i1")
    a.mate("bolt_in", "fastened", "bolt.under_head", "washer.top", rotate=30)
    a.mate("stud_in", "fastened", "stud.end", "block.v4.m1.m1")
    a.mate("side_in", "fastened", "side_pin.end", "block.side.m1", rotate=90)
    a.check(case, poses)
    dof, per = a.freedom(poses)
    assert dof == 0 and not per and not a.redundant(poses), (dof, per)

    files = {"plate": "parts/flange.tcad", "washer": "parts/washer.tcad", "bolt": "parts/bolt.tcad",
             "block": "parts/block.tcad", "stud": "parts/pin.tcad", "side_pin": "parts/pin.tcad"}
    inst = {n: entry(files[n], poses[n]) for n in files}

    def copies(pattern, seeds, part, conn, order, skip=()):
        f1 = place(poses[part], a.inst[part][0][f"{conn}.{order[0]}"])
        for k, suffix in enumerate(order, start=1):
            if k == 1 or k in skip:
                continue
            fk = place(poses[part], a.inst[part][0][f"{conn}.{suffix}"])
            copy = {s: follow(poses[s], f1, fk) for s in seeds}
            # independent check: the seed's mates, re-bound to instance k, hold for the copy
            check = PAsm()
            check.inst = dict(a.inst)
            for s in seeds:
                check.inst[s] = [a.inst[s][0], copy[s], False]
            for m in a.mates:
                name, kind, ra, rb, kw = m
                if ra.split(".")[0] in seeds:
                    check.mate(name, kind, ra, rb.replace(f"{part}.{conn}.{order[0]}", f"{part}.{conn}.{suffix}"),
                               **kw)
            check.check(f"{case} {pattern}.i{k}", {**poses, **copy})
            for s in seeds:
                inst[f"{pattern}.i{k}.{s}"] = entry(files[s], copy[s])
        return inst

    copies("bolts", ["washer", "bolt"], "plate", "seat", [f"i{k}" for k in range(1, 7)], skip=(4,))
    copies("studs", ["stud"], "block", "v4", ["m1.m1", "m1.m2", "m2.m1", "m2.m2"])
    copies("side_pins", ["side_pin"], "block", "side", ["m1", "m2"])
    third = place(compose(frame_pose(place(flange, FLANGE_FRAMES["seat.i3"])),
                          compose(inverse(frame_pose(place(flange, FLANGE_FRAMES["seat.i1"]))), poses["bolt"])),
                  BOLT_FRAMES["under_head"])
    refs = {"third_bolt": as_json(frame_pose(third))}
    expected = {
        "note": "A washer and a bolt are fastened in the first hole of a tilted flange and follow its six "
                "holes, the fourth skipped; a stud follows four holes made by two nested mirrors "
                "(connector order m1.m1, m1.m2, m2.m1, m2.m2), and a pin follows two side holes, the "
                "second turned a half turn. Copies are placed from the solved seed and add no degrees "
                "of freedom; a tag names a copy.",
        "codes": [],
        "fails": False,
        "dof": 0,
        "free": {},
        "info": [],
        "instances": inst,
        "references": refs,
    }
    bundle(case, {"parts/flange.tcad": FLANGE, "parts/washer.tcad": WASHER, "parts/bolt.tcad": BOLT,
                  "parts/block.tcad": BLOCK, "parts/pin.tcad": PIN, f"assemblies/{case}.tcad": BOLTED},
           f"assemblies/{case}.tcad", expected)


# --- 2. asm_instance_patterns --------------------------------------------------------------------

HUB = """tcad 0.2

part hub "Hub" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=20 mm
  }
  extrude disc from s.c distance=10 mm

  connector bore origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector rim origin=(20 mm, 0 mm, 5 mm) z=+X
  connector rim_low origin=(20 mm, 0 mm, 2 mm) z=+X
}
"""

HUB_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "bore": frame([0, 0, 0], [0, 0, 1]),
              "rim": frame([20, 0, 5], [1, 0, 0]), "rim_low": frame([20, 0, 2], [1, 0, 0])}

CLAMP = """tcad 0.2

assembly clamp "Two slabs" {
  instance base = part("../parts/slab.tcad")
  instance jaw = part("../parts/slab.tcad") at=(0 mm, 0 mm, 10 mm)

  ground base
}
"""

PATTERNS = """tcad 0.2

assembly asm_instance_patterns "Linear and circular instance patterns" {
  instance hub = part("../parts/hub.tcad") at=(0 mm, 0 mm, 50 mm) rotate=[(+X, 30 deg)]
  instance spoke = part("../parts/knob.tcad")
  instance arm = part("../parts/knob.tcad")
  instance rail = part("../parts/slab.tcad") at=(0 mm, -100 mm, 0 mm)
  instance clamp = assembly("clamp.tcad")

  ground hub
  ground rail

  mate spoke_on fastened(spoke.origin, hub.rim)
  mate arm_on fastened(arm.origin, hub.rim_low) rotate=90 deg
  mate clamp_on fastened(clamp.base.bottom, rail.top) offset=(0 mm, 0 mm, 5 mm)

  pattern spokes of=[spoke] axis=hub.bore count=6
  pattern arms of=[arm] axis=hub.bore count=3 angle=90 deg
  pattern rails of=[rail] dir=+Y count=4 spacing=50 mm skip=[3]
  pattern clamps of=[clamp] dir=hub.bore.x count=3 spacing=60 mm
}
"""


def turn_about(case, pose, o, w, deg, frames):
    """The pose turned about the line (o, w) by deg, checked point by point by Rodrigues' formula."""
    r = rot(w, deg)
    out = (r @ pose[0], r @ (pose[1] - o) + o)
    w = np.asarray(w, float) / np.linalg.norm(w)
    th = math.radians(deg)
    for f in frames.values():
        p = place(pose, f)[0] - o
        q = (p * math.cos(th) + np.cross(w, p) * math.sin(th) + w * np.dot(w, p) * (1 - math.cos(th))) + o
        if np.linalg.norm(place(out, f)[0] - q) > 1e-9:
            sys.exit(f"{case}: a turned point is off")
    return out


def moved(pose, v):
    return pose[0], pose[1] + np.asarray(v, float)


def instance_patterns():
    case = "asm_instance_patterns"
    a = PAsm()
    hub = placement([((1, 0, 0), 30)], (0, 0, 50))
    rail = placement((), (0, -100, 0))
    a.add("hub", HUB_FRAMES, hub, grounded=True)
    a.add("rail", SLAB_FRAMES, rail, grounded=True)
    poses = {"hub": hub, "rail": rail}
    poses["spoke"] = pose_for(KNOB_FRAMES["origin"], place(hub, HUB_FRAMES["rim"]))
    poses["arm"] = pose_for(KNOB_FRAMES["origin"], target(place(hub, HUB_FRAMES["rim_low"]), rotate=90))
    base_frames = SLAB_FRAMES
    poses["clamp.base"] = pose_for(base_frames["bottom"], target(place(rail, SLAB_FRAMES["top"]), offset=(0, 0, 5)))
    # the clamp's own frame: its base is grounded at the origin, so the clamp sits where its base does
    poses["clamp"] = poses["clamp.base"]
    poses["clamp.jaw"] = compose(poses["clamp"], placement((), (0, 0, 10)))
    a.add("spoke", KNOB_FRAMES, poses["spoke"])
    a.add("arm", KNOB_FRAMES, poses["arm"])
    # the clamp moves as one body; its base sits at the clamp's origin
    a.add("clamp", {f"base.{c}": f for c, f in base_frames.items()}, poses["clamp"])
    a.mate("spoke_on", "fastened", "spoke.origin", "hub.rim")
    a.mate("arm_on", "fastened", "arm.origin", "hub.rim_low", rotate=90)
    a.mate("clamp_on", "fastened", "clamp.base.bottom", "rail.top", offset=(0, 0, 5))
    a.check(case, poses)
    dof, per = a.freedom(poses)
    assert dof == 0 and not per and not a.redundant(poses), (dof, per)

    files = {"hub": "parts/hub.tcad", "spoke": "parts/knob.tcad", "arm": "parts/knob.tcad",
             "rail": "parts/slab.tcad", "clamp": "assemblies/clamp.tcad",
             "clamp.base": "parts/slab.tcad", "clamp.jaw": "parts/slab.tcad"}
    inst = {n: entry(files[n], poses[n]) for n in files}
    bore = place(hub, HUB_FRAMES["bore"])
    for k in range(2, 7):
        inst[f"spokes.i{k}.spoke"] = entry(files["spoke"], turn_about(case, poses["spoke"], bore[0], bore[3],
                                                                      60 * (k - 1), KNOB_FRAMES))
    for k in range(2, 4):
        inst[f"arms.i{k}.arm"] = entry(files["arm"], turn_about(case, poses["arm"], bore[0], bore[3],
                                                                45 * (k - 1), KNOB_FRAMES))
    for k in (2, 4):
        inst[f"rails.i{k}.rail"] = entry(files["rail"], moved(rail, (0, 50 * (k - 1), 0)))
    for k in range(2, 4):
        v = 60 * (k - 1) * bore[1]
        for n in ("clamp", "clamp.base", "clamp.jaw"):
            inst[f"clamps.i{k}.{n}"] = entry(files[n], moved(poses[n], v))
    expected = {
        "note": "Six spokes about a tilted hub's bore (360 deg in six steps), three arms over 90 deg (45 deg "
                "steps, the last at 90 deg), rails along +Y with the third skipped, and a rigid "
                "sub-assembly patterned along the hub's x axis, its nested instances named through the "
                "copy. Copies are placed from the solved seed and add no degrees of freedom.",
        "codes": [],
        "fails": False,
        "dof": 0,
        "free": {},
        "info": [],
        "instances": inst,
    }
    bundle(case, {"parts/hub.tcad": HUB, "parts/knob.tcad": KNOB, "parts/slab.tcad": SLAB,
                  "assemblies/clamp.tcad": CLAMP, f"assemblies/{case}.tcad": PATTERNS},
           f"assemblies/{case}.tcad", expected)


# --- 3. asm_mirror -------------------------------------------------------------------------------

BRACKET = """tcad 0.2

part bracket_lh "Bracket, left hand" {
  sketch s on plane.XY {
    rect r corner=(0 mm, 0 mm) w=40 mm h=20 mm
  }
  extrude plate from s.r distance=5 mm
  hole fix on=plate.cap_end at=(30 mm, 10 mm) d=6 mm end=through_all

  connector mount origin=(0 mm, 0 mm, 0 mm) z=-Z
  connector fix_c from=fix
}
"""


def bracket_rh(dx=0.0):
    return f"""tcad 0.2

part bracket_rh "Bracket, right hand" {{
  sketch s on plane.XY {{
    rect r corner=(-40 mm, 0 mm) w=40 mm h=20 mm
  }}
  extrude plate from s.r distance=5 mm
  hole fix on=plate.cap_end at=({-30 + dx:g} mm, 10 mm) d=6 mm end=through_all

  connector mount origin=(0 mm, 0 mm, 0 mm) z=-Z
  connector fix_c from=fix
}}
"""


LH_FRAMES = {"mount": frame([0, 0, 0], [0, 0, -1]), "fix_c": frame([30, 10, 5], [0, 0, 1])}


def rh_frames(dx=0.0):
    return {"mount": frame([0, 0, 0], [0, 0, -1]), "fix_c": frame([-30 + dx, 10, 5], [0, 0, 1])}


FRAME = """tcad 0.2

part frame "Frame" {
  sketch s on plane.XY {
    rect r corner=(-100 mm, -20 mm) w=200 mm h=40 mm
  }
  extrude bar from s.r distance=10 mm

  connector mid origin=(0 mm, 0 mm, 10 mm) z=+Z
  connector left_pad origin=(-60 mm, 0 mm, 10 mm) z=+Z
  connector left_arm_seat origin=(-80 mm, 0 mm, 10 mm) z=+Z
}
"""

FRAME_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "mid": frame([0, 0, 10], [0, 0, 1]),
                "left_pad": frame([-60, 0, 10], [0, 0, 1]), "left_arm_seat": frame([-80, 0, 10], [0, 0, 1])}


def mirror_asm(name, title):
    return f"""tcad 0.2

assembly {name} "{title}" {{
  instance frame = part("../parts/frame.tcad") rotate=[(+Z, 10 deg)]
  instance left_bracket = part("../parts/bracket_lh.tcad")
  instance left_arm = part("../parts/knob.tcad")

  ground frame

  mate bracket_on fastened(left_bracket.mount, frame.left_pad) rotate=20 deg opposed
  mate arm_on fastened(left_arm.origin, frame.left_arm_seat) rotate=45 deg

  mirror_instance right_arm of=left_arm plane=frame.mid.yz
  mirror_instance right_bracket of=left_bracket plane=frame.mid.yz part=part("../parts/bracket_rh.tcad")
}}
"""


def reflect(o, n):
    """The reflection in the plane through o with unit normal n, as a pose (R, t)."""
    n = np.asarray(n, float) / np.linalg.norm(n)
    r = np.eye(3) - 2 * np.outer(n, n)
    return r, (np.eye(3) - r) @ o


def flip_x(f):
    return (f[0], -f[1], f[2], f[3])


def mirror_case(case, dx=0.0):
    a = PAsm()
    fr = placement([((0, 0, 1), 10)])
    a.add("frame", FRAME_FRAMES, fr, grounded=True)
    poses = {"frame": fr}
    pad = place(fr, FRAME_FRAMES["left_pad"])
    opposed_target = target(pad, rotate=20)
    # `opposed`: a's frame turned a half turn about its x meets b's
    fa_world = (opposed_target[0], opposed_target[1], -opposed_target[2], -opposed_target[3])
    poses["left_bracket"] = pose_for(LH_FRAMES["mount"], fa_world)
    poses["left_arm"] = pose_for(KNOB_FRAMES["origin"], target(place(fr, FRAME_FRAMES["left_arm_seat"]), rotate=45))
    a.add("left_bracket", {"origin": frame([0, 0, 0], [0, 0, 1]), **LH_FRAMES}, poses["left_bracket"])
    a.add("left_arm", KNOB_FRAMES, poses["left_arm"])
    a.mate("bracket_on", "fastened", "left_bracket.mount", "frame.left_pad", flags=("opposed",), rotate=20)
    a.mate("arm_on", "fastened", "left_arm.origin", "frame.left_arm_seat", rotate=45)
    a.check(case, poses)
    dof, per = a.freedom(poses)
    assert dof == 0 and not per and not a.redundant(poses), (dof, per)

    mid = place(fr, FRAME_FRAMES["mid"])
    m = reflect(mid[0], mid[1])          # .yz: the plane through the origin with normal x
    right_arm = compose(m, poses["left_arm"])
    assert np.linalg.det(right_arm[0]) < 0
    n = mid[1]
    for f in KNOB_FRAMES.values():       # point by point
        p = place(poses["left_arm"], f)[0]
        q = p - 2 * np.dot(p - mid[0], n) * n
        if np.linalg.norm(place(right_arm, f)[0] - q) > 1e-9:
            sys.exit(f"{case}: a reflected point is off")
    # the opposite-hand part: its first connector `mount` on the seed's reflected `mount`, x reversed
    seed_mount = flip_x(place(m, place(poses["left_bracket"], LH_FRAMES["mount"])))
    rh = rh_frames(dx)
    q_pose = pose_for(rh["mount"], seed_mount)
    assert np.linalg.det(q_pose[0]) > 0
    worst = 0.0
    for c, lf in LH_FRAMES.items():
        want = flip_x(place(m, place(poses["left_bracket"], lf)))
        got = place(q_pose, rh[c])
        worst = max(worst, max(np.linalg.norm(want[i] - got[i]) for i in range(4)))
    assert (worst > 0.5) == (dx != 0.0), worst
    inst = {
        "frame": entry("parts/frame.tcad", fr),
        "left_bracket": entry("parts/bracket_lh.tcad", poses["left_bracket"]),
        "left_arm": entry("parts/knob.tcad", poses["left_arm"]),
        "right_arm": entry("parts/knob.tcad", right_arm, mirrored=True),
        "right_bracket": entry("parts/bracket_rh.tcad", q_pose),
    }
    return inst


def mirror():
    case = "asm_mirror"
    expected = {
        "note": "A frame turned 10 deg carries a left bracket and a left arm. `right_arm` is a mirror copy "
                "of the arm in the frame's mid plane (a reflected transform, `mirrored`); `right_bracket` "
                "is the right-hand part, posed so that its `mount` lands on the left bracket's reflected "
                "`mount` with x reversed, and its other connector lands too (no W6015).",
        "codes": [],
        "fails": False,
        "dof": 0,
        "free": {},
        "info": [],
        "instances": mirror_case(case),
    }
    bundle(case, {"parts/frame.tcad": FRAME, "parts/bracket_lh.tcad": BRACKET, "parts/bracket_rh.tcad": bracket_rh(),
                  "parts/knob.tcad": KNOB, f"assemblies/{case}.tcad": mirror_asm(case, "Mirrored arm and bracket")},
           f"assemblies/{case}.tcad", expected)
    case = "asm_mirror_mismatch"
    expected = {
        "note": "The right-hand bracket's hole is 1 mm off the mirror of the left one's: the part is posed by "
                "`mount` as before, and W6015 names `fix_c`.",
        "codes": ["W6015"],
        "fails": False,
        "dof": 0,
        "free": {},
        "info": [],
        "instances": mirror_case(case, dx=1.0),
    }
    bundle(case, {"parts/frame.tcad": FRAME, "parts/bracket_lh.tcad": BRACKET,
                  "parts/bracket_rh.tcad": bracket_rh(dx=1.0), "parts/knob.tcad": KNOB,
                  f"assemblies/{case}.tcad": mirror_asm(case, "A right-hand part that does not mirror")},
           f"assemblies/{case}.tcad", expected)


# --- 4. invalid assemblies -----------------------------------------------------------------------

# --- 4. asm_flexible_pattern ---------------------------------------------------------------------

ARM = """tcad 0.2

assembly arm "A plate with pins in its holes and a mirrored knob" {
  instance plate = part("../parts/flange.tcad")
  instance pin = part("../parts/pin.tcad")
  instance knob = part("../parts/knob.tcad")

  ground plate

  mate pin_in fastened(pin.end, plate.seat.i1)
  mate knob_on fastened(knob.origin, plate.seat.i2) rotate=30 deg

  pattern pins of=[pin] follow=plate.seat
  mirror_instance knob_rh of=knob plane=plate.origin.yz
}
"""

FLEXIBLE = """tcad 0.2

assembly asm_flexible_pattern "Copies inside a flexible sub-assembly follow the parent's solve" {
  instance hub = part("../parts/hub.tcad") at=(100 mm, 50 mm, 0 mm) rotate=[(+Y, 20 deg)]
  instance arm = assembly("arm.tcad") flexible

  ground hub

  mate arm_on fastened(arm.plate.origin, hub.bore) rotate=40 deg

  tag third_pin = arm.pins.i3.pin.end
}
"""


def flexible_pattern():
    case = "asm_flexible_pattern"
    a = PAsm()
    hub = placement([((0, 1, 0), 20)], (100, 50, 0))
    a.add("hub", HUB_FRAMES, hub, grounded=True)
    poses = {"hub": hub}
    # the flexible arm's bodies join the parent's solve; its own `ground` is released
    poses["arm.plate"] = pose_for(FLANGE_FRAMES["origin"], target(place(hub, HUB_FRAMES["bore"]), rotate=40))
    plate = poses["arm.plate"]
    poses["arm.pin"] = pose_for(PIN_FRAMES["end"], place(plate, FLANGE_FRAMES["seat.i1"]))
    poses["arm.knob"] = pose_for(KNOB_FRAMES["origin"], target(place(plate, FLANGE_FRAMES["seat.i2"]), rotate=30))
    a.add("arm.plate", FLANGE_FRAMES, plate)
    a.add("arm.pin", PIN_FRAMES, poses["arm.pin"])
    a.add("arm.knob", KNOB_FRAMES, poses["arm.knob"])
    a.mate("arm_on", "fastened", "arm.plate.origin", "hub.bore", rotate=40)
    a.mate("pin_in", "fastened", "arm.pin.end", "arm.plate.seat.i1")
    a.mate("knob_on", "fastened", "arm.knob.origin", "arm.plate.seat.i2", rotate=30)
    a.check(case, poses)
    dof, per = a.freedom(poses)
    assert dof == 0 and not per and not a.redundant(poses), (dof, per)

    files = {"hub": "parts/hub.tcad", "arm.plate": "parts/flange.tcad", "arm.pin": "parts/pin.tcad",
             "arm.knob": "parts/knob.tcad"}
    inst = {n: entry(files[n], poses[n]) for n in files}
    # a flexible sub-assembly's own frame stays where its instance places it
    inst["arm"] = entry("assemblies/arm.tcad", placement(()))
    # the pins follow the plate's holes where the parent's solve put the plate
    f1 = place(plate, FLANGE_FRAMES["seat.i1"])
    copies = {}
    for k in range(2, 7):
        fk = place(plate, FLANGE_FRAMES[f"seat.i{k}"])
        copies[k] = follow(poses["arm.pin"], f1, fk)
        # independent check: the seed's mate, re-bound to hole k, holds for the copy
        check = PAsm()
        check.inst = dict(a.inst)
        check.inst["arm.pin"] = [PIN_FRAMES, copies[k], False]
        check.mate("pin_in", "fastened", "arm.pin.end", f"arm.plate.seat.i{k}")
        check.check(f"{case} pins.i{k}", {**poses, "arm.pin": copies[k]})
        inst[f"arm.pins.i{k}.pin"] = entry(files["arm.pin"], copies[k])
    # the knob reflected in the plate's yz plane, where the parent's solve put the plate
    o = place(plate, FLANGE_FRAMES["origin"])
    m = reflect(o[0], o[1])
    knob_rh = compose(m, poses["arm.knob"])
    for f in KNOB_FRAMES.values():
        p = place(poses["arm.knob"], f)[0]
        q = p - 2 * np.dot(p - o[0], o[1]) * o[1]
        if np.linalg.norm(place(knob_rh, f)[0] - q) > 1e-9:
            sys.exit(f"{case}: a reflected point is off")
    assert np.linalg.det(knob_rh[0]) < 0
    inst["arm.knob_rh"] = entry(files["arm.knob"], knob_rh, mirrored=True)
    third = place(copies[3], PIN_FRAMES["end"])
    expected = {
        "note": "A flexible sub-assembly patterns a pin over the six holes of its plate and mirrors a knob "
                "in the plate's yz plane. The parent turns and tilts the plate; the copies are placed from "
                "the seeds where the parent's solve puts them, not where the sub-assembly's own solve "
                "did, and a tag names a copy through the sub-assembly.",
        "codes": [],
        "fails": False,
        "dof": 0,
        "free": {},
        "info": [],
        "instances": inst,
        "references": {"third_pin": as_json(frame_pose(third))},
    }
    bundle(case, {"parts/hub.tcad": HUB, "parts/flange.tcad": FLANGE, "parts/pin.tcad": PIN,
                  "parts/knob.tcad": KNOB, "assemblies/arm.tcad": ARM, f"assemblies/{case}.tcad": FLEXIBLE},
           f"assemblies/{case}.tcad", expected)


def bolted_variant(name, old, new):
    text = BOLTED.replace("asm_bolted_flange \"Bolts following the holes of a flange and of a block\"",
                          f"{name} \"Invalid\"")
    assert old in text, old
    return text.replace(old, new)


SEED = "  pattern bolts of=[washer, bolt] follow=plate.seat skip=[4]\n"


def diagnostics():
    bolted_files = {"parts/flange.tcad": FLANGE, "parts/washer.tcad": WASHER, "parts/bolt.tcad": BOLT,
                    "parts/block.tcad": BLOCK, "parts/pin.tcad": PIN}
    mirror_files = {"parts/frame.tcad": FRAME, "parts/bracket_lh.tcad": BRACKET, "parts/knob.tcad": KNOB}
    cases = [
        ("asm_err_pattern_two_kinds", ["E5001"], SEED,
         "  pattern bolts of=[washer, bolt] follow=plate.seat dir=+X skip=[4]\n",
         "A pattern takes exactly one of `follow=`, `dir=` and `axis=`."),
        ("asm_err_pattern_no_kind", ["E5001"], SEED, "  pattern bolts of=[washer, bolt] count=3\n",
         "A pattern needs one of `follow=`, `dir=` and `axis=`."),
        ("asm_err_pattern_skip_seed", ["E5001"], SEED,
         "  pattern bolts of=[washer, bolt] follow=plate.seat skip=[1]\n",
         "Copy 1 is the seed and cannot be skipped."),
        ("asm_err_pattern_skip_range", ["E5001"], SEED,
         "  pattern bolts of=[washer, bolt] follow=plate.seat skip=[7]\n",
         "The plate's connector has six instances; there is no copy 7."),
        ("asm_err_pattern_count", ["E5001"], SEED, "  pattern bolts of=[washer, bolt] dir=+X spacing=10 mm\n",
         "A linear pattern needs `count=`."),
        ("asm_err_pattern_count_type", ["E2202"], SEED,
         "  pattern bolts of=[washer, bolt] dir=+X count=2.5 spacing=10 mm\n",
         "`count` is a whole number."),
        ("asm_err_pattern_spacing", ["E2202"], SEED, "  pattern bolts of=[washer, bolt] dir=+X count=3 spacing=10\n",
         "`spacing` is a length."),
        ("asm_err_pattern_zero_dir", ["E6011"], SEED,
         "  pattern bolts of=[washer, bolt] dir=(0, 0, 0) count=3 spacing=10 mm\n",
         "A zero direction."),
        ("asm_err_pattern_axis_kind", ["E6101"], SEED,
         "  pattern bolts of=[washer, bolt] axis=plate.seat.i1.xy count=3\n",
         "`axis=` takes a line, not a plane."),
        ("asm_err_pattern_unknown_seed", ["E6001"], SEED,
         "  pattern bolts of=[washer, blot] follow=plate.seat\n",
         "There is no instance `blot` (the message suggests `bolt`)."),
        ("asm_err_pattern_unknown_connector", ["E6001"], SEED,
         "  pattern bolts of=[washer, bolt] follow=plate.sat\n",
         "The plate has no connector `sat` (the message suggests `seat`)."),
        ("asm_err_pattern_single", ["E5001"], SEED,
         "  pattern bolts of=[washer, bolt] follow=plate.origin\n",
         "`origin` is one frame: there is nothing to follow."),
        ("asm_err_pattern_twice", ["E5001"], SEED,
         SEED + "  pattern more of=[bolt] dir=+X count=2 spacing=50 mm\n",
         "`bolt` is the seed of two patterns."),
        ("asm_err_pattern_mate_copy", ["E5001"], SEED,
         SEED + "  mate extra fastened(stud.origin, bolts.i2.bolt.under_head)\n",
         "Copies are placed after the solve; a mate may not name one."),
        ("asm_err_pattern_suppress_seed", ["E5001"], "  tag third_bolt", "  config default odd { suppress bolts.i1 }\n\n  tag third_bolt",
         "`bolts.i1` is the seed: suppress `bolt` and `washer`, or skip a copy."),
    ]
    for name, codes, old, new, note in cases:
        bundle(name, {**bolted_files, f"assemblies/{name}.tcad": bolted_variant(name, old, new)},
               f"assemblies/{name}.tcad", {"codes": codes, "fails": True, "note": note})
    mcases = [
        ("asm_err_mirror_missing", ["E6013"], bracket_rh().replace("  connector fix_c from=fix\n", ""),
         "plane=frame.mid.yz", "plane=frame.mid.yz",
         "The right-hand part has no connector `fix_c`, which the left-hand part has."),
        ("asm_err_mirror_plane", ["E6101"], bracket_rh(), "mirror_instance right_arm of=left_arm plane=frame.mid.yz",
         "mirror_instance right_arm of=left_arm plane=frame.mid.z",
         "`plane=` takes a plane, not a line."),
        ("asm_err_mirror_unknown", ["E6001"], bracket_rh(), "mirror_instance right_arm of=left_arm",
         "mirror_instance right_arm of=left_amr",
         "There is no instance `left_amr` (the message suggests `left_arm`)."),
    ]
    for name, codes, rh, old, new, note in mcases:
        text = mirror_asm(name, "Invalid")
        assert old in text, old
        text = text.replace(old, new, 1)
        bundle(name, {**mirror_files, "parts/bracket_rh.tcad": rh, f"assemblies/{name}.tcad": text},
               f"assemblies/{name}.tcad", {"codes": codes, "fails": True, "note": note})


def main():
    bolted_flange()
    instance_patterns()
    mirror()
    flexible_pattern()
    diagnostics()


if __name__ == "__main__":
    main()
