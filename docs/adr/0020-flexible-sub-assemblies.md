# 0020. Flexible sub-assemblies and assembly configurations

- Status: proposed (Phase 2 draft, #38, #39; accepted with its first implementation)
- Date: 2026-12-05

## Context

A sub-assembly is reused: the same cylinder is placed at a fixed stroke as a spare and, between a base
and a boom, as the actuator whose stroke moves the boom. The first use needs the sub-assembly to be
one rigid body; the second needs its joints to take part in the parent's motion. Four things had to
be fixed: what happens to the sub-assembly's own `ground` when it joins the parent, where its
instances start, how its joints are named in the parent, and how a configuration chooses the
configurations of the instances it contains.

## Options

1. **Ground of a flexible sub-assembly:** kept (the grounded instance stays fixed in the parent's
   frame); kept relative to the sub-assembly's placement; or released, so that the parent's mates
   position it.
2. **Start:** the nested instances' own `at=` composed with the sub-assembly's placement; or their
   pose in the sub-assembly solved alone, composed with that placement.
3. **Names:** nested mates renamed into the parent's scope; or named by path (`cyl.stroke_j`).
4. **Instance configurations per configuration:** by overriding the instance's `config=` argument
   (`rod.config = long`), for this file's instances only; or for any nested path.

## Decision

- Option 1, released. A sub-assembly is grounded so that it can be solved alone; in a parent it is
  the parent that decides what is fixed. Keeping the ground would fix a part of a mechanism that the
  parent's mates must move (the cylinder's barrel turns about its pin), and the parent can always
  ground a nested instance through a mate.
- Option 2, the pose solved alone. It satisfies the sub-assembly's own mates, so the parent's solve
  starts close to a solution and, with the start rule of § Solving, picks the branch the sub-assembly's
  author solved; the nested `at=` values are starts in the sub-assembly's solve, not in the parent's.
- Option 3, by path. Paths are unique without renaming, match the instance paths of the results, and
  let a coupling of the parent name a nested joint. A rigid sub-assembly's joints are not joints of the
  parent, so naming one is `E6001` with a hint to make it flexible.
- Option 4, this file's instances only. A nested configuration is chosen in a configuration of the
  sub-assembly's file and selected from the parent with `<instance>.config`, so each file decides its
  own variants and the triple (file, configuration, overrides) of § Instances still identifies a build.

## Consequences

- A flexible sub-assembly behaves as if its statements were written in the parent with prefixed names,
  minus its `ground`; conformance checks its nested poses and joint coordinates by path.
- A rigid sub-assembly is solved once per distinct (file, configuration, overrides) and its notes are
  reported by its own file, not again by every parent.
- A parameter passed through the override block may drive a nested joint: driving a cylinder's stroke
  from the parent moves a boom, the usual way an excavator assembly is posed.
- Overriding a nested instance's configuration directly from a grandparent is not possible; adding it
  later would extend `<instance>.config` to paths without changing what this ADR fixes.
