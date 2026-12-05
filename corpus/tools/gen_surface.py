#!/usr/bin/env python3
"""Corpus cases for the surface mates `tangent`, `path` and `cam` (spec/assembly.md § Surface mates;
issue #37).

The expected poses are built in closed form: the cam follower's lift from the eccentric's geometry,
the pin's position from the arc length along the slot's edge, and the tangent bodies from the
distances the table of § Surface mates gives. They are then checked independently of that
construction:

- every mate's equations hold at the expected poses, written from the published geometry placed with
  the instances (the analytic surfaces and curves of spec/features.md § Published geometry);
- the follower's lift is the distance from the cam's centre along the follower's line, and the pin's
  arc length is the angle it has turned about the slot's centre times the edge's radius;
- the degrees of freedom and the redundant mates are rank figures of a numerical Jacobian, as for the
  joints.

Usage: python3 corpus/tools/gen_surface.py   (needs numpy; no build123d)
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_joints import JOINTS, LENGTHS, JAsm, joint_frame  # noqa: E402
from gen_mates import fmt, frame, instances_json, place, placement, pose_for  # noqa: E402

SURFACE = ("tangent", "path", "cam")


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def normal_pair(d):
    """Two unit vectors normal to `d` and to each other."""
    a = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    e1 = unit(np.cross(d, a))
    return e1, np.cross(d, e1)


def placed(pose, g):
    """Published geometry `g` (part frame) placed by `pose`."""
    r, t = pose
    kind = g[0]
    if kind == "plane":
        return ("plane", r @ g[1] + t, r @ g[2])
    if kind == "cylinder":
        return ("cylinder", r @ g[1] + t, r @ g[2], g[3], g[4])
    if kind == "sphere":
        return ("sphere", r @ g[1] + t, g[2])
    if kind == "arc":
        # centre, axis, radius, start direction (unit, from the centre), sweep (radians)
        return ("arc", r @ g[1] + t, r @ g[2], g[3], r @ g[4], g[5])
    if kind == "circle_profile":
        # a cam profile: one circle of the section, centre, direction w, radius
        return ("circle_profile", r @ g[1] + t, r @ g[2], g[3])
    sys.exit(kind)


def axis_distance(p, c, d):
    v = p - c
    return np.linalg.norm(v - np.dot(v, d) * d)


def tangent_residuals(a, b, inside):
    kinds = (a[0], b[0])
    if "plane" in kinds:
        pl, other = (a, b) if a[0] == "plane" else (b, a)
        p, n = pl[1], pl[2]
        if other[0] == "sphere":
            return np.array([np.dot(other[1] - p, n) - other[2]])
        c, d, r = other[1], other[2], other[3]
        return np.array([np.dot(d, n), np.dot(c - p, n) - r])
    ra, rb = a[-1] if a[0] == "sphere" else a[3], b[-1] if b[0] == "sphere" else b[3]
    want = abs(ra - rb) if inside else ra + rb
    if kinds == ("sphere", "sphere"):
        return np.array([np.linalg.norm(a[1] - b[1]) - want])
    if "sphere" in kinds:
        s, cy = (a, b) if a[0] == "sphere" else (b, a)
        return np.array([axis_distance(s[1], cy[1], cy[2]) - want])
    # cylinder / cylinder: parallel axes (either way) at the distance
    e1, e2 = normal_pair(b[2])
    return np.array([np.dot(a[2], e1), np.dot(a[2], e2), axis_distance(a[1], b[1], b[2]) - want])


def arc_s(arc, p):
    """Arc length from the arc's start to the point of its circle nearest `p`."""
    _, c, w, r, u, _ = arc
    v = p - c
    ang = math.atan2(np.dot(w, np.cross(u, v)), np.dot(u, v))
    return r * ang


