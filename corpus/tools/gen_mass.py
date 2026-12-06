#!/usr/bin/env python3
"""Corpus cases for assembly mass properties (spec/assembly.md § Mass properties; issue #43).

`asm_mass_blocks`: boxes and cylinders of three materials on a plate, one block turned about z (the
products of inertia), a cylinder turned about x (the inertia rotated), a pattern of it, a mirror copy
of the turned block (a reflection), a part with `meta mass` and `meta com`, an excluded shim (it
counts), a label without a material (`W6601`, zero mass), a sub-assembly with `meta mass` and `com`
(one body, its contents' inertia scaled) and one without (its parts). `lite` suppresses the cylinder,
and so its pattern, and the lumped sub-assembly.

`asm_mass_slider`: a carriage driven along a rail; its centre of mass moves linearly with the drive,
checked through a sweep.

The expected values are computed here in closed form (the volume, centroid and unit-density inertia
of boxes and cylinders), placed by the rules of § Mass properties, and checked independently: the
total against a direct sum over sampled points of every body (the
check integrates each placed box or cylinder on a fine grid; lumped bodies enter by their own rule), and the slider's centre against the
linear law.

Usage: python3 corpus/tools/gen_mass.py   (needs numpy; no build123d)
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from gen_assemblies import bundle  # noqa: E402
from gen_mates import placement  # noqa: E402
from gen_patterns import compose, entry, reflect  # noqa: E402

G_CM3 = 1e-6  # kg per mm^3 for 1 g/cm^3
S235 = ("S235", 7.85)
AL = ("6061", 2.70)
STEEL = ("C45", 7.85)
PA6 = ("PA6", 1.14)


def box_text(name, title, w, d, h, material=None, meta="", extra=""):
    mat = f"  material \"{material[0]}\" density={material[1]:g} g/cm^3\n" if material else ""
    meta = f"  meta {meta}\n" if meta else ""
    return f"""tcad 0.2

part {name} "{title}" {{
{mat}{meta}
  sketch s on plane.XY {{
    rect r corner=(0 mm, 0 mm) w={w:g} mm h={d:g} mm
  }}
  extrude body from s.r distance={h:g} mm
{extra}}}
"""


def cylinder_text(name, title, r, h, material):
    return f"""tcad 0.2

part {name} "{title}" {{
  material "{material[0]}" density={material[1]:g} g/cm^3

  sketch s on plane.XY {{
    circle c center=(0 mm, 0 mm) r={r:g} mm
  }}
  extrude body from s.c distance={h:g} mm
}}
"""


def box_props(w, d, h):
    v = w * d * h
    j = np.diag([v * (d * d + h * h) / 12, v * (w * w + h * h) / 12, v * (w * w + d * d) / 12])
    return v, np.array([w / 2, d / 2, h / 2]), j


def cylinder_props(r, h):
    v = math.pi * r * r * h
    side = v * (3 * r * r + h * h) / 12
    return v, np.array([0.0, 0.0, h / 2]), np.diag([side, side, v * r * r / 2])


def part(props, material=None, mass=None, com=None, shape=None):
    v, c, j = props
    return {"type": "part", "volume": v, "centroid": c, "J": j,
            "rho": material[1] * G_CM3 if material else None, "mass": mass,
            "com": None if com is None else np.asarray(com, float), "shape": shape}


# --- files -----------------------------------------------------------------------------------------

PARTS = {
    "parts/plate.tcad": (box_text("plate", "Base plate", 100, 60, 10, S235,
                                  extra="\n  connector mid origin=(50 mm, 30 mm, 10 mm) z=+Z\n"),
                         part(box_props(100, 60, 10), S235, shape=("box", 100, 60, 10))),
    "parts/block.tcad": (box_text("block", "Block", 40, 20, 30, AL),
                         part(box_props(40, 20, 30), AL, shape=("box", 40, 20, 30))),
    "parts/rod.tcad": (cylinder_text("rod", "Rod", 10, 80, STEEL),
                       part(cylinder_props(10, 80), STEEL, shape=("cyl", 10, 80))),
    "parts/weight.tcad": (box_text("weight", "Weight", 20, 20, 10, S235,
                                   'kind=purchased mass=2 kg com=(10 mm, 10 mm, 2 mm)'),
                          part(box_props(20, 20, 10), S235, mass=2.0, com=(10, 10, 2))),
    "parts/label.tcad": (box_text("label", "Label", 30, 10, 1),
                         part(box_props(30, 10, 1))),
    "parts/shim.tcad": (box_text("shim", "Shim", 50, 50, 1, PA6),
                        part(box_props(50, 50, 1), PA6, shape=("box", 50, 50, 1))),
}

PACK = """tcad 0.2

