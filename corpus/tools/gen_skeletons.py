#!/usr/bin/env python3
"""Corpus cases for skeletons and `uses` (spec/assembly.md § Skeleton; issue #41).

A skeleton with no solid lays out a frame: its span, the gap between two rails, the rails' profile, a
spine line and the frames where the rails go. Two rails read the span and extrude the skeleton's
section; a crossbar sweeps a circle on a skeleton plane along the skeleton's spine and takes a
skeleton connector as its own. The assembly places the skeleton, mates the parts to it, and has a
second configuration that widens the layout through the skeleton's own configuration.

The expected values are computed here and checked independently of that construction:

- volumes in closed form (a 40 x 30 rectangle over the span; a circle of radius 10 mm over the gap);
- the placements solve the mates (residuals zero, no degrees of freedom left);
- the rail's `end`, built from the span it reads, lands on the skeleton's far end, and the crossbar's
  `center`, taken from the skeleton, coincides with the skeleton instance's `center`, in each
  configuration;
- source hashes and `bundle.lock` written out byte for byte from spec/bundle.md § Source hash.

Usage: python3 corpus/tools/gen_skeletons.py   (needs numpy; no build123d)
"""
import hashlib
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_mates import as_json, frame, place, placement, pose_for  # noqa: E402
from gen_patterns import PAsm, frame_pose  # noqa: E402

SPANS = {"narrow": 800.0, "wide": 1200.0}
GAP = 300.0
RAIL_W, RAIL_H = 40.0, 30.0
BAR_R = 10.0

LAYOUT = """tcad 0.2

part frame_layout "Frame layout" {
  param span = 800 mm range(400 mm, 1600 mm)
  param gap = 300 mm
  param rail_w = 40 mm
  param rail_h = 30 mm

  point a_start at=(0 mm, gap / 2, 0 mm)
  point b_start at=(0 mm, -gap / 2, 0 mm)
  plane bar_plane from=plane.XZ offset=gap / 2

  sketch rail_profile on plane.YZ {
    rect r center=(0 mm, 0 mm) w=rail_w h=rail_h
  }
  sketch spine on plane.XY {
    line bar start=(span / 2, -gap / 2) end=(span / 2, gap / 2)
  }

  connector rail_a_seat origin=a_start z=+Z
  connector rail_b_seat origin=b_start z=+Z
  connector center origin=(span / 2, 0 mm, 0 mm) z=+Z x=+Y

  config default narrow { }
  config wide { span = 1200 mm }
}
"""

RAIL = """tcad 0.2

part rail "Rail, as long as the layout's span" {
  uses layout = skeleton("../skeletons/frame_layout.tcad")
  param len = layout.span

  extrude body from layout.rail_profile.r distance=len

  connector seat origin=(0 mm, 0 mm, 0 mm) z=+Z
  connector end origin=(len, 0 mm, 0 mm) z=+X

  config default narrow { }
  config wide { layout.config = wide }
}
"""

CROSSBAR = """tcad 0.2

part crossbar "Crossbar along the layout's spine" {
  uses layout = skeleton("../skeletons/frame_layout.tcad")

  sketch profile on layout.bar_plane {
    circle c center=(layout.span / 2, 0 mm) r=10 mm
  }
  sweep bar from profile.c path=layout.spine.bar

  connector center csys=layout.center

  config default narrow { }
  config wide { layout.config = wide }
}
"""

ASM = """tcad 0.2

assembly asm_skeleton_frame "Frame laid out by a skeleton" {
  instance layout = skeleton("../skeletons/frame_layout.tcad") at=(100 mm, 50 mm, 0 mm) rotate=[(+Z, 30 deg)]
  instance rail_a = part("../parts/rail.tcad")
  instance rail_b = part("../parts/rail.tcad")
  instance crossbar = part("../parts/crossbar.tcad")

  ground layout

  mate a_on fastened(rail_a.seat, layout.rail_a_seat)
  mate b_on fastened(rail_b.seat, layout.rail_b_seat)
  mate bar_on fastened(crossbar.origin, layout.origin)

  config default narrow { }
  config wide {
    layout.config = wide
    rail_a.config = wide
    rail_b.config = wide
    crossbar.config = wide
  }

  tag rail_a_end = rail_a.end
  tag bar_center = crossbar.center
  tag layout_center = layout.center
}
"""

FILES = {"skeletons/frame_layout.tcad": LAYOUT, "parts/rail.tcad": RAIL, "parts/crossbar.tcad": CROSSBAR}