def path_residuals(arc, p, x=None):
    _, c, w, r, u, _ = arc
    v = p - c
    h = np.dot(v, w)
    rho = np.linalg.norm(v - h * w)
    out = [h, rho - r]
    if x is not None:
        radial = unit(v - h * w)
        t = np.cross(w, radial)
        e1, e2 = normal_pair(t)
        out += [np.dot(x, e1), np.dot(x, e2)]
    return np.array(out)


def cam_residual(follower, profile, inside):
    # follower: cylinder (centre: axis point halfway along its span) or sphere
    if follower[0] == "sphere":
        q, r = follower[1], follower[2]
    else:
        c, d, r, span = follower[1], follower[2], follower[3], follower[4]
        q = c + d * (span[0] + span[1]) / 2
    _, cc, w, rc = profile
    v = q - cc
    dist = np.linalg.norm(v - np.dot(v, w) * w) - rc     # signed: positive outside the circle
    return np.array([(-dist if inside else dist) - r])


class SAsm(JAsm):
    """An assembly with joints and surface mates. `pub` holds each instance's published geometry in
    its part frame; a surface mate's arguments are `instance.name` (published) or connector
    references."""

    def __init__(self):
        super().__init__()
        self.pub = {}

    def add(self, name, frames, pose, grounded=False, pub=None):
        super().add(name, frames, pose, grounded)
        self.pub[name] = pub or {}

    def geom(self, poses, text):
        inst, name = text.split(".", 1)
        return placed(poses[inst], self.pub[inst][name])

    def coords(self, poses, name):
        for n, kind, a, b, kw in self.mates:
            if n == name and kind == "path":
                return {"s": arc_s(self.geom(poses, b), self.ref(poses, a, "fastened")[1][0])}
        return super().coords(poses, name)

    def mate_residuals(self, poses, mate):
        name, kind, a, b, kw = mate
        if kind == "tangent":
            return tangent_residuals(self.geom(poses, a), self.geom(poses, b), kw.get("inside", False))
        if kind == "path":
            f = self.ref(poses, a, "fastened")[1]
            arc = self.geom(poses, b)
            out = path_residuals(arc, f[0], f[1] if kw.get("tangent") else None)
            if "drive" in kw:
                out = np.concatenate([out, [arc_s(arc, f[0]) - kw["drive"]["s"]]])
            return out
        if kind == "cam":
            return cam_residual(self.geom(poses, a), self.geom(poses, b), kw.get("inside", False))
        return super().mate_residuals(poses, mate)

    def check(self, case, poses):
        super().check(case, poses)
        for name, kind, a, b, kw in self.mates:
            if kind == "path":
                s = self.coords(poses, name)["s"]
                lo, hi = kw["limits"]["s"]
                if s < lo - 1e-9 or s > hi + 1e-9:
                    sys.exit(f"{case}: {name}.s = {s} is outside the chain")

    def active(self, poses):
        out = super().active(poses)
        for name, kind, a, b, kw in self.mates:
            if kind == "path":
                s = self.coords(poses, name)["s"]
                lo, hi = kw["limits"]["s"]
                if abs(s - lo) <= 1e-9:
                    out.append(f"{name}.s.min")
                if abs(s - hi) <= 1e-9:
                    out.append(f"{name}.s.max")
        return sorted(out)


def joints_json(a, poses):
    return {n: {c: float(v) for c, v in a.coords(poses, n).items()}
            for n, kind, *_ in a.mates if kind in JOINTS or kind == "path"}


# --- 1. asm_cam_follower: an eccentric cam lifts a roller follower ------------------------------------

E, R_CAM, R_ROLL = 10.0, 30.0, 8.0

CAM_BASE = """tcad 0.2

part base "Cam base" {
  sketch s on plane.XY {
    rect r corner=(-60 mm, -60 mm) w=120 mm h=160 mm
  }
  extrude body from s.r distance=5 mm

  connector shaft origin=(0 mm, 0 mm, 5 mm) z=+Z
  connector track origin=(0 mm, 0 mm, 5 mm) z=+Y
}
"""
CAM_BASE_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "shaft": frame([0, 0, 5], [0, 0, 1]),
                   "track": frame([0, 0, 5], [0, 1, 0])}