assembly pack "Lumped pack" {
  meta kind=purchased mass=0.5 kg com=(10 mm, 0 mm, 5 mm)

  instance a = part("../parts/block.tcad")
  instance b = part("../parts/rod.tcad") at=(60 mm, 10 mm, 0 mm)
  instance c = part("../parts/label.tcad") at=(0 mm, 30 mm, 0 mm)

  ground a
}
"""

PAIR = """tcad 0.2

assembly pair "Pair of blocks" {
  instance a = part("../parts/block.tcad")
  instance b = part("../parts/block.tcad") at=(0 mm, 30 mm, 0 mm) rotate=[(+X, 90 deg)]

  ground a
}
"""

BLOCKS = """tcad 0.2

assembly asm_mass_blocks "Blocks, cylinders and sub-assemblies on a plate" {
  instance base = part("../parts/plate.tcad")
  instance blk = part("../parts/block.tcad") at=(10 mm, 5 mm, 10 mm) rotate=[(+Z, 30 deg)]
  instance cyl = part("../parts/rod.tcad") at=(80 mm, 45 mm, 25 mm) rotate=[(+X, 90 deg)]
  instance wt = part("../parts/weight.tcad") at=(60 mm, 5 mm, 10 mm)
  instance lbl = part("../parts/label.tcad") at=(5 mm, 50 mm, 10 mm)
  instance shim = part("../parts/shim.tcad") at=(0 mm, 0 mm, -1 mm) bom=exclude
  instance pk = assembly("pack.tcad") at=(0 mm, 70 mm, 0 mm) rotate=[(+Z, 90 deg)]
  instance pr = assembly("pair.tcad") at=(120 mm, 0 mm, 0 mm)

  ground base

  pattern rods of=[cyl] dir=+Y count=2 spacing=30 mm
  mirror_instance blk_r of=blk plane=base.mid.yz

  config default std { }
  config lite { suppress cyl, pk }
}
"""

FILES = {p: v[1] for p, v in PARTS.items()}
FILES["assemblies/pack.tcad"] = {
    "type": "assembly", "mass": 0.5, "com": np.array([10.0, 0.0, 5.0]),
    "members": [("a", "parts/block.tcad", placement()),
                ("b", "parts/rod.tcad", placement((), (60, 10, 0))),
                ("c", "parts/label.tcad", placement((), (0, 30, 0)))]}
FILES["assemblies/pair.tcad"] = {
    "type": "assembly", "mass": None, "com": None,
    "members": [("a", "parts/block.tcad", placement()),
                ("b", "parts/block.tcad", placement([((1, 0, 0), 90)], (0, 30, 0)))]}


def body_props(file, warnings, path):
    """(m, c, I_c) of a body in its file's frame (spec/assembly.md § Mass properties, Bodies)."""
    f = FILES[file]
    if f["type"] == "part":
        if f["mass"] is not None:
            m = f["mass"]
            c = f["com"] if f["com"] is not None else f["centroid"]
            return m, c, f["J"] * (m / f["volume"])
        if f["rho"] is None:
            warnings.append(("W6601", path))
            return 0.0, f["centroid"], np.zeros((3, 3))
        return f["rho"] * f["volume"], f["centroid"], f["rho"] * f["J"]
    if f["mass"] is not None:
        ms, cs, is_ = combine([(n, fl, p) for n, fl, p in f["members"]], [], path + ".")
        m = f["mass"]
        c = f["com"] if f["com"] is not None else cs
        return m, c, (is_ * (m / ms) if ms > 0 else np.zeros((3, 3)))
    return combine(f["members"], warnings, path + ".")


