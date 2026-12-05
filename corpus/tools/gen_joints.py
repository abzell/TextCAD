#!/usr/bin/env python3
"""Corpus cases for joints, their coordinates, drives, limits, poses and sweeps (spec/assembly.md
§ Joints, § Solving; issues #34 and #35).

The expected poses are built in closed form from the joints' coordinates (`F_a = F_b · J(q)`), or are
the start poses where a free joint's start already satisfies it. They are then checked independently of
that construction:

- every joint's equations ("Holds" in § Joints, written out here a second time) and every drive hold
  at the expected poses;
- every coordinate, computed from the frames with the formulas of § Joints, equals the value it was
  built from (or the expected value);
- the degrees of freedom are the rank figures of a numerical Jacobian, as for the classic mates, and
  no mate is redundant unless the case says so;
- the four-bar's output angle is Freudenstein's, computed from the link lengths alone.

Usage: python3 corpus/tools/gen_joints.py   (needs numpy; no build123d)
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_mates import (SLAB, SLAB_FRAMES, Asm, as_json, axis_text, fmt, frame, instances_json,  # noqa: E402
                       place, placement, pose_for, residual, rot)

JOINTS = ("revolute", "slider", "cylindrical", "planar", "ball", "universal", "pin_slot")
COORDS = {
    "revolute": ("angle",),
    "slider": ("distance",),
    "cylindrical": ("distance", "angle"),
    "planar": ("x", "y", "angle"),
    "ball": ("rz", "ry", "rx"),
    "universal": ("angle1", "angle2"),
    "pin_slot": ("distance", "angle"),
}
LENGTHS = ("distance", "x", "y")


def deg(r):
    return math.degrees(r)


def wrap(angle, lo=None, hi=None):
    """An angle in degrees in the coordinate's window (spec/assembly.md § Joints, Angle range)."""
    if lo is not None and hi is not None:
        m = (lo + hi) / 2
    elif lo is not None or hi is not None:
        m = lo if lo is not None else hi
    else:
        v = (angle + 180.0) % 360.0 - 180.0
        return 180.0 if v == -180.0 else v
    return (angle - (m - 180.0)) % 360.0 + (m - 180.0)


def is_flipped(kind, kw):
    """Whether a's frame is turned for `opposed` (the default of `planar`, unless `aligned`)."""
    if kind == "planar":
        return not kw.get("aligned")
    return bool(kw.get("opposed"))


def flipped(f):
    """A frame turned a half turn about its own x axis (`opposed`)."""
    return (f[0], f[1], -f[2], -f[3])


def coordinates(kind, fa, fb):
    """§ Joints, the Coordinates column, from the frames (a already turned for `opposed`)."""
    oa, xa, ya, za = fa
    ob, xb, yb, zb = fb
    p = oa - ob
    angle = deg(math.atan2(np.dot(xa, yb), np.dot(xa, xb)))
    if kind == "revolute":
        return {"angle": angle}
    if kind == "slider":
        return {"distance": float(np.dot(p, zb))}
    if kind == "cylindrical":
        return {"distance": float(np.dot(p, zb)), "angle": angle}
    if kind == "planar":
        return {"x": float(np.dot(p, xb)), "y": float(np.dot(p, yb)), "angle": angle}
    if kind == "ball":
        s = float(np.dot(xa, zb))
        if abs(s) > 1 - 1e-12:
            sys.exit("ball at its singularity: change the case")
        return {"rz": angle, "ry": deg(math.asin(-s)),
                "rx": deg(math.atan2(np.dot(ya, zb), np.dot(za, zb)))}
    if kind == "universal":
        return {"angle1": deg(math.atan2(np.dot(ya, zb), np.dot(ya, yb))),
                "angle2": deg(math.atan2(np.dot(za, xb), np.dot(xa, xb)))}
    if kind == "pin_slot":
        return {"distance": float(np.dot(p, xb)), "angle": angle}
    sys.exit(kind)


def holds(kind, fa, fb):
    """§ Joints, the Holds column, as residuals that are zero exactly when the joint holds."""
    oa, xa, ya, za = fa
    ob, xb, yb, zb = fb
    p = oa - ob

    def off_axis(u):
        return p - np.dot(p, u) * u

    if kind == "revolute":
        return np.concatenate([p, za - zb])
    if kind == "slider":
        return np.concatenate([off_axis(zb), za - zb, xa - xb])
    if kind == "cylindrical":
        return np.concatenate([off_axis(zb), za - zb])
    if kind == "planar":
        return np.concatenate([[np.dot(p, zb)], za - zb])
    if kind == "ball":
        return p
    if kind == "universal":
        return np.concatenate([p, [np.dot(ya, xb)]])
    if kind == "pin_slot":
        return np.concatenate([off_axis(xb), za - zb])
    sys.exit(kind)


