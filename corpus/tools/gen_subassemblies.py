#!/usr/bin/env python3
"""Corpus cases for sub-assemblies and assembly configurations (spec/assembly.md § Sub-assemblies,
§ Configurations and suppression; issues #38 and #39).

The expected poses are built in closed form, then checked independently of that construction:

- the boom's angle comes from the cylinder's length by the law of cosines, and every joint of the
  parent and of the flexible cylinder (its slider and its drive through the override block) holds at
  the expected poses;
- the rigid cylinder's instances are its own solution (barrel at its origin, rod at the extension
  passed in), carried by the sub-assembly's placement;
- the degrees of freedom and the redundant mates are rank figures of a numerical Jacobian, as for the
  joints;
- in the configurations case, each configuration's instances are the base set less the suppressed
  ones, and each mate holds at the expected poses.

Usage: python3 corpus/tools/gen_subassemblies.py   (needs numpy; no build123d)
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_joints import BARREL, BARREL_FRAMES, EYE, EYE_FRAMES, ORIGIN_Z, JAsm, joint_frame  # noqa: E402
from gen_mates import SLAB, SLAB_FRAMES, as_json, fmt, frame, place, placement, pose_for, rot  # noqa: E402

# --- parts of the boom ----------------------------------------------------------------------------
# The base holds the boom's pivot O at its origin and the cylinder's pin A; the boom's pin B is at
# BOOM_PIN along its x axis. Every hinge axis is +Z, so the mechanism stays in the XY plane.

PIN_A = np.array([250.0, -60.0, 0.0])
BOOM_PIN = 400.0
ROD_LEN = 250.0
STROKE = 300.0

BASE = f"""tcad 0.2

part base "Base" {{
  sketch s on plane.XY {{
    rect r corner=(-40 mm, -100 mm) w=330 mm h=80 mm
  }}
  extrude body from s.r distance=-20 mm

  connector boom_pin origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector cyl_pin origin=({fmt(PIN_A[0])} mm, {fmt(PIN_A[1])} mm, 0 mm) z=+Z
}}
"""
BASE_FRAMES = {"origin": ORIGIN_Z, "boom_pin": ORIGIN_Z, "cyl_pin": frame(PIN_A, [0, 0, 1])}

BOOM = f"""tcad 0.2

part boom "Boom" {{
  sketch s on plane.XY {{
    rect r corner=(0 mm, -15 mm) w=600 mm h=30 mm
  }}
  extrude body from s.r distance=20 mm

  connector p origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector cyl_pin origin=({fmt(BOOM_PIN)} mm, 0 mm, 0 mm) z=+Z
}}
"""
BOOM_FRAMES = {"origin": ORIGIN_Z, "p": ORIGIN_Z, "cyl_pin": frame([BOOM_PIN, 0, 0], [0, 0, 1])}

# the cylinder's own parts: the bore along +Z, the pins across it (along +X)
CBARREL = """tcad 0.2

part barrel "Cylinder barrel" {
  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=20 mm
  }
  extrude body from s.c distance=200 mm

  connector bore origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector pin origin=(0 mm, 0 mm, 0 mm) z=+X
}
"""
CBARREL_FRAMES = {"origin": ORIGIN_Z, "bore": ORIGIN_Z, "pin": frame([0, 0, 0], [1, 0, 0])}

CROD = f"""tcad 0.2

part rod "Cylinder rod" {{
  sketch s on plane.XY {{
    circle c center=(0 mm, 0 mm) r=8 mm
  }}
  extrude body from s.c distance={fmt(ROD_LEN)} mm

  connector foot origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector eye origin=(0 mm, 0 mm, {fmt(ROD_LEN)} mm) z=+X
}}
"""
CROD_FRAMES = {"origin": ORIGIN_Z, "foot": ORIGIN_Z, "eye": frame([0, 0, ROD_LEN], [1, 0, 0])}

CYLINDER = f"""tcad 0.2

