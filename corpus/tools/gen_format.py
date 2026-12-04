"""Part metadata, keyword gating and migration cases (spec/features.md § Part metadata,
spec/versioning.md; issues #9 and #13). Writes `meta_*`, `ver_*` and `mig_*`; no geometry, so no
build123d model.

    python3 corpus/tools/gen_format.py
"""
import json
import os
import shutil

from corpuslib import ROOT, write

# A fully constrained sketch, so that valid cases report no information.
SKETCH = (
    "  sketch s on plane.XY {\n"
    "    rect plate corner=(0 mm, 0 mm) w=40 mm h=20 mm\n"
    "    constrain fix(plate.bottom_left)\n"
    "  }\n"
)


def part(name, title, body, version="0.2"):
    return f'tcad {version}\n\npart {name} "{title}" {{\n{body}}}\n'


def emit(name, title, body, expected, version="0.2"):
    d = os.path.join(ROOT, name)
    write(os.path.join(d, "parts", f"{name}.tcad"), part(name, title, body, version))
    write(os.path.join(d, "expected.json"), json.dumps(expected, indent=2) + "\n")
    print("wrote", name)


def emit_invalid(name, title, body, codes, note, version="0.2"):
    emit(name, title, body, {"codes": codes, "fails": True, "note": note}, version)


# 1. part metadata ---------------------------------------------------------------------------------

BASE_META = {
    "number": "HC-110-014",
    "revision": "B",
    "kind": "purchased",
    "vendor": "Acme Hydraulics",
    "vendor_number": "AH-2041",
    "mass_kg": 0.84,
    "com_mm": [0, 0, 12],
    "color": [0.7, 0.7, 0.72],
}
HEAVY_META = dict(BASE_META, number="HC-110-015", kind="made", mass_kg=1.2)

emit("meta_config", "Part metadata with configuration overrides",
     '  param num = "HC-110-014"\n'
     '  meta number=num revision="B" kind=purchased vendor="Acme Hydraulics" vendor_number="AH-2041" '
     "mass=0.84 kg com=(0 mm, 0 mm, 12 mm) color=(0.7, 0.7, 0.72)\n"
     + SKETCH +
     '  config heavy { meta.number = "HC-110-015"; meta.kind = made; meta.mass = 1200 g }\n'
     "  config default standard { }\n",
     {
         "codes": [],
         "dof": 0,
         "meta": BASE_META,
         "configs": {"heavy": {"meta": HEAVY_META}, "standard": {"meta": BASE_META}},
         "note": "Every metadata key, one of them from a string parameter. A configuration overrides "
                 "some keys (mass in grams, given in kg) and keeps the others; an empty configuration "
                 "keeps them all.",
     })

emit("meta_none", "A part without metadata", SKETCH,
     {"codes": [], "dof": 0, "meta": {"kind": "made"},
      "note": "Without `meta` a part has no metadata but its kind, which defaults to made."})

M = SKETCH
emit_invalid("meta_err_twice", "meta declared twice",
             M + '  meta number="HC-1"\n  meta revision="A"\n', ["E2303"],
             "meta may appear once in a part; put every key in one statement.")
emit_invalid("meta_err_key", "Unknown metadata key",
             M + "  meta weight=1 kg\n", ["E5001"], "weight is not a metadata key (mass is).")
emit_invalid("meta_err_repeat", "Metadata key given twice",
             M + '  meta number="HC-1" number="HC-2"\n', ["E5001"], "Each key may be given once.")
emit_invalid("meta_err_flag", "Metadata key written as a flag",
             M + "  meta purchased\n", ["E5001"], "Metadata keys take values; `kind=purchased` is meant.")
emit_invalid("meta_err_com", "Centre of mass without mass",
             M + "  meta com=(0 mm, 0 mm, 1 mm)\n", ["E5001"],
             "com overrides the centre of mass only together with mass.")
emit_invalid("meta_err_type", "Part number given as a length",
             M + "  meta number=5 mm\n", ["E2202"], "number is a string.")
emit_invalid("meta_err_mass", "Mass of zero",
             M + "  meta mass=0 kg\n", ["E2301"], "mass must be positive.")
emit_invalid("meta_err_color", "Colour component above 1",
             M + "  meta color=(0.5, 1.2, 0)\n", ["E2301"],
             "Colour components are sRGB values from 0 to 1.")