def motion(kind, q):
    """§ Joints, the J column: (rotation, translation) in b's frame."""
    def rz(a):
        return rot((0, 0, 1), a)
    if kind == "revolute":
        return rz(q["angle"]), np.zeros(3)
    if kind == "slider":
        return np.eye(3), np.array([0, 0, q["distance"]], float)
    if kind == "cylindrical":
        return rz(q["angle"]), np.array([0, 0, q["distance"]], float)
    if kind == "planar":
        return rz(q["angle"]), np.array([q["x"], q["y"], 0], float)
    if kind == "ball":
        return rz(q["rz"]) @ rot((0, 1, 0), q["ry"]) @ rot((1, 0, 0), q["rx"]), np.zeros(3)
    if kind == "universal":
        return rot((1, 0, 0), q["angle1"]) @ rot((0, 1, 0), q["angle2"]), np.zeros(3)
    if kind == "pin_slot":
        return rz(q["angle"]), np.array([q["distance"], 0, 0], float)
    sys.exit(kind)


def joint_frame(kind, fb, q, opposed=False):
    """The frame of `a` that the coordinates `q` give: F_b · J (turned back for `opposed`)."""
    r, t = motion(kind, q)
    ob, xb, yb, zb = fb
    rb = np.column_stack([xb, yb, zb])
    ra = rb @ r
    if opposed:
        ra = ra @ rot((1, 0, 0), 180)
    return (ob + rb @ t, ra[:, 0], ra[:, 1], ra[:, 2])


class JAsm(Asm):
    """An assembly with joints: mates are (name, kind, a, b, kw); a joint's kw holds `opposed`,
    `drive` ({coordinate: value}) and `limits` ({coordinate: (min, max)})."""

    def frames(self, poses, name, a, b, kw):
        fa = self.ref(poses, a, "fastened")[1]
        fb = self.ref(poses, b, "fastened")[1]
        if is_flipped(self.kind_of(name), kw):
            fa = flipped(fa)
        return fa, fb

    def kind_of(self, name):
        return next(m[1] for m in self.mates if m[0] == name)

    def coords(self, poses, name):
        for n, kind, a, b, kw in self.mates:
            if n == name:
                fa, fb = self.frames(poses, n, a, b, kw)
                q = coordinates(kind, fa, fb)
                for c in q:
                    if c not in LENGTHS:
                        lo, hi = kw.get("limits", {}).get(c, (None, None))
                        q[c] = wrap(q[c], lo, hi)
                return q
        sys.exit(name)

    def mate_residuals(self, poses, mate):
        name, kind, a, b, kw = mate
        if kind not in JOINTS:
            return np.atleast_1d(residual(kind, self.ref(poses, a, kind), self.ref(poses, b, kind), **kw))
        fa, fb = self.frames(poses, name, a, b, kw)
        out = [holds(kind, fa, fb)]
        q = coordinates(kind, fa, fb)
        for c, v in kw.get("drive", {}).items():
            d = q[c] - v
            if c not in LENGTHS:
                d = math.radians((d + 180.0) % 360.0 - 180.0)
            out.append([d])
        return np.concatenate([np.atleast_1d(x) for x in out])

    def residuals(self, poses, only=None):
        out = [self.mate_residuals(poses, m) for m in self.mates if only is None or m[0] in only]
        return np.concatenate(out) if out else np.zeros(0)

    def check(self, case, poses):
        r = self.residuals(poses)
        if r.size and np.max(np.abs(r)) > 1e-9:
            sys.exit(f"{case}: a joint or mate does not hold at the expected poses: {r}")
        for name, kind, a, b, kw in self.mates:
            if kind in JOINTS:
                q = self.coords(poses, name)
                for c, (lo, hi) in kw.get("limits", {}).items():
                    if (lo is not None and q[c] < lo - 1e-9) or (hi is not None and q[c] > hi + 1e-9):
                        sys.exit(f"{case}: {name}.{c} = {q[c]} is outside its limits")

    def active(self, poses):
        """The limits the coordinates are at (I6203), as `mate.coordinate.min` or `.max`, sorted."""
        out = []
        for name, kind, a, b, kw in self.mates:
            if kind not in JOINTS:
                continue
            q = self.coords(poses, name)
            for c, (lo, hi) in kw.get("limits", {}).items():
                if lo is not None and abs(q[c] - lo) <= 1e-9:
                    out.append(f"{name}.{c}.min")
                if hi is not None and abs(q[c] - hi) <= 1e-9:
                    out.append(f"{name}.{c}.max")
        return sorted(out)

    def redundant(self, poses):
        """Mates that add no rank to the mates before them (W6103), by a numerical Jacobian."""
        free = [n for n, v in self.inst.items() if not v[2]]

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
        rows, out = np.zeros((0, n)), []
        for m in self.mates:
            cols = []
            for k in range(n):
                e = np.zeros(n)
                e[k] = h
                cols.append((self.mate_residuals(moved(e), m) - self.mate_residuals(moved(-e), m)) / (2 * h))
            block = np.array(cols).T
            before = np.linalg.matrix_rank(rows, tol=1e-7) if rows.size else 0
            rows = np.vstack([rows, block])
            if np.linalg.matrix_rank(rows, tol=1e-7) == before:
                out.append(m[0])
        return out