assembly cylinder "Hydraulic cylinder" {{
  param stroke = {fmt(STROKE)} mm
  param extension = 100 mm doc "Rod extension, the driving value"

  instance barrel = part("../parts/barrel.tcad")
  instance rod = part("../parts/rod.tcad")

  ground barrel

  mate stroke_j slider(rod.foot, barrel.bore) drive=extension min=0 mm max=stroke
}}
"""


def cylinder_alone(extension):
    """The cylinder solved alone: the barrel where it is grounded, the rod moved along the bore."""
    return {"barrel": placement(),
            "rod": pose_for(CROD_FRAMES["foot"], joint_frame("slider", CBARREL_FRAMES["bore"],
                                                             {"distance": extension}))}


def compose(outer, inner):
    (ro, to), (ri, ti) = outer, inner
    return ro @ ri, ro @ ti + to


# --- 1. asm_boom_mini: one cylinder flexible between base and boom, one rigid as a spare -----------

CYL_START = ([((0, 1, 0), -90), ((0, 0, 1), -90)], tuple(PIN_A))
SPARE_AT = ([((0, 1, 0), 90)], (0, -200, 0))
SPARE_EXTENSION = 40.0

BOOM_MINI = f"""tcad 0.2

assembly asm_boom_mini "Boom raised by a flexible cylinder" {{
  param lift = 100 mm doc "The cylinder's extension, passed to it"

  instance base = part("../parts/base.tcad")
  instance boom = part("../parts/boom.tcad") rotate=[(+Z, 50 deg)]
  instance cyl = assembly("cylinder.tcad") flexible at=({fmt(PIN_A[0])} mm, {fmt(PIN_A[1])} mm, 0 mm) rotate=[(+Y, -90 deg), (+Z, -90 deg)] {{
    extension = lift
  }}
  instance spare = assembly("cylinder.tcad") at=(0 mm, -200 mm, 0 mm) rotate=[(+Y, 90 deg)] {{
    extension = {fmt(SPARE_EXTENSION)} mm
  }}

  ground base

  mate hinge revolute(boom.p, base.boom_pin) min=0 deg max=110 deg
  mate cyl_base revolute(cyl.barrel.pin, base.cyl_pin)
  mate cyl_top revolute(cyl.rod.eye, boom.cyl_pin)

  config default low {{ lift = 50 mm }}
  config high {{ lift = 250 mm }}
}}
"""


def boom_angle(extension):
    """The boom's angle (degrees) from the cylinder's length by the law of cosines, boom up."""
    length = extension + ROD_LEN
    a, b = float(np.linalg.norm(PIN_A)), BOOM_PIN
    alpha = math.atan2(PIN_A[1], PIN_A[0])
    c = (a * a + b * b - length * length) / (2 * a * b)
    return math.degrees(alpha + math.acos(c))


def boom_poses(extension):
    theta = boom_angle(extension)
    pin_b = BOOM_PIN * np.array([math.cos(math.radians(theta)), math.sin(math.radians(theta)), 0.0])
    u = (pin_b - PIN_A) / np.linalg.norm(pin_b - PIN_A)
    if abs(np.linalg.norm(pin_b - PIN_A) - (extension + ROD_LEN)) > 1e-9:
        sys.exit("boom: the law of cosines does not close the loop")
    z = np.array([0.0, 0.0, 1.0])
    # the barrel's x (its pin's axis) is +Z, its z (the bore) along A -> B
    r = np.column_stack([z, np.cross(u, z), u])
    return {"base": placement(), "boom": (rot((0, 0, 1), theta), np.zeros(3)),
            "cyl_barrel": (r, PIN_A.copy()), "cyl_rod": (r, PIN_A + extension * u)}


def boom_assembly(extension):
    a = JAsm()
    a.add("base", BASE_FRAMES, placement(), grounded=True)
    a.add("boom", BOOM_FRAMES, placement([((0, 0, 1), 50)]))
    a.add("cyl_barrel", CBARREL_FRAMES, placement())
    a.add("cyl_rod", CROD_FRAMES, placement())
    a.mate("hinge", "revolute", "boom.p", "base.boom_pin", limits={"angle": (0.0, 110.0)})
    a.mate("cyl_base", "revolute", "cyl_barrel.pin", "base.cyl_pin")
    a.mate("cyl_top", "revolute", "cyl_rod.eye", "boom.cyl_pin")
    a.mate("cyl.stroke_j", "slider", "cyl_rod.foot", "cyl_barrel.bore", drive={"distance": extension},
           limits={"distance": (0.0, STROKE)})
    poses = boom_poses(extension)
    a.check("asm_boom_mini", poses)
    dof, per = a.freedom(poses)
    red = a.redundant(poses)
    assert dof == 0 and not per and not red, (dof, per, red)
    return a, poses


PATHS = {"base": "base", "boom": "boom", "cyl_barrel": "cyl.barrel", "cyl_rod": "cyl.rod"}
BOOM_FILES = {"base": "parts/base.tcad", "boom": "parts/boom.tcad", "cyl_barrel": "parts/barrel.tcad",
              "cyl_rod": "parts/rod.tcad"}


def boom_result(extension):
    a, poses = boom_assembly(extension)
    joints = {}
    for name, kind, *_ in a.mates:
        q = a.coords(poses, name)
        joints[name] = {c: float(v) for c, v in q.items()}
    if abs(joints["cyl.stroke_j"]["distance"] - extension) > 1e-9:
        sys.exit("boom: the cylinder's coordinate is not its extension")
    if abs(joints["hinge"]["angle"] - boom_angle(extension)) > 1e-9:
        sys.exit("boom: the hinge's angle is not the law of cosines'")
    inst = {PATHS[n]: {"file": BOOM_FILES[n], "config": None, **as_json(poses[n])} for n in a.inst}
    cyl = placement(*CYL_START)
    inst["cyl"] = {"file": "assemblies/cylinder.tcad", "config": None, **as_json(cyl)}
    spare = placement(*SPARE_AT)
    inst["spare"] = {"file": "assemblies/cylinder.tcad", "config": None, **as_json(spare)}
    for n, p in cylinder_alone(SPARE_EXTENSION).items():
        inst[f"spare.{n}"] = {"file": f"parts/{n}.tcad", "config": None, **as_json(compose(spare, p))}
    return {"instances": inst, "joints": joints, "active": a.active(poses)}


def boom_mini():
    case = "asm_boom_mini"
    base = boom_result(50.0)
    steps = 4
    sweep = {"param": "lift", "from": 50.0, "to": 250.0, "steps": steps,
             "results": [{"value": 50.0 + 50.0 * k, **boom_result(50.0 + 50.0 * k)} for k in range(steps + 1)]}
    expected = {
        "note": "A boom hinged on a grounded base and raised by a flexible cylinder sub-assembly between a "
                "pin of the base and a pin of the boom. The parent passes `lift` to the cylinder's "
                "`extension`, which drives the cylinder's own slider `cyl.stroke_j`; the boom's angle "
                "follows by the law of cosines (pivot to pins 257.1 and 400 mm, rod 250 mm). The "
                "cylinder's `ground barrel` is released: the barrel turns about its pin. The same cylinder "
                "is placed rigidly as `spare` at a 40 mm extension; it is one body that no mate refers to, "
                "so it stays where it is placed. The flexible cylinder's own frame stays at its "
                "placement. Three revolutes and a slider close a plane loop, so three equations repeat, "
                "but no mate is redundant as a whole. `low` (the default) and `high` are poses; `sweep` "
                "steps `lift` from 50 to 250 mm.",
        "codes": [],
        "fails": False,
        "dof": 0,
        **base,
        "poses": ["low", "high"],
        "configs": {"low": base, "high": boom_result(250.0)},
        "sweep": sweep,
    }
    bundle(case, {"parts/base.tcad": BASE, "parts/boom.tcad": BOOM, "parts/barrel.tcad": CBARREL,
                  "parts/rod.tcad": CROD, "assemblies/cylinder.tcad": CYLINDER,
                  f"assemblies/{case}.tcad": BOOM_MINI}, f"assemblies/{case}.tcad", expected)


# --- 2. asm_config_options: instance configurations and suppression per configuration ------------

CFG_ROD = """tcad 0.2