def combine(members, warnings, prefix=""):
    """(M, C, I) of a level from its bodies (spec/assembly.md § Mass properties, Combination)."""
    parts = []
    for name, file, (r, t) in members:
        m, c, ic = body_props(file, warnings, prefix + name)
        parts.append((m, r @ c + t, r @ ic @ r.T))
    total = sum(p[0] for p in parts)
    if total == 0:
        return 0.0, np.zeros(3), np.zeros((3, 3))
    centre = sum(p[0] * p[1] for p in parts) / total
    inertia = np.zeros((3, 3))
    for m, cw, iw in parts:
        d = cw - centre
        inertia += iw + m * (np.dot(d, d) * np.eye(3) - np.outer(d, d))
    return total, centre, inertia


def principal(inertia):
    """Moments ascending, axes by the sign rule; a3 = a1 x a2."""
    w, v = np.linalg.eigh(inertia)
    axes = []
    for k in range(2):
        a = v[:, k] / np.linalg.norm(v[:, k])
        big = max(abs(a))
        first = next(i for i in range(3) if abs(abs(a[i]) - big) <= 1e-12)
        axes.append(a if a[first] > 0 else -a)
    axes.append(np.cross(axes[0], axes[1]))
    return w, axes


def clean(x):
    return [0.0 if abs(float(v)) < 1e-12 else float(v) for v in x]


def mass_json(members):
    warnings = []
    m, c, i = combine(members, warnings)
    moments, axes = principal(i)
    return {"mass_kg": float(m), "center_of_mass_mm": clean(c),
            "inertia_kg_mm2": [clean(row) for row in i],
            "principal_moments_kg_mm2": clean(moments),
            "principal_axes": [clean(a) for a in axes],
            "warnings": [w for w, _ in warnings]}


# --- an independent check: integrate every placed solid on a grid -------------------------------

def grid_props(members, n=24):
    """Mass, first and second moments of the placed solids by a midpoint rule in each solid's own
    coordinates (a box in cells, a cylinder in rings), plus each cell's own spread."""
    total, first, second = 0.0, np.zeros(3), np.zeros((3, 3))

    def walk(members, pose):
        nonlocal total, first, second
        for name, file, p in members:
            q = compose(pose, p)
            f = FILES[file]
            if f["type"] == "assembly":
                if f["mass"] is not None:
                    m, c, ic = body_props(file, [], name)   # a lumped body: its own rule
                    r, t = q
                    cw = r @ c + t
                    total += m
                    first += m * cw
                    lumped.append((m, cw, r @ ic @ r.T))
                    continue
                walk(f["members"], q)
                continue
            if f["mass"] is not None:
                m, c, ic = body_props(file, [], name)
                r, t = q
                cw = r @ c + t
                total += m
                first += m * cw
                lumped.append((m, cw, r @ ic @ r.T))
                continue
            if f["rho"] is None:
                continue
            r, t = q
            kind, a, b, *rest = f["shape"]
            pts, w = [], []
            if kind == "box":
                h = rest[0]
                xs = (np.arange(n) + 0.5) / n
                for i in xs:
                    for j in xs:
                        for k in xs:
                            pts.append((i * a, j * b, k * h))
                cell = a * b * h / n ** 3
                w = [cell] * len(pts)
                spread = np.diag([a * a, b * b, h * h]) / (12 * n * n)  # each cell's own spread
            else:
                rr, hh = a, b
                for i in range(n):
                    rho0, rho1 = rr * i / n, rr * (i + 1) / n
                    ring = math.pi * (rho1 ** 2 - rho0 ** 2) / (4 * n)
                    rad = math.sqrt((rho0 ** 2 + rho1 ** 2) / 2)
                    for j in range(4 * n):
                        phi = 2 * math.pi * (j + 0.5) / (4 * n)
                        for k in range(n):
                            pts.append((rad * math.cos(phi), rad * math.sin(phi), hh * (k + 0.5) / n))
                            w.append(ring * hh / n)
                spread = np.diag([0.0, 0.0, hh * hh]) / (12 * n * n)  # the rings are exact in r and phi
            pts = np.array(pts) @ r.T + t
            w = np.array(w) * f["rho"]
            total += w.sum()
            first += (w[:, None] * pts).sum(axis=0)
            second += (w[:, None, None] * pts[:, :, None] * pts[:, None, :]).sum(axis=0)
            second += w.sum() * (r @ spread @ r.T)

    lumped = []
    walk(members, placement())
    return total, first, second, lumped


