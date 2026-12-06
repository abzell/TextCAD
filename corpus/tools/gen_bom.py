#!/usr/bin/env python3
"""Corpus cases for bills of materials (spec/assembly.md § BOM; issue #42).

A frame carries two posts (a made sub-assembly with a pattern of purchased bolts), a purchased gear
motor (a sub-assembly listed as one piece), a phantom spacer kit (dissolved into the frame), spacers
with a pattern and one with an override block, an excluded shim and a label without a material. A
second case numbers the same frame by part number; a third mirrors a bracket and a tab.

The expected BOMs are computed here from a description of the files (not from their text) by the
rules of § BOM, and checked independently of that computation:

- every flat quantity equals the number of placed part instances of that file (and key) that are not
  suppressed, excluded or inside a purchased sub-assembly, counted from the instance list;
- each level's item numbers are distinct, pinned lines keep their pins, the others fill the gaps;
- masses in closed form (boxes and cylinders times density, or `meta mass`).

Usage: python3 corpus/tools/gen_bom.py   (needs numpy; no build123d)
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_mates import frame, place, placement  # noqa: E402
from gen_patterns import compose, entry, reflect  # noqa: E402

G_CM3 = 1e-6  # kg per mm^3 for 1 g/cm^3


def box(name, title, w, d, h, material=None, meta="", extra=""):
    mat = f"  material \"{material[0]}\" density={material[1]:g} g/cm^3\n" if material else ""
    return f"""tcad 0.2

part {name} "{title}" {{
{mat}  meta {meta}

  sketch s on plane.XY {{
    rect r corner=(0 mm, 0 mm) w={w:g} mm h={d:g} mm
  }}
  extrude body from s.r distance={h:g} mm
{extra}}}
"""


def cylinder(name, title, r, h, material, meta, param=""):
    height = "h" if param else f"{h:g} mm"
    return f"""tcad 0.2

part {name} "{title}" {{
  material "{material[0]}" density={material[1]:g} g/cm^3
  meta {meta}
{param}
  sketch s on plane.XY {{
    circle c center=(0 mm, 0 mm) r={r:g} mm
  }}
  extrude body from s.c distance={height}
}}
"""


S235 = ("S235", 7.85)
AL = ("6061", 2.70)
STEEL = ("8.8 steel", 7.85)
PA6 = ("PA6", 1.14)
CAST = ("AlSi10Mg", 2.68)

PLATE = box("plate", "Base plate", 200, 100, 10, S235, 'number="BP-200" revision="B"',
            "\n  connector mid origin=(100 mm, 50 mm, 10 mm) z=+Z\n")
BLOCK = box("block", "Post block", 20, 20, 40, AL, 'number="PB-40"')
LABEL = box("label", "Label", 30, 10, 1, None, 'number="LB-1"')
HOUSING = box("housing", "Motor housing", 60, 40, 40, CAST, 'number="GM-24-H"')
BRACKET = box("bracket", "Bracket", 40, 20, 5, AL, 'number="BK-1" mirrored_number="BK-1-R"')
TAB = box("tab", "Tab", 10, 10, 2, S235, 'number="TB-1"')
BOLT = cylinder("bolt", "Hex bolt M6 x 20", 3, 20, STEEL,
                'number="ISO4017-M6x20" kind=purchased vendor="Fastco" vendor_number="FC-6020" mass=0.006 kg')
SHAFT = cylinder("shaft", "Motor shaft", 4, 30, STEEL, 'number="GM-24-S"')
SPACER = cylinder("spacer", "Spacer", 8, None, PA6, 'number="SP-16"',
                  "  param h = 10 mm range(5 mm, 40 mm)\n")

POST = """tcad 0.2

assembly post "Post" {
  meta number="PA-1"

  instance block = part("../parts/block.tcad")
  instance bolt = part("../parts/bolt.tcad") at=(5 mm, 10 mm, 40 mm)

  ground block

  pattern bolts of=[bolt] dir=+X count=2 spacing=10 mm
}
"""

MOTOR = """tcad 0.2

assembly motor "Gear motor 24 V" {
  meta number="GM-24" kind=purchased vendor="Drives Ltd" vendor_number="DL-24-50" mass=1.2 kg

  instance housing = part("../parts/housing.tcad")
  instance shaft = part("../parts/shaft.tcad") at=(30 mm, 20 mm, 40 mm)

  ground housing
}
"""

KIT = """tcad 0.2