CAM = f"""tcad 0.2

part cam "Eccentric cam" {{
  sketch s on plane.XY {{
    circle c center=({fmt(E)} mm, 0 mm) r={fmt(R_CAM)} mm
  }}
  extrude body from s.c distance=10 mm

  publish lobe = body.side(s.c)
  connector shaft origin=(0 mm, 0 mm, 0 mm) z=+Z
}}
"""
CAM_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "shaft": frame([0, 0, 0], [0, 0, 1])}
CAM_PUB = {"lobe": ("circle_profile", np.array([E, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]), R_CAM)}
FOLLOWER = f"""tcad 0.2

part follower "Roller follower" {{
  sketch s on plane.XY {{
    circle c center=(0 mm, 0 mm) r={fmt(R_ROLL)} mm
  }}
  extrude body from s.c distance=10 mm

  publish roller = body.side(s.c)
  connector guide origin=(0 mm, 0 mm, 0 mm) z=+Y
}}
"""
FOLLOWER_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "guide": frame([0, 0, 0], [0, 1, 0])}
FOLLOWER_PUB = {"roller": ("cylinder", np.zeros(3), np.array([0.0, 0.0, 1.0]), R_ROLL, (0.0, 10.0))}

CAM_FOLLOWER = """tcad 0.2

assembly asm_cam_follower "Eccentric cam and roller follower" {
  param theta = 30 deg doc "The cam's angle"

  instance base = part("../parts/base.tcad")
  instance cam = part("../parts/cam.tcad") at=(0 mm, 0 mm, 5 mm)
  instance follower = part("../parts/follower.tcad") at=(0 mm, 45 mm, 5 mm)

  ground base

  mate cam_rev revolute(cam.shaft, base.shaft) drive=theta
  mate lift slider(follower.guide, base.track) min=0 mm
  mate follow cam(follower.roller, cam.lobe)

  config default start { }
  config quarter { theta = 90 deg }
  config half { theta = 180 deg }
}
"""


def lift(theta):
    """The follower's distance along +Y: the roller's centre on the circle of radius R + r about the
    eccentric's centre, on the side of +Y (the branch `min=0 mm` keeps)."""
    t = math.radians(theta)
    return E * math.sin(t) + math.sqrt((R_CAM + R_ROLL) ** 2 - (E * math.cos(t)) ** 2)