# --- frames of each file, in its own frame, for a span ---------------------------------------------

def layout_frames(span):
    return {"origin": frame([0, 0, 0], [0, 0, 1]),
            "rail_a_seat": frame([0, GAP / 2, 0], [0, 0, 1]),
            "rail_b_seat": frame([0, -GAP / 2, 0], [0, 0, 1]),
            "center": frame([span / 2, 0, 0], [0, 0, 1], [0, 1, 0])}


def rail_frames(span):
    return {"origin": frame([0, 0, 0], [0, 0, 1]), "seat": frame([0, 0, 0], [0, 0, 1]),
            "end": frame([span, 0, 0], [1, 0, 0])}


def crossbar_frames(span):
    # `center` is the skeleton's, read in the skeleton's frame, which is the crossbar's
    return {"origin": frame([0, 0, 0], [0, 0, 1]), "center": layout_frames(span)["center"]}


# --- hashes (spec/bundle.md § Source hash, with the `uses:` piece of spec/assembly.md § Skeleton) -----

def source_hash(text, config="", uses=()):
    h = hashlib.sha256()

    def piece(label, data):
        label = label.encode()
        h.update(struct.pack("<Q", len(label)) + label + struct.pack("<Q", len(data)) + data)

    piece("tcad-source-v1", b"")
    piece("text", text.encode())
    piece("config", config.encode())
    for alias, digest in uses:
        piece(f"uses:{alias}", digest.encode())
    return "sha256:" + h.hexdigest()


def part_hashes(text):
    """The source hash of a part that uses the layout, per configuration: the layout under the same
    configuration (both parts choose the layout's configuration of their own configuration's name)."""
    return {c: source_hash(text, c, [("layout", source_hash(LAYOUT, c))]) for c in SPANS}


def lock(files):
    lines = ['format = "0.1"', "", "[files]"]
    for key in sorted(files, key=lambda k: k.encode()):
        lines.append(f'"{key}" = "{source_hash(files[key])}"')
    return "\n".join(lines) + "\n"


# --- the solution under one configuration ---------------------------------------------------------

LAYOUT_POSE = placement([((0, 0, 1), 30)], (100, 50, 0))


def solve(case, spans):
    """spans: the span each instance's file is built with, {instance: span}."""
    lf = layout_frames(spans["layout"])
    a = PAsm()
    poses = {"layout": LAYOUT_POSE}
    a.add("layout", lf, LAYOUT_POSE, grounded=True)
    frames = {"rail_a": rail_frames(spans["rail_a"]), "rail_b": rail_frames(spans["rail_b"]),
              "crossbar": crossbar_frames(spans["crossbar"])}
    for name, mine, theirs in (("rail_a", "seat", "rail_a_seat"), ("rail_b", "seat", "rail_b_seat"),
                               ("crossbar", "origin", "origin")):
        poses[name] = pose_for(frames[name][mine], place(LAYOUT_POSE, lf[theirs]))
        a.add(name, frames[name], poses[name])
    a.mate("a_on", "fastened", "rail_a.seat", "layout.rail_a_seat")
    a.mate("b_on", "fastened", "rail_b.seat", "layout.rail_b_seat")
    a.mate("bar_on", "fastened", "crossbar.origin", "layout.origin")
    a.check(case, poses)
    dof, per = a.freedom(poses)
    assert dof == 0 and not per and not a.redundant(poses), (dof, per)
    return poses, frames, lf


def same_frame(case, f, g):
    if any(np.max(np.abs(np.asarray(x) - np.asarray(y))) > 1e-9 for x, y in zip(f, g)):
        sys.exit(f"{case}: frames differ:\n{f}\n{g}")