assembly kit "Spacer kit" {
  meta kind=phantom

  instance s1 = part("../parts/spacer.tcad")
  instance s2 = part("../parts/spacer.tcad") at=(20 mm, 0 mm, 0 mm)
  instance label = part("../parts/label.tcad") at=(0 mm, 15 mm, 0 mm)

  ground s1
}
"""


def frame_asm(name, title, bom):
    return f"""tcad 0.2

assembly {name} "{title}" {{
  meta number="FR-1" revision="A"
  {bom}

  instance base = part("../parts/plate.tcad")
  instance post_a = assembly("post.tcad") at=(20 mm, 20 mm, 10 mm)
  instance post_b = assembly("post.tcad") at=(160 mm, 20 mm, 10 mm)
  instance motor = assembly("motor.tcad") at=(100 mm, 10 mm, 10 mm) item=7
  instance kit = assembly("kit.tcad") at=(60 mm, 70 mm, 10 mm)
  instance spacer = part("../parts/spacer.tcad") at=(110 mm, 80 mm, 10 mm)
  instance tall = part("../parts/spacer.tcad") at=(180 mm, 80 mm, 10 mm) {{ h = 25 mm }}
  instance shim = part("../parts/label.tcad") at=(0 mm, 0 mm, -1 mm) bom=exclude
  instance tag_plate = part("../parts/label.tcad") at=(85 mm, 85 mm, 10 mm)

  ground base

  pattern spacers of=[spacer] dir=+X count=3 spacing=20 mm

  config default full {{ }}
  config lite {{ suppress post_b, spacers.i3 }}
}}
"""


MIRROR = """tcad 0.2