def joints_json(a, poses):
    return {n: {c: float(v) for c, v in a.coords(poses, n).items()} for n, kind, *_ in a.mates if kind in JOINTS}


def mm(v):
    return f"{fmt(v)} mm"


def at_text(t):
    return "(" + ", ".join(mm(round(float(c), 9)) for c in t) + ")"


def rotate_text(steps):
    return "[" + ", ".join(f"({axis_text(ax)}, {fmt(d)} deg)" for ax, d in steps) + "]"


def rotation_of(steps):
    r = np.eye(3)
    for ax, d in steps:
        r = rot(ax, d) @ r
    return r


def value_text(c, v):
    return mm(v) if c in LENGTHS else f"{fmt(v)} deg"


def joint_args(kind, kw):
    """Arguments in canonical order (spec/canonical-form.md, `mate`): drives, then minimums, then
    maximums, each in the joint's coordinate order."""
    out = []
    one = len(COORDS[kind]) == 1
    limits = kw.get("limits", {})
    for key, values in (("drive", kw.get("drive", {})),
                        ("min", {c: lo for c, (lo, _) in limits.items()}),
                        ("max", {c: hi for c, (_, hi) in limits.items()})):
        for c in COORDS[kind]:
            v = values.get(c)
            if v is not None:
                out.append(f"{key}={value_text(c, v)}" if one else f"{key}_{c}={value_text(c, v)}")
    if kw.get("opposed"):
        out.append("opposed")
    if kw.get("aligned"):
        out.append("aligned")
    return (" " + " ".join(out)) if out else ""


SLAB_FILE = "parts/slab.tcad"

# --- 1. asm_joint_kinds: every joint, driven and free ----------------------------------------------
# Driven blocks (`<kind>_d`) have every coordinate driven, so their pose is F_b · J(q) whatever the
# start; they sit on the base's east face. Free blocks (`<kind>_f`) start exactly on their joint (on the
# base's top), so the nearest solution is the start, and their coordinates are those of the start.

DRIVEN = [
    ("revolute", {"angle": 35.0}, False),
    ("revolute", {"angle": -150.0}, True),
    ("slider", {"distance": 12.5}, False),
    ("cylindrical", {"distance": -8.0, "angle": 120.0}, False),
    ("planar", {"x": 14.0, "y": -6.0, "angle": 25.0}, None),
    ("ball", {"rz": 40.0, "ry": -25.0, "rx": 60.0}, None),
    ("universal", {"angle1": 30.0, "angle2": -45.0}, None),
    ("pin_slot", {"distance": 22.0, "angle": -70.0}, False),
]

FREE = [
    ("revolute", {"angle": 50.0}, False),
    ("slider", {"distance": 17.0}, True),
    ("cylindrical", {"distance": 6.0, "angle": -30.0}, False),
    ("planar", {"x": 9.0, "y": 4.0, "angle": 160.0}, None),
    ("ball", {"rz": 30.0, "ry": 20.0, "rx": 10.0}, None),
    ("universal", {"angle1": -20.0, "angle2": 35.0}, None),
    ("pin_slot", {"distance": -11.0, "angle": 15.0}, False),
]


def name_of(kind, suffix, opposed):
    short = {"revolute": "rev", "slider": "sld", "cylindrical": "cyl", "planar": "pln", "ball": "bal",
             "universal": "uni", "pin_slot": "pin"}[kind]
    return f"{short}_{suffix}" + ("_op" if opposed else "")


def start_steps(kind, q, opposed):
    """The rotations that put a free block's origin frame on the base's top frame by `q` (the top frame
    has the assembly's axes, so the rotations of J are about +X, +Y, +Z)."""
    steps = [((1, 0, 0), 180.0)] if opposed else []
    if kind in ("revolute", "cylindrical", "planar", "pin_slot"):
        steps.append(((0, 0, 1), q["angle"]))
    elif kind == "ball":
        steps += [((1, 0, 0), q["rx"]), ((0, 1, 0), q["ry"]), ((0, 0, 1), q["rz"])]
    elif kind == "universal":
        steps += [((0, 1, 0), q["angle2"]), ((1, 0, 0), q["angle1"])]
    return steps


def flag_of(kind, opposed):
    if kind == "planar":
        return {}
    return {"opposed": True} if opposed else {}


