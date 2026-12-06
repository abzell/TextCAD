# Changelog

Changes to the TextCAD format, its specification and its conformance corpus. Format follows
[Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Rules for assembly mass properties (#43, draft): `spec/assembly.md` § Mass properties defines an
  assembly's mass, centre of mass and inertia tensor about it (kg, mm, kg·mm²) in a configuration or a
  sweep step, from its bodies: part instances including pattern and mirror copies, excluded and phantom
  ones, not suppressed or skeleton instances. A part's `meta mass` scales its unit-density inertia to
  that mass, `meta com` moves its centre; a part with neither mass nor density counts as zero with new
  `W6601`; a sub-assembly with `meta mass` is one body, its inertia scaled. Bodies combine by rotation
  (reflections included) and the parallel-axis rule; the tensor has negated products. Principal moments
  ascend, the axes follow a sign rule and are right-handed; § Comparing gives the tolerances. ADR 0024
  records the choices. Conformance cases `asm_mass_blocks` and `asm_mass_slider`, from
  `tools/gen_mass.py`.
- Rules for bills of materials (#42): `spec/assembly.md` § BOM defines a BOM's content. Lines
  are members (instances and pattern and mirror copies, in source order, phantoms dissolved where
  they stand, suppressed and `bom=exclude` ones left out) with the same file, configuration,
  overrides, mirroring and kind; quantities count them. An indented BOM nests the lines of `made`
  sub-assemblies; a flat one lists parts and purchased assemblies with total quantities. Item numbers
  per list of lines, by `numbering=first_appearance|sorted_by_number`, with `item=<n>` pins that the
  other lines skip (`E6501` for a clash). Line fields (number, mirrored number with `W6503`,
  revision, description, material, mass, vendor) and a canonical JSON form. New `meta
  mirrored_number`; `bom` options `numbering=`, `structure=`, `columns=`. ADR 0023 records the
  choices. Eighteen conformance cases `asm_bom_*` and `asm_err_bom_*`, from `tools/gen_bom.py`.
- Rules for skeletons and `uses` (#41): `spec/assembly.md` § Skeleton lets a part read a
  skeleton's parameters, datums, sketches (as profiles and paths) and connectors (as coordinate
  systems) under an alias, in the skeleton's frame, from the skeleton file's own values in the
  configuration that `config=` or the part's `<alias>.config` chooses (`E6006`); nothing else of the
  skeleton is visible (`E2102`), and its parameters cannot be overridden from the part (`E2401`). A part
  with no solid feature is valid (`E5006` only where a statement needs a body). A skeleton instance takes
  no override block, `flexible` or `bom=` and cannot be patterned (`E5001`), and adds no geometry; new
  `W6016` reports a part built for another configuration of a skeleton than the one the assembly
  places. The source hash gains a `uses:<alias>` piece (spec/bundle.md); lock entries leave it out and
  list the skeleton itself. ADR 0022 records the choices. Conformance cases `asm_skeleton_frame`,
  `asm_skeleton_mismatch` and thirteen `asm_err_skeleton_*`, from `tools/gen_skeletons.py`.
- Rules for instance patterns and mirrored instances (#40): `spec/assembly.md` § Repetition and
  variation places copies after the solve, in source order, from the solved seeds: `pattern` with
  `follow=` (copy `k` at `F_k · F_1⁻¹ · P` over the connector's instances in connector order), with
  `dir= count= spacing=` or with `axis= count= [angle=]`, and `skip=`; `mirror_instance` as a mirror
  copy (a reflected transform, `mirrored: true`) or with `part=` as an opposite-hand part posed by
  its first connector (`E6013`, new `W6015`). Copies are named `<pattern>.i<k>.<seed>`, add no
  degrees of freedom, may be named by tags but not by mates, and a configuration may suppress one.
  ADR 0021 records the choices; the canonical argument orders of `pattern` and `mirror_instance` are
  added. Conformance cases `asm_bolted_flange`, `asm_instance_patterns`, `asm_mirror`,
  `asm_mirror_mismatch`, `asm_flexible_pattern` (copies inside a `flexible` sub-assembly are placed
  after the parent's solve), fifteen `asm_err_pattern_*` and three `asm_err_mirror_*`, from
  `tools/gen_patterns.py`.
- Draft rules for sub-assemblies and assembly configurations (#38, #39): `spec/assembly.md`
  § Sub-assemblies defines rigid sub-assemblies (solved alone, one body) and `flexible` ones, whose
  instances and mates join the parent's solve, named by path (`cyl.barrel`, `cyl.stroke_j`), with
  their own `ground` released and their pose solved alone as the start; a parent drives their joints
  through the override block and may couple them by path (`E6001` with a hint for a joint of a rigid
  one). § Configurations and suppression adds `<instance>.config = <name>` for the file's own
  instances (`E6001`, `E5001`, `E6006`) and requires a boolean `suppress if` (`E2601`). A parameter
  passed to a flexible instance may make a configuration a pose; one that chooses an instance
  configuration is not. ADR 0020 records the choices. Conformance cases `asm_boom_mini`,
  `asm_config_options` and eight error cases, from `tools/gen_subassemblies.py`.
- Draft rules for surface mates (#37): `spec/assembly.md` § Surface mates defines `tangent` (the
  analytic pairs of planes, cylinders and spheres, `outside`/`inside`), `path` (a point on a published
  chain of lines and arcs, a joint with the arc-length coordinate `s`, limited to the chain, and the
  flag `tangent`) and `cam` (a roller or ball follower on the offset of an extruded profile of lines and
  arcs, `outside`/`inside`), on published geometry placed with the instances, with the chain's start
  and the argument errors fixed (ADR 0019). The canonical flag order of `mate` adds `outside`,
  `inside` and `tangent`. Conformance cases `asm_cam_follower`, `asm_pin_in_slot`, `asm_tangent`,
  six `asm_err_surface_*` and three `asm_err_path_*` cases, from `tools/gen_surface.py`.
- Draft rules for couplings (#36): `spec/assembly.md` § Couplings defines `gear`, `rack_pinion`,
  `screw` and `couple` as one linear equation over joint coordinates, named by mate name or
  `<mate>.<coordinate>`, with their values, flags, argument errors and dimensions. An angle that a
  coupling uses is unwrapped: it counts whole turns, its drive and limits are not taken modulo 360 deg,
  and its turns are fixed by the drives through the couplings (ADR 0018). The canonical argument order
  of `mate` adds `ratio`, `offset`, `radius` and `lead`. Conformance cases `asm_gear_train`,
  `asm_rack_pinion`, `asm_lead_screw`, `asm_gear_free` and fourteen `asm_err_coupling_*`, from
  `tools/gen_couplings.py`.
- Rules for joints (#34, #35): `spec/assembly.md` § Joints defines `revolute`, `slider`,
  `cylindrical`, `planar`, `ball`, `universal` and `pin_slot` by the motion `J` that places `a` on `b`,
  their equations and named coordinates, the angle window (`(−180, 180]`, or centred on the limits),
  drives (`drive=`, `drive_<coordinate>=`), limits (`min=`, `max=` and per coordinate; solved as
  inequalities, `I6203` at a limit, `E6302` for a drive outside them, `E6102` when the equations hold
  only beyond a limit), poses and sweeps. ADR 0017 records the choices. The canonical argument order of
  `mate` places drives, then minimums, then maximums, each in coordinate order. Conformance cases
  `asm_joint_kinds`, `asm_cylinder_basic`, `asm_four_bar`, `asm_joint_limit` and eleven
  `asm_err_joint_*`, with new keys `joints`, `active`, `poses`, `configs` and `sweep`, from
  `tools/gen_joints.py`.
- Conformance cases for part metadata (#9): `meta_config` and `meta_none` list the resolved metadata
  (new `meta` key, also under `configs`), and ten `meta_err_*` cases cover E2303, E5001, E2202,
  E2301, E2501 and E2401. For keyword gating (#13), `ver_name_01`, `ver_err_name` (E1104) and
  `ver_err_statement` (E0103). For migration (#13), four `mig_*` cases with `before.tcad` and
  `after.tcad` or `refused`, a layout defined in `corpus/README.md`. All come from
  `tools/gen_format.py`.
- Rules for an instance's `@hint` (spec/assembly.md § Placement): it follows the override block
  (`instance_decl` in grammar.ebnf, canonical order), is the start of a mated instance without `at=`
  (in place of `rotate=`), is not used when `at=` is given, and is ignored for an instance that no mate
  refers to; the quaternion is normalized when read and written with `qw >= 0`; a malformed hint is
  `E5001`, even where it is not used. Conformance cases `asm_hint` and three `asm_err_hint_*`.
- Rules for the classic mates and solving (#33): `spec/assembly.md` § Classic mates gives, for
  `fastened`, `coincident`, `concentric`, `parallel`, `perpendicular`, `distance` and `angle`, the
  default primitive, every allowed pair with its equation and the degrees of freedom it removes, the
  orientation flags and their defaults, the signs (`distance` along `b`'s normal, `angle` right-handed
  about the required `about=`, `fastened` `rotate=`/`offset=` in `b`'s frame) and the argument errors
  (`E5001`, `E2202`, `E6101`). The set covers FreeCAD's Assembly constraints between points, lines and planes: `distance` also between two lines (parallel, apart) and between a line and a plane (parallel, offset), a zero distance is `coincident`, `fastened` takes `opposed` (z against z), and `angle` without `about=` is unsigned. § Solving: rigid bodies (a rigid sub-assembly solved first), tolerances,
  the nearest solution, degrees of freedom split into translations and rotations, `I6201`, `W6103`,
  `E6102`, `E6301`, `I6202`. 18 conformance cases from `tools/gen_mates.py`.
- Rules for `bundle.lock` (#30): which files it lists (everything reachable from the entry),
  their hashes (the source hash of `.tcad` files, a plain SHA-256 of other files), its exact bytes,
  `W6003`/`E6003` and strict mode, `rev=` against the configured `meta revision` (`E6005`), and notes
  on storage (no particular version control assumed) and locking after a release. `spec/bundle.md`
  defines the source hash byte for byte. Conformance cases `asm_lock*` and `asm_err_rev`.
- Rules for assembly files (#29): resolving `part()`/`assembly()` paths (relative to the file,
  inside the bundle, or `lib:`), instances (`config=`, override blocks, name scope), reference paths
  into rigid and flexible sub-assemblies, and placement (`rotate=` in order about the fixed axes, then
  `at=`; nested placements composed); `ground` takes no arguments; `E6006`; canonical argument order
  for `instance`. Conformance cases `asm_placement` (cross-checked against build123d) and 15 invalid
  `asm_err_*` bundles (`tools/gen_assemblies.py`).
- Conformance cases for connectors (#28): `con_hole_frames`, `con_explicit`, `con_revolution`,
  `con_split_axis`, `con_mirror_holes` and `con_datum_hole` with expected frames cross-checked against
  build123d, and eight invalid parts (`con_err_*`).
- Conformance cases for `publish` (#28): `pub_surfaces`, `pub_edges`, `pub_split`, `pub_sphere`
  and `pub_torus` with entities cross-checked against build123d, and five invalid parts (`pub_err_*`).
- Connectors and published faces on the six hydraulic parts (pin joints, rod threads, ports, tie rods,
  mounting faces, bearing surfaces), cross-checked against their build123d models; the clevis also for
  its `heavy` configuration. `con_suppressed` and `con_err_connector_ref`.
  `compare_reference.py` also compares connector frames.
- `con_sweep_flange`, `con_sweep_pocket`, `con_sweep_shell`, `con_sweep_mirror`: the naming-robustness
  parts with connectors (on pattern instances, tagged faces, mirrored holes, chamfered bore walls),
  whose frames are listed for every swept parameter set (#28).

### Fixed
- Nine assembly cases of #38 and #39 were not in canonical form (spec/canonical-form.md): the flag
  `flexible` came before `at=`, and some `config` blocks spanned several lines. Their generator now
  writes them canonically; their expected results are unchanged.
- `spec/diagnostics.md` said that a file with *any* error has no canonical form. That contradicted
  `spec/canonical-form.md` (syntax errors only) and the corpus, whose invalid cases are in canonical
  form. Both now say syntax errors only, and `canonical-form.md` defines them: the `E1xxx` codes,
  `E0101`, `E0103`, and `E0001` for a statement that starts with a reserved word.
  `corpus/README.md` says which cases are exempt from canonical form.
- `hyd_rod_clevis` (and `spec/examples/rod_clevis.tcad`): `pin_dia` ranges from 10 to 36 mm instead
  of 60 mm (#96): from 37 mm the bore's rim chamfer reaches the faces of the 40 mm jaw, and from 40 mm
  the bore leaves it. `expected.json` has a sweep over 10, 15, 20, 25 and 28 mm, where the topology
  stays the same, and a new `builds` list for 30, 34 and 36 mm, where it changes (the chamfer meets
  the nose fillets, the bore cuts the fillets) and the part must still build and match; values from
  the build123d model. The failure at 32 mm reported in #96 was a kernel artifact, see below.
- `spec/naming.md`: what a kernel stores as several faces or edges where geometry has one (cut at the
  seam of a periodic surface) is one face or one edge. Faces with the same ID on the same surface
  that share an edge are one face, and ordinals count these pieces. Edges that join the same faces
  and continue one another on one line or circle are one edge, and a reference selects all of them.
  Edges with the same faces are ordered by their halfway point (a closed circle by its centre)
  rather than "midpoint position", which a kernel's seam decides for a closed edge.
- § Degrees of freedom counts only the bodies that a mate refers to: an instance that no mate refers to
  stays where it is placed (§ Solving) and adds no degrees of freedom, as `asm_placement` already
  assumed.

### Clarified
- `spec/features.md` § Published geometry: a tool may store a tessellation or sampled polyline of
  free-form entities at a resolution of its choosing (the fixed "modeling tolerance times 100" is
  removed); the accuracy that mates need is defined with the mates (#37).
- `spec/assembly.md` § `connector`: naming of single- and multi-position holes and skipped pattern
  instances; the order flip → rotate → offset and the sense of `rotate`; `origin_at` along the oriented
  axis; explicit directions keep their sign; diagnostics for wrong `from=`, zero directions and name
  clashes. Canonical argument order for `connector`.
- Connectors on a face of revolution split into pieces take all pieces (one axis) unless an ordinal
  picks one; `from=` accepts mirrors of holes (`.m1` original, `.m2` copy, nested outermost first);
  a hole on a datum plane gives a connector on the plane with z opposite to the drilling direction.
- `spec/assembly.md` § `publish`: faces or edges (not both), edge chains, split faces, the order of
  entities, and the kernel-independent parameters of each surface and curve type.
- Connectors and published entities that refer to a suppressed feature are suppressed with it
  (`I6014`); connectors may not refer to other connectors (`E5002`; share a frame through a `csys`).

### Changed
- Sub-assemblies and assembly configurations are normative (#38, #39): `spec/assembly.md`
  § Sub-assemblies (rigid and `flexible`) and § Configurations and suppression (`<instance>.config`,
  boolean `suppress if`); ADR 0020 is accepted. The status of § Statements now also lists `rev=` and
  `@hint(...)`, normative since #30 and #33, and every mate kind.
- Couplings and surface mates are normative (#36, #37): `spec/assembly.md` § Couplings and § Surface
  mates, with unwrapped angles and the surface mates in § Solving; ADR 0018 and ADR 0019 are accepted.
  Every mate kind in the table of the statement `mate` is now normative.
- Joints are normative (#34, #35): `spec/assembly.md` § Joints, with their drives, limits, poses and
  sweeps, and the joint kinds of the statement `mate`; `I6203` and `E6302` are in
  `spec/diagnostics.md`. ADR 0017 is accepted.
- The classic mates and solving are normative (#33): `spec/assembly.md` § Classic mates and § Solving
  (except joint limits and `drive`, #34), the statement `mate`; `mate_decl` is in `grammar.ebnf`;
  `E6101`, `E6102`, `W6103`, `I6201`, `I6202` and `E6301` are in `spec/diagnostics.md`.
- The version lock is normative (#30): `spec/assembly.md` § Version lock, with `W6003`, `E6003` and
  `E6005` in `spec/diagnostics.md`. Only the `[libraries]` table of § Files and bundles stays a draft.
- Assembly files are normative (#29): `spec/assembly.md` § Files and bundles (without the version lock
  and libraries), § Assembly file for `meta`, `param`, `instance`, `ground`, `config` and `tag`,
  § Instances, § References and § Placement before solving. `assembly_decl`, `instance_decl` and
  `ground_decl` are in `grammar.ebnf`; `E6001`, `E6002`, `E6004`, `E6006` and `E6012` are in
  `spec/diagnostics.md`. The other assembly statements stay drafts.
- Connectors and published geometry are normative: their rules moved from `spec/assembly.md` (draft)
  to `spec/features.md` § Connectors and § Published geometry, unchanged. `connector_decl` and
  `publish_decl` are in `grammar.ebnf`; `E6011` and `I6014` are in `spec/diagnostics.md`; the
  versioning table lists both keywords as normative. `spec/assembly.md` keeps summaries (#28).
- The repository holds the format only. The specification no longer describes a particular program:
  command lines, caches, exports, the language server, the agent interface and the viewer were removed
  from `spec/` (the chapters `mcp.md` and `viewer.md` entirely), and the implementation and its tests
  were removed. `kernel.md` is now "Geometric semantics", with T2 as the conformance criterion between
  implementations; `bundle.md` keeps the layout, archive and source hash; `io.md` keeps only `import` (exports
  are a tool's concern); `diagnostics.md` defines validity and the standard codes;
  the requirements document is now about the format (section numbers unchanged).
- STEP is never required by the format; tools produce it on request.
- Phases may overlap; a phase is complete when its gate holds.

### Added
- Format 0.2: schema-evolution rules, keyword gating by the file header, `E0103`, migration rules
  (`spec/versioning.md`, ADR 0016).
- Part metadata (`meta`, `meta.<key>` overrides in configurations; `spec/features.md`); the hydraulic
  corpus parts and the rod clevis example carry part numbers.
- Draft Phase 2 specification: assemblies, connectors, mates, BOM (`spec/assembly.md`, ADR 0015).
- Roadmap (`docs/roadmap.md`).

## Format 0.1 (2026-10-19)

- Specification of single parametric parts: lexical structure, grammar, canonical form, diagnostics,
  reserved keywords, units, expressions, parameters and configurations, sketches and constraints,
  features (reference geometry, extrude, revolve, sweep, loft, holes, fillets, chamfers, shell, draft,
  rib, patterns, mirror, STEP import), persistent naming, geometric semantics, bundle layout.
- Conformance corpus of 43 parts (sketch stress, primitives, features, naming robustness with parameter
  sweeps, hydraulic components) with build123d reference models.
- ADRs 0001, 0004, 0006 and 0010.