assembly asm_bom_mirror "Mirrored bracket and tab" {
  bom

  instance base = part("../parts/plate.tcad")
  instance left = part("../parts/bracket.tcad") at=(20 mm, 20 mm, 10 mm)
  instance left_tab = part("../parts/tab.tcad") at=(40 mm, 60 mm, 10 mm)

  ground base

  mirror_instance right of=left plane=base.mid.yz
  mirror_instance right_tab of=left_tab plane=base.mid.yz

  config default std { }
}
"""

PART_FILES = {"parts/plate.tcad": PLATE, "parts/block.tcad": BLOCK, "parts/label.tcad": LABEL,
              "parts/housing.tcad": HOUSING, "parts/bracket.tcad": BRACKET, "parts/tab.tcad": TAB,
              "parts/bolt.tcad": BOLT, "parts/shaft.tcad": SHAFT, "parts/spacer.tcad": SPACER}
SUB_FILES = {"assemblies/post.tcad": POST, "assemblies/motor.tcad": MOTOR, "assemblies/kit.tcad": KIT}


# --- the files, described --------------------------------------------------------------------------

def part(desc, number, material, volume, kind="made", mass=None, **meta):
    return {"type": "part", "description": desc, "material": material, "volume": volume,
            "meta": {"number": number, "kind": kind, "mass": mass, **meta}}


def cyl(r, h):
    return math.pi * r * r * h


FILES = {
    "parts/plate.tcad": part("Base plate", "BP-200", S235, lambda o: 200 * 100 * 10, revision="B"),
    "parts/block.tcad": part("Post block", "PB-40", AL, lambda o: 20 * 20 * 40),
    "parts/label.tcad": part("Label", "LB-1", None, lambda o: 30 * 10 * 1),
    "parts/housing.tcad": part("Motor housing", "GM-24-H", CAST, lambda o: 60 * 40 * 40),
    "parts/bracket.tcad": part("Bracket", "BK-1", AL, lambda o: 40 * 20 * 5, mirrored_number="BK-1-R"),
    "parts/tab.tcad": part("Tab", "TB-1", S235, lambda o: 10 * 10 * 2),
    "parts/bolt.tcad": part("Hex bolt M6 x 20", "ISO4017-M6x20", STEEL, lambda o: cyl(3, 20),
                            kind="purchased", mass=0.006, vendor="Fastco", vendor_number="FC-6020"),
    "parts/shaft.tcad": part("Motor shaft", "GM-24-S", STEEL, lambda o: cyl(4, 30)),
    "parts/spacer.tcad": part("Spacer", "SP-16", PA6, lambda o: cyl(8, dict(o).get("h", 10.0))),
}


def inst(name, file, at=(0, 0, 0), bom=None, item=None, overrides=(), mirror=False):
    return {"name": name, "file": file, "at": np.array(at, float), "bom": bom, "item": item,
            "overrides": tuple(overrides), "mirror": mirror}


# members of each assembly in statement order; a pattern's copies follow its statement
FILES["assemblies/post.tcad"] = {
    "type": "assembly", "description": "Post", "meta": {"number": "PA-1", "kind": "made"},
    "members": [inst("block", "parts/block.tcad"), inst("bolt", "parts/bolt.tcad", (5, 10, 40)),
                inst("bolts.i2.bolt", "parts/bolt.tcad", (15, 10, 40))]}
FILES["assemblies/motor.tcad"] = {
    "type": "assembly", "description": "Gear motor 24 V",
    "meta": {"number": "GM-24", "kind": "purchased", "vendor": "Drives Ltd", "vendor_number": "DL-24-50",
             "mass": 1.2},
    "members": [inst("housing", "parts/housing.tcad"), inst("shaft", "parts/shaft.tcad", (30, 20, 40))]}
FILES["assemblies/kit.tcad"] = {
    "type": "assembly", "description": "Spacer kit", "meta": {"kind": "phantom"},
    "members": [inst("s1", "parts/spacer.tcad"), inst("s2", "parts/spacer.tcad", (20, 0, 0)),
                inst("label", "parts/label.tcad", (0, 15, 0))]}


def frame_members(suppressed):
    m = [inst("base", "parts/plate.tcad"),
         inst("post_a", "assemblies/post.tcad", (20, 20, 10)),
         inst("post_b", "assemblies/post.tcad", (160, 20, 10)),
         inst("motor", "assemblies/motor.tcad", (100, 10, 10), item=7),
         inst("kit", "assemblies/kit.tcad", (60, 70, 10)),
         inst("spacer", "parts/spacer.tcad", (110, 80, 10)),
         inst("tall", "parts/spacer.tcad", (180, 80, 10), overrides=(("h", 25.0),)),
         inst("shim", "parts/label.tcad", (0, 0, -1), bom="exclude"),
         inst("tag_plate", "parts/label.tcad", (85, 85, 10)),
         inst("spacers.i2.spacer", "parts/spacer.tcad", (130, 80, 10)),
         inst("spacers.i3.spacer", "parts/spacer.tcad", (150, 80, 10))]
    return [x for x in m if x["name"] not in suppressed]


# --- the rules of § BOM ----------------------------------------------------------------------------

def kind_of(i):
    return i["bom"] or FILES[i["file"]]["meta"].get("kind", "made")


def members(level, mirrored=False):
    """The members of a level, phantoms dissolved: (instance, mirrored)."""
    out = []
    for i in level:
        if i["bom"] == "exclude":
            continue
        m = mirrored != i["mirror"]
        if kind_of(i) == "phantom":
            f = FILES[i["file"]]
            out += members(f["members"], m) if f["type"] == "assembly" else []
            continue
        out.append((i, m))
    return out


def key(i, m):
    return (i["file"], None, i["overrides"], m, kind_of(i))


def mass_of(file, overrides=()):
    f = FILES[file]
    if f["meta"].get("mass") is not None:
        return f["meta"]["mass"]
    if f["type"] == "part":
        return f["volume"](overrides) * f["material"][1] * G_CM3 if f["material"] else None
    return sum(mass_of(i["file"], i["overrides"]) or 0.0 for i in f["members"])


def fields(k, quantity, warnings):
    file, config, overrides, mirrored, kind = k
    f = FILES[file]
    meta = f["meta"]
    number = meta.get("number")
    if mirrored:
        if meta.get("mirrored_number"):
            number = meta["mirrored_number"]
        else:
            warnings.append(("W6503", file))
    return {"item": None, "quantity": quantity, "kind": kind, "file": file, "config": config,
            "overrides": dict(sorted(overrides)), "mirrored": mirrored, "number": number,
            "revision": meta.get("revision"), "description": f["description"],
            "material": f["material"][0] if f["type"] == "part" and f["material"] else None,
            "mass_kg": mass_of(file, overrides), "vendor": meta.get("vendor"),
            "vendor_number": meta.get("vendor_number")}


def number_lines(lines, pins, numbering, case):
    """Gives item numbers: pins first, the others in order skipping pinned numbers."""
    taken = set()
    for ln, pin in zip(lines, pins):
        if pin is not None:
            if pin in taken:
                sys.exit(f"{case}: pin {pin} twice")
            taken.add(pin)
            ln["item"] = pin
    order = [ln for ln, pin in zip(lines, pins) if pin is None]
    if numbering == "sorted_by_number":
        order = sorted(order, key=lambda ln: (ln["number"] is None, ln["number"] or ""))
    n = 1
    for ln in order:
        while n in taken:
            n += 1
        ln["item"] = n
        n += 1
    return sorted(lines, key=lambda ln: ln["item"])


def indented(level, numbering, case, warnings, mirrored=False):
    order, groups = [], {}
    for i, m in members(level, mirrored):
        k = key(i, m)
        if k not in groups:
            order.append(k)
            groups[k] = []
        groups[k].append(i)
    lines, pins = [], []
    for k in order:
        ln = fields(k, len(groups[k]), warnings)
        f = FILES[k[0]]
        if f["type"] == "assembly" and k[4] == "made":
            ln["lines"] = indented(f["members"], numbering, case, warnings, k[3])
        ps = {i["item"] for i in groups[k] if i["item"] is not None}
        assert len(ps) <= 1
        lines.append(ln)
        pins.append(ps.pop() if ps else None)
    return number_lines(lines, pins, numbering, case)


def flat(level, numbering, case):
    """Leaves of every level, joined by key, in a depth-first walk of the members."""
    order, qty, pins = [], {}, {}

    def walk(lv, factor, mirrored, top):
        for i, m in members(lv, mirrored):
            k = key(i, m)
            f = FILES[i["file"]]
            if f["type"] == "assembly" and k[4] == "made":
                walk(f["members"], factor, k[3], False)
                continue
            if k not in qty:
                order.append(k)
                qty[k] = 0
            qty[k] += factor
            if top and i["item"] is not None:
                pins[k] = i["item"]

    walk(level, 1, False, True)
    lines = [fields(k, qty[k], []) for k in order]
    return number_lines(lines, [pins.get(k) for k in order], numbering, case)


def doc(asm, config, structure, numbering, columns, lines):
    return {"format": "0.2", "assembly": asm, "config": config, "structure": structure,
            "numbering": numbering, "columns": columns, "lines": lines}


# --- independent checks ----------------------------------------------------------------------------

def leaf_count(level, file, inside_purchased=False):
    """Placed part instances of `file`, counted from the instance tree (no BOM rules)."""
    n = 0
    for i in level:
        if i["bom"] == "exclude":
            continue
        f = FILES[i["file"]]
        if f["type"] == "assembly":
            purchased = (i["bom"] or f["meta"].get("kind")) == "purchased"
            if purchased:
                n += i["file"] == file
            else:
                n += leaf_count(f["members"], file)
        else:
            n += i["file"] == file
    return n


def check_flat(case, level, lines):
    for ln in lines:
        same_file = [x for x in lines if x["file"] == ln["file"]]
        total = sum(x["quantity"] for x in same_file)
        if total != leaf_count(level, ln["file"]):
            sys.exit(f"{case}: flat quantity of {ln['file']} is {total}, "
                     f"{leaf_count(level, ln['file'])} placed")


def check_numbers(case, lines):
    items = [ln["item"] for ln in lines]
    if len(set(items)) != len(items) or items != sorted(items):
        sys.exit(f"{case}: item numbers {items}")
    for ln in lines:
        check_numbers(case, ln.get("lines", []))


# --- placements --------------------------------------------------------------------------------------

def tree(level, pose, prefix, out):
    """Instance entries: every instance (excluded ones too), nested ones by path."""
    for i in level:
        p = compose(pose, placement((), i["at"]))
        out[prefix + i["name"]] = entry(i["file"], p)
        f = FILES[i["file"]]
        if f["type"] == "assembly":
            tree(f["members"], p, prefix + i["name"] + ".", out)
    return out


FRAME_COLUMNS = ["item", "number", "description", "quantity", "mass"]
DEFAULT_COLUMNS = ["item", "number", "description", "quantity"]
ASM = "assemblies/{}.tcad"


def frame_case(case, title, numbering, structure, note):
    bom = f"bom numbering={numbering} structure={structure} columns=[item, number, description, quantity, mass]"
    text = frame_asm(case, title, bom)
    boms, configs = {}, {}
    for config, suppressed in (("full", ()), ("lite", ("post_b", "spacers.i3.spacer"))):
        level = frame_members(set(suppressed))
        warnings = []
        ind = indented(level, numbering, case, warnings)
        fl = flat(level, numbering, case)
        assert not warnings
        check_numbers(case, ind)
        check_numbers(case, fl)
        check_flat(case, level, fl)
        boms[config] = {
            "indented": doc(ASM.format(case), config, "indented", numbering, FRAME_COLUMNS, ind),
            "flat": doc(ASM.format(case), config, "flat", numbering, FRAME_COLUMNS, fl),
        }
        # the excluded shim is placed but not listed
        everything = frame_members(set(suppressed))
        inst_ = tree(everything, placement(), "", {})
        configs[config] = {"instances": inst_, "joints": {}, "active": []}
    expected = {
        "note": note,
        "codes": [],
        "fails": False,
        "instances": configs["full"]["instances"],
        "joints": {},
        "active": [],
        "configs": configs,
        "bom": boms,
    }
    bundle(case, {**PART_FILES, **SUB_FILES, ASM.format(case): text}, ASM.format(case), expected)
    return boms


def mirror_case():
    case = "asm_bom_mirror"
    base = placement()
    mid = place(base, frame([100, 50, 10], [0, 0, 1]))
    m = reflect(mid[0], mid[1])
    left = placement((), [20, 20, 10])
    left_tab = placement((), [40, 60, 10])
    inst_ = {"base": entry("parts/plate.tcad", base), "left": entry("parts/bracket.tcad", left),
             "left_tab": entry("parts/tab.tcad", left_tab),
             "right": entry("parts/bracket.tcad", compose(m, left), mirrored=True),
             "right_tab": entry("parts/tab.tcad", compose(m, left_tab), mirrored=True)}
    level = [inst("base", "parts/plate.tcad"), inst("left", "parts/bracket.tcad"),
             inst("left_tab", "parts/tab.tcad"), inst("right", "parts/bracket.tcad", mirror=True),
             inst("right_tab", "parts/tab.tcad", mirror=True)]
    warnings = []
    ind = indented(level, "first_appearance", case, warnings)
    fl = flat(level, "first_appearance", case)
    assert warnings == [("W6503", "parts/tab.tcad")], warnings
    check_numbers(case, ind)
    expected = {
        "note": "A bracket and a tab are mirrored in the plate's mid plane. Each mirror copy is a line "
                "of its own, marked mirrored: the bracket's with its `meta mirrored_number`, the tab's, "
                "which has none, with its part number and W6503. The bare `bom` takes the defaults.",
        "codes": ["W6503"],
        "fails": False,
        "instances": inst_,
        "joints": {},
        "active": [],
        "configs": {"std": {"instances": inst_, "joints": {}, "active": []}},
        "bom": {"std": {
            "indented": doc(ASM.format(case), "std", "indented", "first_appearance", DEFAULT_COLUMNS, ind),
            "flat": doc(ASM.format(case), "std", "flat", "first_appearance", DEFAULT_COLUMNS, fl)}},
    }
    files = {p: PART_FILES[p] for p in ("parts/plate.tcad", "parts/bracket.tcad", "parts/tab.tcad")}
    bundle(case, {**files, ASM.format(case): MIRROR}, ASM.format(case), expected)


def diagnostics():
    # (case, codes, file ("asm" or a path), [(old, new), ...], note)
    pin = "at=(100 mm, 10 mm, 10 mm) item=7"
    spacer = "at=(110 mm, 80 mm, 10 mm)"
    tag = "  instance tag_plate = part(\"../parts/label.tcad\") at=(85 mm, 85 mm, 10 mm)\n"
    post = ("  instance block = part(\"../parts/block.tcad\")\n"
            "  instance bolt = part(\"../parts/bolt.tcad\") at=(5 mm, 10 mm, 40 mm)\n")
    cases = [
        ("asm_err_bom_pin_twice", ["E6501"], "asm", [(spacer, spacer + " item=7")],
         "The motor's line and the spacers' line are both pinned to item 7."),
        ("asm_err_bom_pin_conflict", ["E6501"], "asm",
         [(spacer, spacer + " item=2"),
          (tag, tag + "  instance extra = part(\"../parts/spacer.tcad\") at=(110 mm, 60 mm, 10 mm) item=3\n")],
         "`spacer` pins the spacers' line to 2, and `extra`, another spacer on the same line, pins it to 3."),
        ("asm_err_bom_pin_sub", ["E6501"], "assemblies/post.tcad",
         [(post, post.replace("block.tcad\")", "block.tcad\") item=1").replace("40 mm)", "40 mm) item=1"))],
         "Inside the post, the block's and the bolts' lines are both pinned to item 1."),
        ("asm_err_bom_twice", ["E2303"], "asm", [("\n  instance base", "  bom structure=flat\n\n  instance base")],
         "An assembly has two `bom` statements."),
        ("asm_err_bom_numbering", ["E2501"], "asm", [("numbering=first_appearance", "numbering=by_size")],
         "`numbering=` takes `first_appearance` or `sorted_by_number`."),
        ("asm_err_bom_structure", ["E2501"], "asm", [("structure=indented", "structure=tree")],
         "`structure=` takes `indented` or `flat`."),
        ("asm_err_bom_column", ["E2501"], "asm", [("columns=[item, number,", "columns=[item, colour, number,")],
         "`colour` is not a BOM column."),
        ("asm_err_bom_argument", ["E5001"], "asm", [("structure=indented", "structure=indented sort=number")],
         "`bom` has no argument `sort`."),
        ("asm_err_bom_kind", ["E2501"], "asm", [("bom=exclude", "bom=bought")],
         "`bom=` takes `made`, `purchased`, `phantom` or `exclude`."),
        ("asm_err_bom_item_zero", ["E2301"], "asm", [(pin, "at=(100 mm, 10 mm, 10 mm) item=0")],
         "An item number is a positive integer."),
        ("asm_err_bom_item_fraction", ["E2301"], "asm", [(pin, "at=(100 mm, 10 mm, 10 mm) item=2.5")],
         "An item number is a positive integer."),
        ("asm_err_bom_item_type", ["E2202"], "asm", [(pin, "at=(100 mm, 10 mm, 10 mm) item=7 mm")],
         "An item number is a number, not a length."),
        ("asm_err_bom_item_phantom", ["E5001"], "asm",
         [("at=(60 mm, 70 mm, 10 mm)", "at=(60 mm, 70 mm, 10 mm) item=4")],
         "The kit is a phantom: it has no line to pin."),
        ("asm_err_bom_item_exclude", ["E5001"], "asm", [("bom=exclude", "bom=exclude item=4")],
         "An excluded instance has no line to pin."),
        ("asm_err_bom_mirrored_number", ["E2202"], "parts/label.tcad",
         [('meta number="LB-1"', 'meta number="LB-1" mirrored_number=5')], "`mirrored_number` is a string."),
    ]
    bom = "bom numbering=first_appearance structure=indented columns=[item, number, description, quantity, mass]"
    for name, codes, path, edits, note in cases:
        files = {**PART_FILES, **SUB_FILES, ASM.format(name): frame_asm(name, "Invalid", bom)}
        k = ASM.format(name) if path == "asm" else path
        for old, new in edits:
            assert files[k].count(old) == 1, (name, old)
            files[k] = files[k].replace(old, new)
        bundle(name, files, ASM.format(name), {"codes": codes, "fails": True, "note": note})


FRAME_NOTE = ("A frame with two posts (a made sub-assembly whose bolts are purchased and patterned), a "
              "purchased gear motor pinned to item 7 (one line, no children), a phantom spacer kit "
              "(dissolved: its spacers join the frame's spacer line, its label the tag plate's), spacers "
              "patterned three times, one taller spacer (its own line, by its override block), an excluded "
              "shim (placed, not listed) and a label without a material (no mass). `lite` suppresses a post "
              "and a patterned spacer.")


def main():
    full = frame_case("asm_bom_frame", "Frame with posts and a motor", "first_appearance", "indented",
                      FRAME_NOTE + " Lines are numbered in order of first appearance, skipping 7.")
    top = [(ln["item"], ln["number"], ln["quantity"]) for ln in full["full"]["indented"]["lines"]]
    assert top == [(1, "BP-200", 1), (2, "PA-1", 2), (3, "SP-16", 5), (4, "LB-1", 2), (5, "SP-16", 1),
                   (7, "GM-24", 1)], top
    frame_case("asm_bom_sorted", "Frame numbered by part number", "sorted_by_number", "flat",
               FRAME_NOTE + " Lines are numbered in order of part number, skipping 7; the file asks for a "
                            "flat BOM.")
    mirror_case()
    diagnostics()


if __name__ == "__main__":
    main()