def results(case, config, file_config=None):
    """Instances, references and volumes when every instance builds `config`, except those that
    `file_config` gives another configuration."""
    cfg = {n: config for n in ("layout", "rail_a", "rail_b", "crossbar")}
    cfg.update(file_config or {})
    spans = {n: SPANS[c] for n, c in cfg.items()}
    poses, frames, lf = solve(case, spans)
    # independent checks: a rail that reads the layout's span ends where its layout ends
    for r, seat in (("rail_a", "rail_a_seat"), ("rail_b", "rail_b_seat")):
        far = place(LAYOUT_POSE, lf[seat])[0] + spans[r] * LAYOUT_POSE[0] @ np.array([1.0, 0, 0])
        if np.linalg.norm(place(poses[r], frames[r]["end"])[0] - far) > 1e-9:
            sys.exit(f"{case}: {r} does not end at the layout's far end")
    if spans["crossbar"] == spans["layout"]:
        same_frame(case, place(poses["crossbar"], frames["crossbar"]["center"]),
                   place(LAYOUT_POSE, lf["center"]))
    files = {"layout": "skeletons/frame_layout.tcad", "rail_a": "parts/rail.tcad", "rail_b": "parts/rail.tcad",
             "crossbar": "parts/crossbar.tcad"}
    # `config`: the configuration each instance builds, resolved (the file's default by name)
    inst = {n: {"file": files[n], "config": cfg[n], **as_json(poses[n])} for n in files}
    volumes = {n: RAIL_W * RAIL_H * spans[n] for n in ("rail_a", "rail_b")}
    volumes["crossbar"] = math.pi * BAR_R ** 2 * GAP
    refs = {"rail_a_end": as_json(frame_pose(place(poses["rail_a"], frames["rail_a"]["end"]))),
            "bar_center": as_json(frame_pose(place(poses["crossbar"], frames["crossbar"]["center"]))),
            "layout_center": as_json(frame_pose(place(LAYOUT_POSE, lf["center"])))}
    return inst, refs, volumes


def frame_case():
    case = "asm_skeleton_frame"
    inst, refs, vol = results(case, "narrow")
    winst, wrefs, wvol = results(case, "wide")
    files = {**FILES, f"assemblies/{case}.tcad": ASM}
    lock_text = lock(files)
    expected = {
        "note": "A skeleton with no solid lays out a frame. Two rails read its span and extrude its "
                "section; a crossbar sweeps a circle on a skeleton plane along the skeleton's spine and "
                "takes a skeleton connector as its own. The rails are mated to skeleton connectors, the "
                "crossbar's origin to the skeleton's. The configuration `wide` widens the layout through "
                "the skeleton's own configuration, which the assembly and each part choose: the rails "
                "grow, the crossbar moves to the new middle. The skeleton instance adds no volume.",
        "codes": [],
        "strict_codes": [],
        "fails": False,
        "dof": 0,
        "free": {},
        "info": [],
        "instances": inst,
        "references": refs,
        "volumes_mm3": vol,
        "joints": {},
        "active": [],
        "configs": {"narrow": {"instances": inst, "references": refs, "volumes_mm3": vol, "joints": {},
                               "active": []},
                    "wide": {"instances": winst, "references": wrefs, "volumes_mm3": wvol, "joints": {},
                             "active": []}},
        "source_hashes": {"parts/rail.tcad": part_hashes(RAIL), "parts/crossbar.tcad": part_hashes(CROSSBAR),
                          "skeletons/frame_layout.tcad": {c: source_hash(LAYOUT, c) for c in SPANS}},
        "lock_written": True,
    }
    bundle(case, {**files, "bundle.lock": lock_text}, f"assemblies/{case}.tcad", expected)


def mismatch_case():
    case = "asm_skeleton_mismatch"
    text = ASM.replace("asm_skeleton_frame \"Frame laid out by a skeleton\"",
                       f"{case} \"Rail built for another layout\"")
    old = "  config default narrow { }\n"
    assert old in text
    text = text.replace(old, "  config default narrow { rail_b.config = wide }\n")
    inst, refs, vol = results(case, "narrow", {"rail_b": "wide"})
    winst, wrefs, wvol = results(case, "wide")
    expected = {
        "note": "As asm_skeleton_frame, but the default configuration `narrow` builds `rail_b` in its "
                "configuration `wide`, which reads the wide layout while the assembly places the narrow "
                "one: W6016 names `rail_b`, the skeleton and both configurations. The assembly is still "
                "solved and built, `rail_b` as long as the wide span. In `wide` everything agrees.",
        "codes": ["W6016"],
        "fails": False,
        "dof": 0,
        "free": {},
        "info": [],
        "joints": {},
        "active": [],
        "instances": inst,
        "references": refs,
        "volumes_mm3": vol,
        "configs": {"narrow": {"instances": inst, "references": refs, "volumes_mm3": vol, "joints": {},
                               "active": []},
                    "wide": {"instances": winst, "references": wrefs, "volumes_mm3": wvol, "joints": {},
                             "active": []}},
    }
    bundle(case, {**FILES, f"assemblies/{case}.tcad": text}, f"assemblies/{case}.tcad", expected)


HOLDER = """tcad 0.2

assembly holder "Holder" {
  instance bar = part("../parts/crossbar.tcad")

  ground bar
}
"""