emit_invalid("meta_err_kind", "Unknown part kind",
             M + "  meta kind=bought\n", ["E2501"], "kind is made, purchased or phantom.")
emit_invalid("meta_err_override", "Configuration overrides an unknown metadata key",
             M + '  meta number="HC-1"\n  config c { meta.weight = 1 kg }\n  config default standard { }\n',
             ["E2401"],
             "A configuration may override only the metadata keys.")

# 2. keywords gated by the header ------------------------------------------------------------------

GATED = (
    "  param meta = 40 mm\n"
    "  sketch s on plane.XY {\n"
    "    rect plate corner=(0 mm, 0 mm) w=meta h=20 mm\n"
    "    constrain fix(plate.bottom_left)\n"
    "  }\n"
)
emit("ver_name_01", "A 0.1 part with a parameter named meta", GATED,
     {"codes": [], "dof": 0,
      "note": "meta is a keyword from format 0.2 on; in a 0.1 file it is an ordinary name."},
     version="0.1")
emit_invalid("ver_err_name", "A 0.2 part with a parameter named meta", GATED, ["E1104"],
             "Under a 0.2 header meta is a keyword and cannot be declared as a name "
             "(spec/versioning.md § Keywords added in a minor version).")
emit_invalid("ver_err_statement", "meta under a format 0.1 header",
             M + '  meta number="HC-1"\n', ["E0103"],
             "A statement that starts with a keyword newer than the header requires that format; "
             "the fix changes the header.", version="0.1")

# 3. migration -------------------------------------------------------------------------------------


def migration(name, before, after=None, refused=None):
    d = os.path.join(ROOT, name)
    if os.path.isdir(d):
        shutil.rmtree(d)
    write(os.path.join(d, "before.tcad"), before)
    if after is not None:
        write(os.path.join(d, "after.tcad"), after)
    else:
        write(os.path.join(d, "refused"), refused + "\n")
    print("wrote", name)


migration(
    "mig_rename",
    "tcad 0.1\n\n"
    'part mig_rename "Names that are keywords of format 0.2" {\n'
    "  param meta = 4 mm\n"
    "  param meta_1 = 2 * meta\n"
    "  sketch publish on plane.XY {\n"
    "    rect r corner=(0 mm, 0 mm) w=meta h=meta_1\n"
    "    constrain fix(r.bottom_left)\n"
    "  }\n"
    "  extrude connector from publish.r distance=meta\n"
    "  tag top = connector.cap_end\n"
    "  config big { meta = 6 mm; suppress connector }\n"
    "  config default small { }\n"
    "}\n",
    after="tcad 0.2\n\n"
    'part mig_rename "Names that are keywords of format 0.2" {\n'
    "  param meta_2 = 4 mm\n"
    "  param meta_1 = 2 * meta_2\n"
    "  sketch publish_1 on plane.XY {\n"
    "    rect r corner=(0 mm, 0 mm) w=meta_2 h=meta_1\n"
    "    constrain fix(r.bottom_left)\n"
    "  }\n"
    "  extrude connector_1 from publish_1.r distance=meta_2\n"
    "  tag top = connector_1.cap_end\n"
    "  config big { meta_2 = 6 mm; suppress connector_1 }\n"
    "  config default small { }\n"
    "}\n",
)

CURRENT = (
    "tcad 0.2\n\n"
    'part mig_current "Already at format 0.2" {\n'
    '  meta number="HC-1"\n'
    + SKETCH +
    "}\n"
)
migration("mig_current", CURRENT, after=CURRENT)

migration(
    "mig_refused_entity",
    "tcad 0.1\n\n"
    'part mig_refused_entity "A clashing name that is also a sketch entity" {\n'
    "  param meta = 4 mm\n"
    "  sketch s on plane.XY {\n"
    "    point meta at=(1 mm, 1 mm)\n"
    "    circle c center=meta r=meta\n"
    "  }\n"
    "  extrude e from s.c distance=meta\n"
    "}\n",
    refused="meta is a parameter and a point of sketch s: inside s, `center=meta` is the point and "
            "`r=meta` the parameter, so a renaming cannot tell which uses to change.",
)

migration(
    "mig_refused_errors",
    "tcad 0.1\n\n"
    'part mig_refused_errors "A file with errors" {\n'
    "  param meta = 4 mm\n"
    "  param a = 2 * nope\n"
    "}\n",
    refused="The file has an error (nope is not declared); a migration changes only valid files.",
)