def joint_kinds():
    case = "asm_joint_kinds"
    a = JAsm()
    a.add("base", SLAB_FRAMES, placement(), grounded=True)
    lines, mates, poses = ["  instance base = part(\"../parts/slab.tcad\")\n"], [], {"base": placement()}
    base_east = place(placement(), SLAB_FRAMES["east"])
    base_top = place(placement(), SLAB_FRAMES["top"])
    for k, (kind, q, opposed) in enumerate(DRIVEN):
        n = name_of(kind, "d", opposed)
        kw = {"drive": dict(q), **flag_of(kind, opposed)}
        target = joint_frame(kind, base_east, q, is_flipped(kind, kw))
        pose = pose_for(SLAB_FRAMES["origin"], target)
        # start: near the solution, moved a few mm and turned a few degrees
        start_t = pose[1] + np.array([3.0, -2.0, 4.0])
        w = rot_vector(pose[0])
        steps = [(tuple(round(float(c), 2) for c in w[0]), round(w[1]) + 4.0)] if w[1] > 1e-9 else \
            [((0, 0, 1), 4.0)]
        a.add(n, SLAB_FRAMES, (rotation_of(steps), start_t))
        a.mate(n + "_j", kind, f"{n}.origin", "base.east", **kw)
        lines.append(f"  instance {n} = part(\"../parts/slab.tcad\") at={at_text(start_t)}"
                     f" rotate={rotate_text(steps)}\n")
        mates.append(f"  mate {n}_j {kind}({n}.origin, base.east){joint_args(kind, kw)}\n")
        poses[n] = pose
    for kind, q, opposed in FREE:
        n = name_of(kind, "f", opposed)
        kw = flag_of(kind, opposed)
        target = joint_frame(kind, base_top, q, is_flipped(kind, kw))
        steps = start_steps(kind, q, is_flipped(kind, kw))
        pose = (rotation_of(steps), target[0])
        if np.max(np.abs(pose[0] - pose_for(SLAB_FRAMES["origin"], target)[0])) > 1e-12:
            sys.exit(f"{case}: start rotations of {n} do not give its frame")
        a.add(n, SLAB_FRAMES, pose)
        a.mate(n + "_j", kind, f"{n}.origin", "base.top", **kw)
        lines.append(f"  instance {n} = part(\"../parts/slab.tcad\") at={at_text(pose[1])}"
                     f" rotate={rotate_text(steps)}\n")
        mates.append(f"  mate {n}_j {kind}({n}.origin, base.top){joint_args(kind, kw)}\n")
        poses[n] = pose
    a.check(case, poses)
    joints = joints_json(a, poses)
    for kind, q, opposed in DRIVEN:
        got = joints[name_of(kind, "d", opposed) + "_j"]
        if any(abs(got[c] - wrap(v) if c not in LENGTHS else got[c] - v) > 1e-9 for c, v in q.items()):
            sys.exit(f"{case}: coordinates of {kind}: {got} != {q}")
    for kind, q, opposed in FREE:
        got = joints[name_of(kind, "f", opposed) + "_j"]
        if any(abs(got[c] - v) > 1e-9 for c, v in q.items()):
            sys.exit(f"{case}: coordinates of free {kind}: {got} != {q}")
    dof, per = a.freedom(poses)
    if a.redundant(poses):
        sys.exit(f"{case}: redundant {a.redundant(poses)}")
    src = ("tcad 0.2\n\nassembly asm_joint_kinds \"Every joint, driven and free\" {\n" + "".join(lines)
           + "\n  ground base\n\n" + "".join(mates) + "}\n")
    expected = {
        "note": "One block per joint kind with every coordinate driven (`*_d`, on the base's east face, "
                "started a few mm and degrees away; `rev_d_op` is opposed and driven to -150 deg), and "
                "one free block per kind (`*_f`, on the base's top) that starts exactly on its joint, so "
                "it stays there. `planar` is opposed by default; `sld_f_op` is an opposed slider. "
                "`joints` gives every coordinate; I6201 lists the free blocks with what their joints "
                "leave.",
        "codes": [],
        "info": ["I6201"],
        "fails": False,
        "dof": dof,
        "free": per,
        "instances": instances_json(a, poses, {n: SLAB_FILE for n in a.inst}),
        "joints": joints,
    }
    bundle(case, {SLAB_FILE: SLAB, f"assemblies/{case}.tcad": src}, f"assemblies/{case}.tcad", expected)


def rot_vector(r):
    """Axis and angle (degrees) of a rotation matrix."""
    angle = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(r) - 1) / 2))))
    if angle < 1e-9:
        return np.array([0, 0, 1.0]), 0.0
    if abs(angle - 180) < 1e-6:
        m = (r + np.eye(3)) / 2
        axis = m[:, int(np.argmax(np.diag(m)))]
        return axis / np.linalg.norm(axis), 180.0
    axis = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return axis / np.linalg.norm(axis), angle


# --- 2. asm_cylinder_basic: slider and revolute, a drive, poses and a sweep ---------------------------