def diagnostics():
    # (case, codes, file, old, new, note)
    cases = [
        ("asm_err_skeleton_cycle", ["E6004"], "skeletons/frame_layout.tcad", "  param span",
         "  uses rail = skeleton(\"../parts/rail.tcad\")\n  param span",
         "The layout uses the rail, which uses the layout."),
        ("asm_err_skeleton_missing", ["E6002"], "parts/rail.tcad", "skeletons/frame_layout.tcad",
         "skeletons/frame_layot.tcad", "The rail uses a skeleton file that does not exist."),
        ("asm_err_skeleton_not_part", ["E6002"], "parts/rail.tcad", "../skeletons/frame_layout.tcad",
         "../assemblies/holder.tcad", "`skeleton(...)` names an assembly."),
        ("asm_err_skeleton_unknown_name", ["E2102"], "parts/rail.tcad", "param len = layout.span",
         "param len = layout.spam", "The layout has no parameter `spam` (the message suggests `span`)."),
        ("asm_err_skeleton_feature", ["E2102"], "skeletons/frame_layout.tcad", "  sketch spine",
         "  extrude pad from rail_profile.r distance=5 mm\n\n  sketch spine",
         None),
        ("asm_err_skeleton_config", ["E6006"], "parts/rail.tcad", "skeleton(\"../skeletons/frame_layout.tcad\")",
         "skeleton(\"../skeletons/frame_layout.tcad\") config=wider",
         "The layout has no configuration `wider`."),
        ("asm_err_skeleton_alias_config", ["E6006"], "parts/rail.tcad", "{ layout.config = wide }",
         "{ layout.config = wider }", "The rail's configuration chooses a layout configuration that does not exist."),
        ("asm_err_skeleton_write", ["E2401"], "parts/rail.tcad", "{ layout.config = wide }",
         "{ layout.span = 1200 mm }", "A part cannot override a skeleton's parameter."),
        ("asm_err_skeleton_before", ["E2103"], "parts/rail.tcad",
         "  uses layout = skeleton(\"../skeletons/frame_layout.tcad\")\n  param len = layout.span\n",
         "  param len = layout.span\n  uses layout = skeleton(\"../skeletons/frame_layout.tcad\")\n",
         "The alias is used before the `uses` that declares it."),
        ("asm_err_skeleton_clash", ["E2101"], "parts/rail.tcad", "  uses layout",
         "  param layout = 3 mm\n  uses layout", "The alias clashes with a parameter."),
        ("asm_err_skeleton_override", ["E5001"], "asm", "rotate=[(+Z, 30 deg)]\n",
         "rotate=[(+Z, 30 deg)] {\n    span = 900 mm\n  }\n",
         "An assembly does not change the layout it places: a skeleton instance takes no override block."),
        ("asm_err_skeleton_flexible", ["E5001"], "asm", "rotate=[(+Z, 30 deg)]\n",
         "rotate=[(+Z, 30 deg)] flexible\n", "`flexible` is for sub-assemblies."),
        ("asm_err_skeleton_pattern", ["E5001"], "asm", "\n  config default narrow",
         "\n  pattern layouts of=[layout] dir=+X count=2 spacing=1000 mm\n\n  config default narrow",
         "A pattern may not copy a skeleton instance."),
    ]
    for name, codes, path, old, new, note in cases:
        files = dict(FILES)
        asm = ASM.replace("asm_skeleton_frame \"Frame laid out by a skeleton\"", f"{name} \"Invalid\"")
        key = f"assemblies/{name}.tcad" if path == "asm" else path
        files[f"assemblies/{name}.tcad"] = asm
        assert old in files[key], (name, old)
        files[key] = files[key].replace(old, new, 1)
        if name == "asm_err_skeleton_not_part":
            files["assemblies/holder.tcad"] = HOLDER
        if name == "asm_err_skeleton_feature":
            # the crossbar refers to a face of the layout's solid, which `uses` does not make visible
            old2 = "  connector center csys=layout.center\n"
            files["parts/crossbar.tcad"] = files["parts/crossbar.tcad"].replace(
                old2, old2 + "  connector top origin=layout.pad.cap_end z=+X\n")
            note = ("The layout has a solid `pad`; the crossbar names its face `layout.pad.cap_end`. A part "
                    "sees only a skeleton's parameters, datums, sketches and connectors.")
        bundle(name, files, f"assemblies/{name}.tcad", {"codes": codes, "fails": True, "note": note})


def main():
    frame_case()
    mismatch_case()
    diagnostics()


if __name__ == "__main__":
    main()
