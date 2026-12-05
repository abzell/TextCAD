# 0019. Surface mates: analytic contact, paths as joints, cams by offset profiles

- Status: proposed (Phase 2 draft, #37; accepted with its first implementation)
- Date: 2026-12-05

## Context

`tangent`, `path` and `cam` relate geometry that frames cannot express: faces that touch and curves
that a point follows. They take published geometry (spec/features.md § Published geometry), which is
described by kernel-independent parameters. Three things had to be fixed: which geometry they accept
and how exactly they hold, how the solution chooses among contacts, and how a path's position is
named and bounded.

## Options

1. **Geometry:** any surface, held to a tolerance by sampling; or only analytic surfaces and curves
   (planes, cylinders, spheres; lines and circular arcs), held exactly.
2. **Branch:** the start chooses ("closest"); or explicit flags and limits choose.
3. **Path coordinate:** a parameter of the curve (kernel-dependent); or the arc length from a start
   fixed by the geometry, as a joint coordinate with drives and limits.
4. **Cam profile:** contact of the follower's surface with the cam's faces in 3D; or the follower's
   centre on the offset of the cam's section by the follower's radius, in the plane of the section.

## Decision

- Option 1, analytic only. `tangent` takes planes, cylinders and spheres in the pairs of a table;
  cylinders touching another cylinder keep their axes parallel (line contact). `path` takes chains of
  lines and arcs; `cam` takes an extruded profile of lines and arcs and a roller or ball follower.
  Everything else is `E6101`. The equations use the unbounded surfaces and curves (a chain's ends are
  limits on its coordinate instead).
- Option 2, explicit: `outside` (default) and `inside` choose between the contacts of two curved
  surfaces and the side of a cam's profile; a plane's outward normal gives its side. Where a follower
  can touch at several places, the joints' limits choose. The start only chooses within a branch, as
  for the classic mates.
- Option 3: `path` is a joint with one coordinate `s`, the arc length from the chain's start, limited
  to the chain (or windowed on a closed chain). The start is fixed by the order of the edges in
  `publish` and, for one edge, by its geometry (an arc runs right-handed about its axis by the sign
  rule), so it does not depend on how a kernel orients edges.
- Option 4, the offset of the section: exact for lines and arcs, independent of the follower's own
  rotation, and the usual definition of a cam's pitch curve.

## Consequences

- Every surface mate holds within the tolerances of § Solving, so conformance can check poses at T2
  as for the other mates; the cases use closed forms (an eccentric's lift, an arc length).
- Free-form surfaces and curves (B-spline cams, spline paths) are not supported yet; adding them needs
  an accuracy rule and conformance with a tolerance, without changing what this ADR fixes.
- `path` coordinates join the joints' machinery: drives, limits (`I6203`, `E6302`), poses, sweeps and
  couplings.
- A flat-faced follower, cams with a profile that is not closed, and contact that switches between
  separate faces of a cam over time are left to later work.