def check(case, members, got, centre_tol=1e-9, rel=1e-9):
    """The grid integral agrees with the closed form. With each cell's spread added, the rule is
    exact for a box and for a cylinder's rings (the rms radius, 4n angles), so the check is tight."""
    total, first, second, lumped = grid_props(members)
    m = got["mass_kg"]
    assert abs(total - m) <= rel * m, (case, total, m)
    c = first / total
    assert np.allclose(c, got["center_of_mass_mm"], atol=centre_tol), (case, c, got["center_of_mass_mm"])
    # second moment about the origin -> inertia about C
    inertia = np.trace(second) * np.eye(3) - second
    for mm, cw, iw in lumped:
        inertia += iw + mm * (np.dot(cw, cw) * np.eye(3) - np.outer(cw, cw))
    inertia -= total * (np.dot(c, c) * np.eye(3) - np.outer(c, c))
    want = np.array(got["inertia_kg_mm2"])
    scale = max(got["principal_moments_kg_mm2"])
    assert np.allclose(inertia, want, atol=rel * scale), (case, inertia, want)


# --- asm_mass_blocks -------------------------------------------------------------------------------

def blocks_members(config):
    base = placement()
    blk = placement([((0, 0, 1), 30)], (10, 5, 10))
    cyl = placement([((1, 0, 0), 90)], (80, 45, 25))
    mirror = reflect(np.array([50.0, 30.0, 10.0]), np.array([1.0, 0.0, 0.0]))
    out = [("base", "parts/plate.tcad", base), ("blk", "parts/block.tcad", blk)]
    if config != "lite":
        out.append(("cyl", "parts/rod.tcad", cyl))
    out += [("wt", "parts/weight.tcad", placement((), (60, 5, 10))),
            ("lbl", "parts/label.tcad", placement((), (5, 50, 10))),
            ("shim", "parts/shim.tcad", placement((), (0, 0, -1)))]
    if config != "lite":
        out.append(("pk", "assemblies/pack.tcad", placement([((0, 0, 1), 90)], (0, 70, 0))))
    out.append(("pr", "assemblies/pair.tcad", placement((), (120, 0, 0))))
    if config != "lite":
        out.append(("rods.i2.cyl", "parts/rod.tcad", compose(placement((), (0, 30, 0)), cyl)))
    out.append(("blk_r", "parts/block.tcad", compose(mirror, blk)))
    return out


def instances(members):
    out = {}
    for name, file, pose in members:
        mirrored = np.linalg.det(pose[0]) < 0
        out[name] = entry(file, pose, mirrored=mirrored)
        f = FILES[file]
        if f["type"] == "assembly":
            for n, fl, p in f["members"]:
                out[f"{name}.{n}"] = entry(fl, compose(pose, p))
    return out


def blocks_case():
    case = "asm_mass_blocks"
    configs, mass = {}, {}
    for config in ("std", "lite"):
        members = blocks_members(config)
        configs[config] = {"instances": instances(members), "joints": {}, "active": []}
        mass[config] = mass_json(members)
        check(case, members, mass[config])
    assert mass["std"]["warnings"] == ["W6601"], mass["std"]["warnings"]
    expected = {
        "note": "Mass properties of boxes and cylinders on a plate: a block turned about z, a cylinder "
                "turned about x and its pattern copy, the block's mirror copy, a part with `meta mass` "
                "and `com`, an excluded shim (counted), a label without a material (W6601 when the mass "
                "properties are made, zero mass), a sub-assembly with `meta mass` and `com` (one body, "
                "its contents' inertia scaled) and one without. `lite` suppresses the cylinder (and its "
                "copy) and the lumped pack.",
        "codes": [],
        "fails": False,
        "instances": configs["std"]["instances"],
        "joints": {},
        "active": [],
        "configs": configs,
        "mass_properties": mass,
    }
    files = {p: v[0] for p, v in PARTS.items()}
    files.update({"assemblies/pack.tcad": PACK, "assemblies/pair.tcad": PAIR,
                  f"assemblies/{case}.tcad": BLOCKS})
    bundle(case, files, f"assemblies/{case}.tcad", expected)
    return mass