def cam_assembly(theta):
    a = SAsm()
    a.add("base", CAM_BASE_FRAMES, placement(), grounded=True)
    a.add("cam", CAM_FRAMES, placement([], (0, 0, 5)), pub=CAM_PUB)
    a.add("follower", FOLLOWER_FRAMES, placement([], (0, 45, 5)), pub=FOLLOWER_PUB)
    a.mate("cam_rev", "revolute", "cam.shaft", "base.shaft", drive={"angle": theta})
    a.mate("lift", "slider", "follower.guide", "base.track", limits={"distance": (0.0, None)})
    a.mate("follow", "cam", "follower.roller", "cam.lobe")
    base = placement()
    y = lift(theta)
    poses = {"base": base,
             "cam": pose_for(CAM_FRAMES["shaft"],
                             joint_frame("revolute", place(base, CAM_BASE_FRAMES["shaft"]), {"angle": theta})),
             "follower": pose_for(FOLLOWER_FRAMES["guide"],
                                  joint_frame("slider", place(base, CAM_BASE_FRAMES["track"]), {"distance": y}))}
    # independent check: the roller's centre is R + r from the eccentric's centre
    centre = poses["cam"][0] @ np.array([E, 0.0, 0.0]) + poses["cam"][1]
    roller = poses["follower"][1] + poses["follower"][0] @ np.array([0.0, 0.0, 5.0])
    if abs(math.hypot(*(roller - centre)[:2]) - (R_CAM + R_ROLL)) > 1e-9 or roller[0] != 0.0:
        sys.exit("cam follower: the roller is not on the offset circle on the follower's line")
    a.check("asm_cam_follower", poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    assert dof == 0 and not per and not red, (dof, per, red)
    return a, poses


def cam_follower():
    case = "asm_cam_follower"
    files = {"base": "parts/base.tcad", "cam": "parts/cam.tcad", "follower": "parts/follower.tcad"}

    def result(theta):
        a, poses = cam_assembly(theta)
        return {"instances": instances_json(a, poses, files), "joints": joints_json(a, poses),
                "active": a.active(poses)}

    base = result(30.0)
    expected = {
        "note": "An eccentric cam (a disk of radius 30 mm whose centre is 10 mm from its shaft) turns on a "
                "revolute driven by `theta`; a roller follower (radius 8 mm) slides along +Y through the "
                "shaft's axis. `cam(follower.roller, cam.lobe)` keeps the roller's centre on the offset of "
                "the cam's profile by the roller's radius, outside it: a circle of radius 38 mm about the "
                "eccentric's centre. The follower's line meets that circle twice; `min=0 mm` on the slider "
                "keeps the branch above the shaft, so the lift is 10 sin(theta) + sqrt(38^2 - (10 "
                "cos(theta))^2) mm. `sweep` turns the cam once in 12 steps.",
        "codes": [],
        "info": [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["start", "quarter", "half"],
        "configs": {"start": result(30.0), "quarter": result(90.0), "half": result(180.0)},
        "sweep": {"param": "theta", "from": 0.0, "to": 360.0, "steps": 12,
                  "results": [{"value": 30.0 * k, **result(30.0 * k)} for k in range(13)]},
    }
    bundle(case, {"parts/base.tcad": CAM_BASE, "parts/cam.tcad": CAM, "parts/follower.tcad": FOLLOWER,
                  f"assemblies/{case}.tcad": CAM_FOLLOWER}, f"assemblies/{case}.tcad", expected)


# --- 2. asm_pin_in_slot: a pin runs along the inner edge of an arc slot ---------------------------------

R_IN, R_OUT, PLATE_T = 45.0, 55.0, 5.0
L_SLOT = R_IN * math.pi / 2

SLOT_PLATE = f"""tcad 0.2

part plate "Plate with an arc slot" {{
  sketch s on plane.XY {{
    rect r corner=(-20 mm, -20 mm) w=100 mm h=100 mm
  }}
  extrude base from s.r distance={fmt(PLATE_T)} mm
  sketch t on plane.XY {{
    arc inner start=({fmt(R_IN)} mm, 0 mm) end=(0 mm, {fmt(R_IN)} mm) through=({fmt(R_IN)} mm * cos(45 deg), {fmt(R_IN)} mm * sin(45 deg))
    line top start=(0 mm, {fmt(R_IN)} mm) end=(0 mm, {fmt(R_OUT)} mm)
    arc outer start=(0 mm, {fmt(R_OUT)} mm) end=({fmt(R_OUT)} mm, 0 mm) through=({fmt(R_OUT)} mm * cos(45 deg), {fmt(R_OUT)} mm * sin(45 deg))
    line bottom start=({fmt(R_OUT)} mm, 0 mm) end=({fmt(R_IN)} mm, 0 mm)
  }}
  extrude slot from t op=subtract through_all

  publish slot_path = edge(base.cap_end & slot.side(t.inner))
  connector top origin=(0 mm, 0 mm, {fmt(PLATE_T)} mm) z=+Z
}}
"""
SLOT_PLATE_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "top": frame([0, 0, PLATE_T], [0, 0, 1])}
# the slot's inner edge on the top face: an arc about +Z (the sign rule) from (45, 0) to (0, 45); the
# chain starts where its right-handed turn starts
SLOT_PLATE_PUB = {"slot_path": ("arc", np.array([0.0, 0.0, PLATE_T]), np.array([0.0, 0.0, 1.0]), R_IN,
                                np.array([1.0, 0.0, 0.0]), math.pi / 2)}
PIN = """tcad 0.2

part pin "Slot pin" {
  sketch s on plane.XY {
    circle c center=(0 mm, -5 mm) r=5 mm
  }
  extrude body from s.c distance=10 mm

  connector follow origin=(0 mm, 0 mm, 0 mm) z=+Z
}
"""
PIN_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "follow": frame([0, 0, 0], [0, 0, 1])}