BARREL = """tcad 0.2

part barrel "Barrel" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=20 mm
  }
  extrude body from s.c distance=200 mm

  connector bore origin=(0 mm, 0 mm, 0 mm) z=+Z
}
"""
ROD = """tcad 0.2

part rod "Rod" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=8 mm
  }
  extrude body from s.c distance=250 mm

  connector foot origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector tip origin=body.cap_end z=body.cap_end
}
"""
EYE = """tcad 0.2

part eye "Rod eye" {
  sketch s on plane.XY {
    rect r corner=(-15 mm, -10 mm) w=30 mm h=20 mm
  }
  extrude body from s.r distance=40 mm

  connector thread origin=(0 mm, 0 mm, 0 mm) z=+Z
}
"""
ORIGIN_Z = frame([0, 0, 0], [0, 0, 1])
BARREL_FRAMES = {"origin": ORIGIN_Z, "bore": ORIGIN_Z}
ROD_FRAMES = {"origin": ORIGIN_Z, "foot": ORIGIN_Z, "tip": frame([0, 0, 250], [0, 0, 1])}
EYE_FRAMES = {"origin": ORIGIN_Z, "thread": ORIGIN_Z}

CYLINDER = """tcad 0.2

assembly asm_cylinder_basic "Barrel, rod and eye" {
  param stroke = 300 mm
  param extension = 120 mm doc "Rod extension, the driving value"
  param eye_turn = 90 deg

  instance barrel = part("../parts/barrel.tcad")
  instance rod = part("../parts/rod.tcad") at=(2 mm, -1 mm, 100 mm) rotate=[(+Z, 10 deg)]
  instance eye = part("../parts/eye.tcad") at=(0 mm, 3 mm, 380 mm) rotate=[(+Z, 80 deg)]

  ground barrel

  mate rod_in slider(rod.foot, barrel.bore) drive=extension min=0 mm max=stroke
  mate eye_rot revolute(eye.thread, rod.tip) drive=eye_turn

  config default retracted { extension = 0 mm }
  config extended { extension = stroke }
  config side { eye_turn = 0 deg }
  config long { stroke = 400 mm }
}
"""


def cylinder_assembly(extension, eye_turn, stroke=300.0):
    a = JAsm()
    a.add("barrel", BARREL_FRAMES, placement(), grounded=True)
    a.add("rod", ROD_FRAMES, placement([((0, 0, 1), 10)], (2, -1, 100)))
    a.add("eye", EYE_FRAMES, placement([((0, 0, 1), 80)], (0, 3, 380)))
    a.mate("rod_in", "slider", "rod.foot", "barrel.bore", drive={"distance": extension},
           limits={"distance": (0.0, stroke)})
    a.mate("eye_rot", "revolute", "eye.thread", "rod.tip", drive={"angle": eye_turn})
    poses = {"barrel": placement(),
             "rod": pose_for(ROD_FRAMES["foot"], joint_frame("slider", BARREL_FRAMES["bore"],
                                                             {"distance": extension}))}
    poses["eye"] = pose_for(EYE_FRAMES["thread"], joint_frame("revolute", place(poses["rod"], ROD_FRAMES["tip"]),
                                                              {"angle": eye_turn}))
    a.check("asm_cylinder_basic", poses)
    dof, per = a.freedom(poses)
    assert dof == 0 and not per and not a.redundant(poses), (dof, per)
    return a, poses