part rod "Rod" {
  param len = 250 mm

  sketch s on plane.XY {
    circle c center=(0 mm, 0 mm) r=8 mm
  }
  extrude body from s.c distance=len

  connector foot origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector tip origin=body.cap_end z=body.cap_end

  config default short { }
  config long { len = 350 mm }
}
"""

CONFIG_OPTIONS = """tcad 0.2

assembly asm_config_options "A cylinder in four variants" {
  param extension = 100 mm
  param with_guard = true

  instance barrel = part("../parts/barrel.tcad")
  instance rod = part("../parts/rod.tcad") config=short at=(0 mm, 0 mm, 50 mm)
  instance eye = part("../parts/eye.tcad") at=(0 mm, 0 mm, 360 mm)
  instance guard = part("../parts/slab.tcad") at=(40 mm, 0 mm, 0 mm) suppress if not with_guard

  ground barrel

  mate rod_in slider(rod.foot, barrel.bore) drive=extension min=0 mm max=300 mm
  mate eye_on fastened(eye.thread, rod.tip)
  mate guard_on fastened(guard.origin, barrel.bore) offset=(40 mm, 0 mm, 0 mm)

  config default standard { }
  config long {
    rod.config = long
    extension = 200 mm
  }
  config bare { with_guard = false }
  config no_eye { suppress eye }
}
"""


def config_result(extension=100.0, rod_len=250.0, guard=True, eye=True, rod_config="short"):
    a = JAsm()
    rod_frames = {"origin": ORIGIN_Z, "foot": ORIGIN_Z, "tip": frame([0, 0, rod_len], [0, 0, 1])}
    a.add("barrel", BARREL_FRAMES, placement(), grounded=True)
    a.add("rod", rod_frames, placement(at=(0, 0, 50)))
    poses = {"barrel": placement(),
             "rod": pose_for(rod_frames["foot"], joint_frame("slider", BARREL_FRAMES["bore"],
                                                             {"distance": extension}))}
    a.mate("rod_in", "slider", "rod.foot", "barrel.bore", drive={"distance": extension},
           limits={"distance": (0.0, 300.0)})
    files = {"barrel": "parts/barrel.tcad", "rod": "parts/rod.tcad"}
    configs = {"rod": rod_config}
    if eye:
        a.add("eye", EYE_FRAMES, placement(at=(0, 0, 360)))
        a.mate("eye_on", "fastened", "eye.thread", "rod.tip")
        poses["eye"] = pose_for(EYE_FRAMES["thread"], place(poses["rod"], rod_frames["tip"]))
        files["eye"] = "parts/eye.tcad"
    if guard:
        a.add("guard", SLAB_FRAMES, placement(at=(40, 0, 0)))
        a.mate("guard_on", "fastened", "guard.origin", "barrel.bore", offset=(40, 0, 0))
        poses["guard"] = placement(at=(40, 0, 0))
        files["guard"] = "parts/slab.tcad"
    a.check("asm_config_options", poses)
    dof, per = a.freedom(poses)
    assert dof == 0 and not per and not a.redundant(poses), (dof, per)
    inst = {n: {"file": files[n], "config": configs.get(n), **as_json(poses[n])} for n in a.inst}
    joints = {"rod_in": {"distance": float(a.coords(poses, "rod_in")["distance"])}}
    return {"instances": inst, "joints": joints, "active": a.active(poses),
            "info": [] if guard and eye else ["I6202"]}


def config_options():
    case = "asm_config_options"
    base = config_result()
    configs = {"standard": base,
               "long": config_result(extension=200.0, rod_len=350.0, rod_config="long"),
               "bare": config_result(guard=False),
               "no_eye": config_result(eye=False)}
    expected = {
        "note": "A rod slides in a grounded barrel, an eye is fastened on the rod's tip and a guard on the "
                "barrel. `long` builds the rod in its configuration `long` (`rod.config = long`, 350 mm "
                "instead of 250 mm), so the eye moves with its tip, and drives the rod further. `bare` "
                "makes the guard's `suppress if` hold, and `no_eye` suppresses the eye by name: each "
                "suppresses the instance's mate with it (I6202). Every configuration is fully "
                "constrained; `info` under each configuration lists its notes.",
        "codes": [],
        "fails": False,
        "dof": 0,
        **{k: v for k, v in base.items() if k != "info"},
        "info": base["info"],
        # `standard` overrides nothing; `long` chooses a configuration of `rod`, which is not a pose
        "poses": ["standard"],
        "configs": configs,
    }
    bundle(case, {"parts/barrel.tcad": BARREL, "parts/rod.tcad": CFG_ROD, "parts/eye.tcad": EYE,
                  "parts/slab.tcad": SLAB, f"assemblies/{case}.tcad": CONFIG_OPTIONS},
           f"assemblies/{case}.tcad", expected)


# --- 3. invalid assemblies ---------------------------------------------------------------------

def boom_variant(name, instances, mates, configs=""):
    return (f"tcad 0.2\n\nassembly {name} \"Invalid\" {{\n  param lift = 100 mm\n\n"
            "  instance base = part(\"../parts/base.tcad\")\n"
            "  instance boom = part(\"../parts/boom.tcad\") rotate=[(+Z, 50 deg)]\n"
            + instances + "\n  ground base\n\n"
            "  mate hinge revolute(boom.p, base.boom_pin) min=0 deg max=110 deg\n" + mates + configs + "}\n")


FLEX = ("  instance cyl = assembly(\"cylinder.tcad\") flexible at=(250 mm, -60 mm, 0 mm) "
        "rotate=[(+Y, -90 deg), (+Z, -90 deg)] {\n    extension = lift\n  }\n")
RIGID = "  instance cyl = assembly(\"cylinder.tcad\") at=(250 mm, -60 mm, 0 mm) rotate=[(+Y, -90 deg), (+Z, -90 deg)]\n"
LOOP = "  mate cyl_base revolute(cyl.barrel.pin, base.cyl_pin)\n  mate cyl_top revolute(cyl.rod.eye, boom.cyl_pin)\n"


def config_variant(name, extra="", configs=""):
    return CONFIG_OPTIONS.replace("asm_config_options \"A cylinder in four variants\"",
                                  f"{name} \"Invalid\"").replace(
        "  config default standard { }\n",
        # the case's own configuration is the default, which is the one built
        ("  config standard { }\n" if configs else "  config default standard { }\n") + configs).replace(
        "  ground barrel\n", "  ground barrel\n" + extra)


def diagnostics():
    boom_files = {"parts/base.tcad": BASE, "parts/boom.tcad": BOOM, "parts/barrel.tcad": CBARREL,
                  "parts/rod.tcad": CROD, "assemblies/cylinder.tcad": CYLINDER}
    cfg_files = {"parts/barrel.tcad": BARREL, "parts/rod.tcad": CFG_ROD, "parts/eye.tcad": EYE,
                 "parts/slab.tcad": SLAB}
    cases = [
        ("asm_err_sub_rigid_joint", ["E6001"], boom_files,
         boom_variant("asm_err_sub_rigid_joint", RIGID, "  mate cyl_base revolute(cyl.barrel.pin, base.cyl_pin)\n"
                      "  mate c couple(hinge.angle, cyl.stroke_j) ratio=0.1 deg/mm\n"),
         "`cyl` is rigid: its joint `stroke_j` is not a joint of the parent, so a coupling cannot name it "
         "(the message suggests `flexible`)."),
        ("asm_err_sub_flexible_part", ["E5001"], boom_files,
         boom_variant("asm_err_sub_flexible_part", FLEX.replace("instance cyl", "instance spare_boom = "
                      "part(\"../parts/boom.tcad\") flexible\n  instance cyl"), LOOP),
         "`flexible` belongs to sub-assemblies; a part is always one body."),
        ("asm_err_sub_flexible_value", ["E5001"], boom_files,
         boom_variant("asm_err_sub_flexible_value", FLEX.replace("flexible", "flexible=true"), LOOP),
         "`flexible` is a flag and takes no value."),
        ("asm_err_config_instance", ["E6006"], cfg_files,
         config_variant("asm_err_config_instance", configs="  config default odd {\n    rod.config = longer\n  }\n"),
         "The rod's file declares `short` and `long`, not `longer` (the message suggests `long`)."),
        ("asm_err_config_unknown_instance", ["E6001"], cfg_files,
         config_variant("asm_err_config_unknown_instance", configs="  config default odd {\n    rdo.config = long\n  }\n"),
         "There is no instance `rdo` (the message suggests `rod`)."),
        ("asm_err_config_value", ["E5001"], cfg_files,
         config_variant("asm_err_config_value", configs="  config default odd {\n    rod.config = 3 mm\n  }\n"),
         "`<instance>.config` takes the name of a configuration, not a value."),
        ("asm_err_config_nested", ["E5001"], boom_files,
         boom_variant("asm_err_config_nested", FLEX, LOOP, "  config default odd {\n    cyl.rod.config = long\n  }\n"),
         "A configuration chooses configurations of this file's own instances; a nested one is chosen in "
         "the sub-assembly's file."),
        ("asm_err_suppress_if_type", ["E2601"], cfg_files,
         config_variant("asm_err_suppress_if_type").replace("suppress if not with_guard", "suppress if 3 mm"),
         "A `suppress if` condition must be boolean."),
    ]
    for name, codes, files, text, note in cases:
        bundle(name, {**files, f"assemblies/{name}.tcad": text}, f"assemblies/{name}.tcad",
               {"codes": codes, "fails": True, "note": note})


def main():
    boom_mini()
    config_options()
    diagnostics()


if __name__ == "__main__":
    main()