def pin_slot_text(name, travel_default="20 mm", configs=True):
    cfg = ("\n  config default start { }\n  config end { travel = 70 mm }\n" if configs else "")
    return f"""tcad 0.2

assembly {name} "A pin along an arc slot" {{
  param travel = {travel_default} doc "Arc length along the slot's inner edge"

  instance plate = part("../parts/plate.tcad")
  instance pin = part("../parts/pin.tcad") at=(40 mm, 20 mm, 5 mm) rotate=[(+Z, 110 deg)]

  ground plate

  mate run path(pin.follow, plate.slot_path) drive=travel tangent
  mate up parallel(pin.follow, plate.top)
{cfg}}}
"""


def pin_assembly(travel):
    a = SAsm()
    a.add("plate", SLOT_PLATE_FRAMES, placement(), grounded=True, pub=SLOT_PLATE_PUB)
    a.add("pin", PIN_FRAMES, placement([((0, 0, 1), 110)], (40, 20, 5)))
    a.mate("run", "path", "pin.follow", "plate.slot_path", drive={"s": travel}, tangent=True,
           limits={"s": (0.0, L_SLOT)})
    a.mate("up", "parallel", "pin.follow", "plate.top")
    phi = travel / R_IN
    p = np.array([R_IN * math.cos(phi), R_IN * math.sin(phi), PLATE_T])
    x = np.array([-math.sin(phi), math.cos(phi), 0.0])
    poses = {"plate": placement(), "pin": pose_for(PIN_FRAMES["follow"], frame(p, [0, 0, 1], x))}
    # independent check: the pin's centre is midway across the slot, and it has turned by phi
    centre = poses["pin"][0] @ np.array([0.0, -5.0, 0.0]) + poses["pin"][1]
    if abs(math.hypot(centre[0], centre[1]) - (R_IN + R_OUT) / 2) > 1e-9:
        sys.exit("pin in slot: the pin is not midway across the slot")
    a.check("asm_pin_in_slot", poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    assert dof == 0 and not per and not red, (dof, per, red)
    return a, poses


def pin_in_slot():
    case = "asm_pin_in_slot"
    files = {"plate": "parts/plate.tcad", "pin": "parts/pin.tcad"}

    def result(travel):
        a, poses = pin_assembly(travel)
        return {"instances": instances_json(a, poses, files), "joints": joints_json(a, poses),
                "active": a.active(poses)}

    base = result(20.0)
    expected = {
        "note": "A plate with a slot along a quarter circle (radii 45 and 55 mm) publishes the slot's inner "
                "edge on its top face, an arc about +Z that starts at (45, 0) mm. A pin (radius 5 mm, its "
                "frame on its side) runs along it: `path(pin.follow, plate.slot_path) drive=travel "
                "tangent` puts the pin's frame at arc length `travel` along the edge with its x axis along "
                "the edge, and `parallel` keeps it upright, so the pin's centre stays midway across the "
                "slot. At `travel` = 0 mm, the chain's start, `run.s` is at its lower limit (I6203). "
                "`sweep` runs the pin from 0 to 70 mm in 7 steps (the edge is 70.686 mm long).",
        "codes": [],
        "info": [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["start", "end"],
        "configs": {"start": result(20.0), "end": result(70.0)},
        "sweep": {"param": "travel", "from": 0.0, "to": 70.0, "steps": 7,
                  "results": [{"value": 10.0 * k, **result(10.0 * k)} for k in range(8)]},
    }
    bundle(case, {"parts/plate.tcad": SLOT_PLATE, "parts/pin.tcad": PIN,
                  f"assemblies/{case}.tcad": pin_slot_text(case)}, f"assemblies/{case}.tcad", expected)


# --- 3. asm_tangent: a ball, a shaft and a roller touching a base ----------------------------------------

TBASE = """tcad 0.2

part base "Base with a post and a bore" {
  sketch s on plane.XY {
    rect r corner=(0 mm, 0 mm) w=120 mm h=60 mm
  }
  extrude block from s.r distance=20 mm
  sketch t on block.cap_end {
    circle c center=(30 mm, 30 mm) r=5 mm
  }
  extrude post from t.c distance=30 mm
  sketch u on plane.XY {
    circle c center=(90 mm, 30 mm) r=15 mm
  }
  extrude bore from u.c op=subtract through_all

  publish top = block.cap_end
  publish post_side = post.side(t.c)
  publish bore_wall = bore.side(u.c)
  publish caps = block.cap_start, block.cap_end
  connector lane origin=(0 mm, 30 mm, 20 mm) z=+Y
  connector side origin=(60 mm, 0 mm, 20 mm) z=+X
}
"""
TBASE_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "lane": frame([0, 30, 20], [0, 1, 0]),
                "side": frame([60, 0, 20], [1, 0, 0])}
Z = np.array([0.0, 0.0, 1.0])
TBASE_PUB = {"top": ("plane", np.array([60.0, 30.0, 20.0]), Z),
             "post_side": ("cylinder", np.array([30.0, 30.0, 0.0]), Z, 5.0, (20.0, 50.0)),
             "bore_wall": ("cylinder", np.array([90.0, 30.0, 0.0]), Z, 15.0, (0.0, 20.0))}
BALL = """tcad 0.2

part ball "Ball" {
  sketch s on plane.XZ {
    arc a start=(0 mm, -10 mm) end=(0 mm, 10 mm) through=(10 mm, 0 mm)
    line l start=(0 mm, 10 mm) end=(0 mm, -10 mm)
  }
  revolve body from s axis=axis.Z

  publish skin = body.side(s.a)
  connector centre origin=(0 mm, 0 mm, 0 mm) z=+Z
}
"""
BALL_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "centre": frame([0, 0, 0], [0, 0, 1])}
BALL_PUB = {"skin": ("sphere", np.zeros(3), 10.0)}