# --- asm_mass_slider -------------------------------------------------------------------------------

RAIL = box_text("rail", "Rail", 300, 40, 20, S235,
                extra="\n  connector track origin=(0 mm, 20 mm, 20 mm) z=+X\n")
CARRIAGE = box_text("carriage", "Carriage", 60, 40, 30, AL,
                    extra="\n  connector shoe origin=(0 mm, 20 mm, 0 mm) z=+X\n")
FILES["parts/rail.tcad"] = part(box_props(300, 40, 20), S235, shape=("box", 300, 40, 20))
FILES["parts/carriage.tcad"] = part(box_props(60, 40, 30), AL, shape=("box", 60, 40, 30))

SLIDER = """tcad 0.2

assembly asm_mass_slider "Carriage on a rail" {
  param pos = 100 mm doc "Carriage position, the driving value"

  instance rail = part("../parts/rail.tcad")
  instance carriage = part("../parts/carriage.tcad") at=(50 mm, 0 mm, 20 mm)

  ground rail

  mate slide slider(carriage.shoe, rail.track) drive=pos

  config default home { pos = 0 mm }
  config out { pos = 240 mm }
}
"""


def slider_members(pos):
    return [("rail", "parts/rail.tcad", placement()),
            ("carriage", "parts/carriage.tcad", placement((), (pos, 0, 20)))]


def slider_result(pos):
    members = slider_members(pos)
    return {"instances": instances(members), "joints": {"slide": {"distance": float(pos)}},
            "active": [], "mass_properties": mass_json(members)}


def slider_case():
    case = "asm_mass_slider"
    configs = {"home": slider_result(0.0), "out": slider_result(240.0)}
    steps = [60.0 * k for k in range(5)]
    sweep = {"param": "pos", "from": 0.0, "to": 240.0, "steps": 4,
             "results": [{"value": p, **slider_result(p)} for p in steps]}
    # the centre moves linearly: x = x0 + m_carriage / M * pos, y and z fixed
    m_c = FILES["parts/carriage.tcad"]["rho"] * 60 * 40 * 30
    total = sweep["results"][0]["mass_properties"]["mass_kg"]
    x0 = sweep["results"][0]["mass_properties"]["center_of_mass_mm"][0]
    for r in sweep["results"]:
        c = r["mass_properties"]["center_of_mass_mm"]
        assert abs(c[0] - (x0 + m_c / total * r["value"])) < 1e-9, (c, r["value"])
        check(case, slider_members(r["value"]), r["mass_properties"])
    expected = {
        "note": "A carriage slides on a grounded rail (slider driven by `pos`). The centre of mass moves "
                "along x by m_carriage / M times the drive; `home` (the default) and `out` are its ends "
                "and `sweep` steps `pos` from 0 to 240 mm in 4 steps, each with its mass properties.",
        "codes": [],
        "fails": False,
        **{k: v for k, v in configs["home"].items() if k != "mass_properties"},
        "configs": {k: {kk: vv for kk, vv in v.items() if kk != "mass_properties"}
                    for k, v in configs.items()},
        "mass_properties": {k: v["mass_properties"] for k, v in configs.items()},
        "sweep": sweep,
    }
    bundle(case, {"parts/rail.tcad": RAIL, "parts/carriage.tcad": CARRIAGE,
                  f"assemblies/{case}.tcad": SLIDER}, f"assemblies/{case}.tcad", expected)


def main():
    blocks_case()
    slider_case()


if __name__ == "__main__":
    main()