def cylinder_basic():
    case = "asm_cylinder_basic"
    files = {"barrel": "parts/barrel.tcad", "rod": "parts/rod.tcad", "eye": "parts/eye.tcad"}

    def result(ext, turn, stroke=300.0):
        a, poses = cylinder_assembly(ext, turn, stroke)
        return {"instances": instances_json(a, poses, files), "joints": joints_json(a, poses),
                "active": a.active(poses)}

    base = result(0.0, 90.0)        # the default configuration is `retracted`
    configs = {"retracted": result(0.0, 90.0), "extended": result(300.0, 90.0),
               "side": result(120.0, 0.0), "long": result(120.0, 90.0, 400.0)}
    sweep = {"param": "extension", "from": 0.0, "to": 300.0, "steps": 4,
             "results": [{"value": 75.0 * k, **result(75.0 * k, 90.0)} for k in range(5)]}
    expected = {
        "note": "A rod slides in a grounded barrel (slider, driven by `extension`, limited to 0..stroke) and "
                "an eye turns on the rod's tip (revolute, driven by `eye_turn`). The rod's position is "
                "linear in the driving value. `retracted` (the default), `extended` and `side` are poses: "
                "they override only parameters used in drives. `long` changes `stroke`, which is a limit, "
                "so it is not a pose (and it solves as the base part does). `sweep` steps `extension` "
                "from 0 to 300 mm in 4 steps (spec/assembly.md § Joints, Sweeps).",
        "codes": [],
        "info": ["I6203"] if base["active"] else [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["retracted", "extended", "side"],
        "configs": configs,
        "sweep": sweep,
    }
    bundle(case, {"parts/barrel.tcad": BARREL, "parts/rod.tcad": ROD, "parts/eye.tcad": EYE,
                  f"assemblies/{case}.tcad": CYLINDER}, f"assemblies/{case}.tcad", expected)


# --- 3. asm_four_bar: a planar crank-rocker through a full turn of its crank ------------------------
# Ground pivots A = (0, 0) and D = (GROUND, 0); crank AB, coupler BC, rocker DC; every hinge axis is +Z.
# The closing hinge makes the loop over-determined out of the plane (three equations of a planar loop of
# revolutes are always dependent), but no mate is redundant as a whole.

GROUND, CRANK, COUPLER, ROCKER = 100.0, 40.0, 120.0, 80.0

LINK = """tcad 0.2

part link "Link" {
  param len = 100 mm

  sketch s on plane.XY {
    rect r corner=(0 mm, -5 mm) w=len h=10 mm
  }
  extrude body from s.r distance=5 mm

  connector p origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector q origin=(len, 0 mm, 0 mm) z=+Z
}
"""


def link_frames(length):
    return {"origin": ORIGIN_Z, "p": ORIGIN_Z, "q": frame([length, 0, 0], [0, 0, 1])}


def freudenstein(theta2):
    """The rocker's angle (degrees) on the open branch, from the link lengths alone: K1 cos θ4 − K2 cos θ2
    + K3 = cos(θ2 − θ4) in the angle form, solved as A t² + B t + C = 0 with t = tan(θ4 / 2)."""
    t2 = math.radians(theta2)
    k1, k2 = GROUND / CRANK, GROUND / ROCKER
    k3 = (CRANK ** 2 - COUPLER ** 2 + ROCKER ** 2 + GROUND ** 2) / (2 * CRANK * ROCKER)
    a_ = math.cos(t2) - k1 - k2 * math.cos(t2) + k3
    b_ = -2 * math.sin(t2)
    c_ = k1 - (k2 + 1) * math.cos(t2) + k3
    disc = math.sqrt(b_ * b_ - 4 * a_ * c_)
    return math.degrees(2 * math.atan2(-b_ - disc, 2 * a_))   # the open branch, the rocker up at the start


def four_bar_poses(theta2):
    t2, t4 = math.radians(theta2), math.radians(freudenstein(theta2))
    b = np.array([CRANK * math.cos(t2), CRANK * math.sin(t2), 0])
    c = np.array([GROUND + ROCKER * math.cos(t4), ROCKER * math.sin(t4), 0])
    if abs(np.linalg.norm(c - b) - COUPLER) > 1e-9:
        sys.exit(f"four-bar: Freudenstein's angle does not close the loop at {theta2}")
    t3 = math.atan2(c[1] - b[1], c[0] - b[0])
    return {"frame": placement(), "crank": (rot((0, 0, 1), math.degrees(t2)), np.zeros(3)),
            "coupler": (rot((0, 0, 1), math.degrees(t3)), b),
            "rocker": (rot((0, 0, 1), math.degrees(t4)), np.array([GROUND, 0, 0]))}


FOUR_BAR = f"""tcad 0.2

assembly asm_four_bar "Four-bar linkage" {{
  param crank_angle = 0 deg

  instance frame = part("../parts/link.tcad") {{ len = {fmt(GROUND)} mm }}
  instance crank = part("../parts/link.tcad") at=(0 mm, 0 mm, 0 mm) rotate=[(+Z, 5 deg)] {{
    len = {fmt(CRANK)} mm
  }}
  instance coupler = part("../parts/link.tcad") at=(42 mm, 3 mm, 0 mm) rotate=[(+Z, 60 deg)] {{
    len = {fmt(COUPLER)} mm
  }}
  instance rocker = part("../parts/link.tcad") at=(100 mm, 0 mm, 0 mm) rotate=[(+Z, 95 deg)] {{
    len = {fmt(ROCKER)} mm
  }}

  ground frame

  mate input revolute(crank.p, frame.p) drive=crank_angle
  mate elbow revolute(coupler.p, crank.q)
  mate output revolute(rocker.p, frame.q)
  mate closure revolute(coupler.q, rocker.q)

  config default start {{ }}
  config quarter {{ crank_angle = 90 deg }}
}}
"""


def four_bar_assembly(theta2):
    a = JAsm()
    a.add("frame", link_frames(GROUND), placement(), grounded=True)
    a.add("crank", link_frames(CRANK), placement([((0, 0, 1), 5)]))
    a.add("coupler", link_frames(COUPLER), placement([((0, 0, 1), 60)], (42, 3, 0)))
    a.add("rocker", link_frames(ROCKER), placement([((0, 0, 1), 95)], (100, 0, 0)))
    a.mate("input", "revolute", "crank.p", "frame.p", drive={"angle": theta2})
    a.mate("elbow", "revolute", "coupler.p", "crank.q")
    a.mate("output", "revolute", "rocker.p", "frame.q")
    a.mate("closure", "revolute", "coupler.q", "rocker.q")
    poses = four_bar_poses(theta2)
    a.check("asm_four_bar", poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    assert dof == 0 and not per and not red, (dof, per, red)
    return a, poses


def four_bar():
    case = "asm_four_bar"
    files = {n: "parts/link.tcad" for n in ("frame", "crank", "coupler", "rocker")}

    def result(theta2):
        a, poses = four_bar_assembly(theta2)
        j = joints_json(a, poses)
        if abs(wrap(j["output"]["angle"] - freudenstein(theta2))) > 1e-9:
            sys.exit(f"{case}: rocker angle {j['output']['angle']} is not Freudenstein's")
        return {"instances": instances_json(a, poses, files), "joints": j, "active": a.active(poses)}

    base = result(0.0)
    steps = 12
    sweep = {"param": "crank_angle", "from": 0.0, "to": 360.0, "steps": steps,
             "results": [{"value": 360.0 * k / steps, **result(360.0 * k / steps)} for k in range(steps + 1)]}
    expected = {
        "note": "A crank-rocker (frame 100, crank 40, coupler 120, rocker 80 mm; Grashof, so the crank turns "
                "fully) of four revolutes about +Z, driven by the crank's angle. The start chooses the open "
                "branch (the rocker up); the rocker's angle is Freudenstein's. `sweep` turns the crank once "
                "in 12 steps and stays on that branch; the last step is the first again. The closing hinge "
                "repeats three equations of the plane loop, but no mate is redundant as a whole (no W6103). "
                "Both configurations are poses: `start` overrides nothing, `quarter` only the crank's drive.",
        "codes": [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["start", "quarter"],
        "configs": {"start": base, "quarter": result(90.0)},
        "sweep": sweep,
    }
    bundle(case, {"parts/link.tcad": LINK, f"assemblies/{case}.tcad": FOUR_BAR}, f"assemblies/{case}.tcad",
           expected)


# --- 4. asm_joint_limit: free joints that start beyond a limit ---------------------------------------

LIMIT = """tcad 0.2

assembly asm_joint_limit "Joints that start beyond their limits" {
  instance base = part("../parts/slab.tcad")
  instance hinge = part("../parts/slab.tcad") at=(0 mm, 0 mm, 10 mm) rotate=[(+Z, 80 deg)]
  instance slide = part("../parts/slab.tcad") at=(20 mm, 0 mm, 5 mm) rotate=[(+Y, 90 deg), (+X, 90 deg)]
  instance turn = part("../parts/slab.tcad") at=(0 mm, 0 mm, 10 mm) rotate=[(+Z, -170 deg)]
  instance inner = part("../parts/slab.tcad") at=(0 mm, 0 mm, 10 mm) rotate=[(+Z, 20 deg)]

  ground base

  mate hinge_j revolute(hinge.origin, base.top) min=-30 deg max=60 deg
  mate slide_j slider(slide.origin, base.east) min=5 mm max=40 mm
  mate turn_j revolute(turn.origin, base.top) min=90 deg max=270 deg
  mate inner_j revolute(inner.origin, base.top) min=-30 deg max=60 deg
}
"""


def joint_limit():
    case = "asm_joint_limit"
    a = JAsm()
    a.add("base", SLAB_FRAMES, placement(), grounded=True)
    starts = {"hinge": placement([((0, 0, 1), 80)], (0, 0, 10)),
              "slide": placement([((0, 1, 0), 90), ((1, 0, 0), 90)], (20, 0, 5)),
              "turn": placement([((0, 0, 1), -170)], (0, 0, 10)),
              "inner": placement([((0, 0, 1), 20)], (0, 0, 10))}
    for n, p in starts.items():
        a.add(n, SLAB_FRAMES, p)
    a.mate("hinge_j", "revolute", "hinge.origin", "base.top", limits={"angle": (-30.0, 60.0)})
    a.mate("slide_j", "slider", "slide.origin", "base.east", limits={"distance": (5.0, 40.0)})
    a.mate("turn_j", "revolute", "turn.origin", "base.top", limits={"angle": (90.0, 270.0)})
    a.mate("inner_j", "revolute", "inner.origin", "base.top", limits={"angle": (-30.0, 60.0)})
    top = place(placement(), SLAB_FRAMES["top"])
    east = place(placement(), SLAB_FRAMES["east"])
    # the slide starts on its joint at distance 0 (its origin on the east frame), below `min`
    if np.max(np.abs(starts["slide"][0] - pose_for(SLAB_FRAMES["origin"], east)[0])) > 1e-12:
        sys.exit(f"{case}: the slide does not start on its joint")
    poses = {
        "base": placement(),
        # 80 deg is beyond max 60: it turns back to 60 (no move, the least turn)
        "hinge": pose_for(SLAB_FRAMES["origin"], joint_frame("revolute", top, {"angle": 60.0})),
        # distance 0 is below min 5: it moves 5 mm along the east frame's z (no turn)
        "slide": pose_for(SLAB_FRAMES["origin"], joint_frame("slider", east, {"distance": 5.0})),
        # -170 deg is 190 deg in the window [0, 360) of limits 90..270: within them, it stays
        "turn": starts["turn"],
        # 20 deg is within -30..60: it stays
        "inner": starts["inner"],
    }
    a.check(case, poses)
    joints = joints_json(a, poses)
    want = {"hinge_j": 60.0, "turn_j": 190.0, "inner_j": 20.0}
    for n, v in want.items():
        if abs(joints[n]["angle"] - v) > 1e-9:
            sys.exit(f"{case}: {n} {joints[n]} != {v}")
    if abs(joints["slide_j"]["distance"] - 5.0) > 1e-9:
        sys.exit(f"{case}: slide {joints['slide_j']}")
    dof, per = a.freedom(poses)
    if a.active(poses) != ["hinge_j.angle.max", "slide_j.distance.min"]:
        sys.exit(f"{case}: active limits {a.active(poses)}")
    expected = {
        "note": "Free joints with limits. `hinge` starts at 80 deg, beyond max 60: the nearest solution within "
                "the limits turns it back to 60 deg. `slide` starts at distance 0, below min 5 mm: it moves 5 mm. "
                "`turn` starts at -170 deg, which is 190 deg in the window of its limits 90..270 deg "
                "([0, 360)), so within them. `inner` is within its limits. Limits do not change the degrees of "
                "freedom (I6201); the two at a limit are I6203 (`active`).",
        "codes": [],
        "info": ["I6201", "I6203"],
        "fails": False,
        "dof": dof,
        "free": per,
        "instances": instances_json(a, poses, {n: SLAB_FILE for n in a.inst}),
        "joints": joints,
        "active": a.active(poses),
    }
    bundle(case, {SLAB_FILE: SLAB, f"assemblies/{case}.tcad": LIMIT}, f"assemblies/{case}.tcad", expected)


# --- 5. diagnostics ---------------------------------------------------------------------------------


def slab_pair(name, body):
    return (f"tcad 0.2\n\nassembly {name} \"Invalid\" {{\n"
            "  instance base = part(\"../parts/slab.tcad\")\n"
            "  instance a = part(\"../parts/slab.tcad\") at=(0 mm, 0 mm, 10 mm)\n\n  ground base\n\n"
            + body + "}\n")


def diagnostics():
    cases = [
        ("asm_err_joint_drive_many", ["E5001"],
         "  mate j cylindrical(a.origin, base.top) drive=10 mm\n",
         "`drive=` on a joint with two coordinates: use `drive_distance=` or `drive_angle=`."),
        ("asm_err_joint_coordinate", ["E5001"],
         "  mate j revolute(a.origin, base.top) drive_distance=10 mm\n",
         "A revolute has no coordinate `distance`; the message lists `angle`."),
        ("asm_err_joint_twice", ["E5001"],
         "  mate j revolute(a.origin, base.top) drive=10 deg drive_angle=20 deg\n",
         "The same coordinate driven twice."),
        ("asm_err_joint_min_max", ["E5001"],
         "  mate j slider(a.origin, base.top) min=40 mm max=10 mm\n",
         "`min` greater than `max`."),
        ("asm_err_joint_turns", ["E5001"],
         "  mate j revolute(a.origin, base.top) min=-200 deg max=200 deg\n",
         "Angle limits more than 360 deg apart: several turns need a `screw` (#36)."),
        ("asm_err_joint_ball_limit", ["E5001"],
         "  mate j ball(a.origin, base.top) max_ry=30 deg\n",
         "`ball` takes no limits."),
        ("asm_err_joint_classic_drive", ["E5001"],
         "  mate j coincident(a.bottom, base.top) drive=0 mm\n",
         "`drive` on a classic mate, which has no coordinate."),
        ("asm_err_joint_primitive", ["E6101"],
         "  mate j revolute(a.origin.z, base.top.z)\n",
         "Joints take frames, not derived primitives."),
        ("asm_err_joint_dimension", ["E2202"],
         "  mate j slider(a.origin, base.top) drive=30 deg\n",
         "A slider's coordinate is a length."),
        ("asm_err_joint_drive_limit", ["E6302"],
         "  mate j revolute(a.origin, base.top) drive=75 deg min=-30 deg max=60 deg\n",
         "A driving value outside the limits; the message gives the value and the limits."),
        ("asm_err_joint_limit_conflict", ["E6102"],
         "  mate slide slider(a.origin, base.top) max=50 mm\n"
         "  mate gap distance(a.bottom, base.top) = 80 mm\n",
         "The distance puts the block 80 mm up the slider, beyond its limit of 50 mm: the equations hold, "
         "but not within the limits, so E6102 names both (`gap` the primary location)."),
    ]
    for name, codes, body, note in cases:
        expected = {"codes": codes, "fails": True, "note": note}
        if name == "asm_err_joint_limit_conflict":
            expected["conflict"] = ["slide", "gap"]
        bundle(name, {SLAB_FILE: SLAB, f"assemblies/{name}.tcad": slab_pair(name, body)},
               f"assemblies/{name}.tcad", expected)


def main():
    joint_kinds()
    cylinder_basic()
    four_bar()
    joint_limit()
    diagnostics()


if __name__ == "__main__":
    main()