def rod(name, title, length, conn):
    return f"""tcad 0.2

part {name} "{title}" {{
  sketch s on plane.XY {{
    circle c center=(0 mm, 0 mm) r=8 mm
  }}
  extrude body from s.c distance={length} mm

  publish skin = body.side(s.c)
  connector {conn} origin=(0 mm, 0 mm, 0 mm) z=+Z
}}
"""


SHAFT, ROLLER = rod("shaft", "Shaft", 40, "foot"), rod("roller", "Roller", 20, "end")
SHAFT_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "foot": frame([0, 0, 0], [0, 0, 1])}
ROLLER_FRAMES = {"origin": frame([0, 0, 0], [0, 0, 1]), "end": frame([0, 0, 0], [0, 0, 1])}
SHAFT_PUB = {"skin": ("cylinder", np.zeros(3), Z, 8.0, (0.0, 40.0))}
ROLLER_PUB = {"skin": ("cylinder", np.zeros(3), Z, 8.0, (0.0, 20.0))}

TANGENT = """tcad 0.2

assembly asm_tangent "A ball, a shaft and a roller on a base" {
  instance base = part("../parts/base.tcad")
  instance ball = part("../parts/ball.tcad") at=(10 mm, 25 mm, 35 mm)
  instance shaft = part("../parts/shaft.tcad") at=(95 mm, 28 mm, 2 mm)
  instance roller = part("../parts/roller.tcad") at=(62 mm, 12 mm, 30 mm) rotate=[(+Y, 90 deg)]

  ground base

  mate ball_on tangent(ball.skin, base.top)
  mate ball_lane coincident(ball.centre.origin, base.lane.xy)
  mate ball_post tangent(ball.skin, base.post_side)
  mate shaft_in tangent(shaft.skin, base.bore_wall) inside
  mate shaft_lane coincident(shaft.foot.origin, base.lane.xy)
  mate shaft_floor coincident(shaft.foot.origin, base.origin.xy)
  mate roll tangent(roller.skin, base.top)
  mate roll_dir perpendicular(roller.end, base.lane)
  mate roll_x coincident(roller.end.origin, base.side.xy)
  mate roll_y distance(roller.end.origin, base.lane.xy) = -20 mm
}
"""


def tangent_case():
    case = "asm_tangent"
    a = SAsm()
    a.add("base", TBASE_FRAMES, placement(), grounded=True, pub=TBASE_PUB)
    a.add("ball", BALL_FRAMES, placement([], (10, 25, 35)), pub=BALL_PUB)
    a.add("shaft", SHAFT_FRAMES, placement([], (95, 28, 2)), pub=SHAFT_PUB)
    a.add("roller", ROLLER_FRAMES, placement([((0, 1, 0), 90)], (62, 12, 30)), pub=ROLLER_PUB)
    a.mate("ball_on", "tangent", "ball.skin", "base.top")
    a.mate("ball_lane", "coincident", "ball.centre.origin", "base.lane.xy")
    a.mate("ball_post", "tangent", "ball.skin", "base.post_side")
    a.mate("shaft_in", "tangent", "shaft.skin", "base.bore_wall", inside=True)
    a.mate("shaft_lane", "coincident", "shaft.foot.origin", "base.lane.xy")
    a.mate("shaft_floor", "coincident", "shaft.foot.origin", "base.origin.xy")
    a.mate("roll", "tangent", "roller.skin", "base.top")
    a.mate("roll_dir", "perpendicular", "roller.end", "base.lane")
    a.mate("roll_x", "coincident", "roller.end.origin", "base.side.xy")
    a.mate("roll_y", "distance", "roller.end.origin", "base.lane.xy", value=-20.0)
    # closed form: the ball on the top (z = 20 + 10), in the lane (y = 30), 5 + 10 from the post's axis
    # on the side it starts (x = 30 − 15); the shaft 15 − 8 from the bore's axis in the lane, on the
    # side it starts (x = 90 + 7), on the floor; the roller's axis 8 above the top, along +X as it
    # starts, its end at x = 60 and y = 30 − 20
    poses = {"base": placement(), "ball": placement([], (15, 30, 30)), "shaft": placement([], (97, 30, 0)),
             "roller": placement([((0, 1, 0), 90)], (60, 10, 28))}
    a.check(case, poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    want = {"ball": {"translations": 0, "rotations": 3}, "shaft": {"translations": 0, "rotations": 1},
            "roller": {"translations": 0, "rotations": 1}}
    if (dof, per, red) != (5, want, []):
        sys.exit(f"{case}: dof {dof}, {per}, redundant {red}")
    expected = {
        "note": "Tangent mates on published faces (spec/assembly.md § Surface mates). A ball (a sphere of "
                "radius 10 mm) rests on the base's top face (sphere / plane), in the lane y = 30 mm, "
                "against the post (a cylinder of radius 5 mm: sphere / cylinder, outside), so its centre "
                "is at (15, 30, 30) mm; it can still turn every way. A shaft (radius 8 mm) stands in the "
                "bore (radius 15 mm, cylinder / cylinder `inside`: parallel axes 7 mm apart), in the lane "
                "and on the floor, at (97, 30, 0) mm; it can still spin. A roller (radius 8 mm) lies on "
                "the top (cylinder / plane: its axis parallel to the plane, 8 mm above it), along +X, its "
                "end at x = 60 mm and y = 10 mm; it can still roll about its axis. Each body keeps the "
                "branch it starts on.",
        "codes": [],
        "info": ["I6201"],
        "fails": False,
        "dof": dof,
        "free": per,
        "instances": instances_json(a, poses, {"base": "parts/base.tcad", "ball": "parts/ball.tcad",
                                               "shaft": "parts/shaft.tcad", "roller": "parts/roller.tcad"}),
    }
    bundle(case, {"parts/base.tcad": TBASE, "parts/ball.tcad": BALL, "parts/shaft.tcad": SHAFT,
                  "parts/roller.tcad": ROLLER, f"assemblies/{case}.tcad": TANGENT},
           f"assemblies/{case}.tcad", expected)


# --- 4. errors -------------------------------------------------------------------------------------------

def tangent_err(name, body):
    return (f"tcad 0.2\n\nassembly {name} \"Invalid\" {{\n"
            "  instance base = part(\"../parts/base.tcad\")\n"
            "  instance ball = part(\"../parts/ball.tcad\") at=(15 mm, 30 mm, 30 mm)\n"
            "  instance shaft = part(\"../parts/shaft.tcad\") at=(97 mm, 30 mm, 0 mm)\n\n  ground base\n\n"
            + body + "}\n")


def diagnostics():
    tparts = {"parts/base.tcad": TBASE, "parts/ball.tcad": BALL, "parts/shaft.tcad": SHAFT}
    cases = [
        ("asm_err_surface_frame", ["E6101"], "  mate t tangent(ball.centre, base.top)\n",
         "`tangent` takes a published face first; `ball.centre` is a connector frame."),
        ("asm_err_surface_faces", ["E6101"], "  mate t tangent(ball.skin, base.caps)\n",
         "`base.caps` publishes two faces; `tangent` takes one."),
        ("asm_err_surface_flag", ["E5001"], "  mate t tangent(ball.skin, base.top) inside\n",
         "`inside` and `outside` choose between contacts of two curved surfaces; against a plane the "
         "plane's normal gives the side."),
        ("asm_err_surface_drive", ["E5001"], "  mate t tangent(ball.skin, base.top) drive=5 mm\n",
         "`tangent` is not a joint: it has no coordinate to drive."),
        ("asm_err_surface_classic", ["E6101"], "  mate c concentric(shaft.skin, base.bore_wall)\n",
         "Classic mates take connector frames and their primitives, not published faces (use `tangent`)."),
        ("asm_err_surface_cam", ["E6101"], "  mate c cam(shaft.skin, base.top)\n",
         "A cam's profile is the section of faces parallel to one direction that close a loop; the top "
         "face alone is not."),
        ("asm_err_path_chain", ["E6101"], "  mate p path(ball.centre, base.post_side)\n",
         "`path` takes a published edge chain; `base.post_side` is a face."),
    ]
    for name, codes, body, note in cases:
        bundle(name, {**tparts, f"assemblies/{name}.tcad": tangent_err(name, body)},
               f"assemblies/{name}.tcad", {"codes": codes, "fails": True, "note": note})
    sparts = {"parts/plate.tcad": SLOT_PLATE, "parts/pin.tcad": PIN}
    name = "asm_err_path_beyond"
    bundle(name, {**sparts, f"assemblies/{name}.tcad": pin_slot_text(name, "80 mm", configs=False)},
           f"assemblies/{name}.tcad",
           {"codes": ["E6302"], "fails": True,
            "note": f"The slot's edge is {L_SLOT:.3f} mm long: `run.s` is limited to it, so driving it to "
                    "80 mm is outside the limits."})
    name = "asm_err_path_flag"
    bundle(name, {**sparts, f"assemblies/{name}.tcad": pin_slot_text(name, configs=False)
                  .replace("drive=travel tangent", "drive=travel inside tangent")},
           f"assemblies/{name}.tcad",
           {"codes": ["E5001"], "fails": True, "note": "`path` has no `inside` or `outside`."})


def main():
    cam_follower()
    pin_in_slot()
    tangent_case()
    diagnostics()


if __name__ == "__main__":
    main()
