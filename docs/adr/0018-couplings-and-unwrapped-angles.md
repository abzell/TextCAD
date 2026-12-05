# 0018. Couplings: references to joints and unwrapped angles

- Status: proposed (Phase 2 draft, #36; accepted with its first implementation)
- Date: 2026-12-05

## Context

Couplings (`gear`, `rack_pinion`, `screw`, `couple`) relate the coordinates of joints (ADR 0017). Two
things had to be fixed: how a coupling names what it relates, and how an angle that turns through
several revolutions is represented. A gear train driven through two turns of its input must report
the output's angle as a multiple of two turns, not as its remainder; but ADR 0017 reports every angle
in a window 360 deg wide, so that the reported value depends only on the text.

## Options

1. **Arguments:** frames of instances (as the classic mates), or joints by mate name. A coupling
   relates motions that joints already define; naming the joint reuses its axis, zero and sign, and
   leaves nothing to infer about which motion is meant.
2. **Multi-turn angles:**
   - (a) keep the window and accept that couplings work only within half a turn: useless for gears;
   - (b) unbounded angles for every joint, continued from the start: the value then depends on the
     history of the solve (ADR 0017, option 3);
   - (c) unbounded ("unwrapped") angles only where a coupling uses them, with the turns fixed by the
     text where possible: by drives, which are not taken modulo a turn, propagated through the
     couplings, which hold exactly for the unwrapped values;
   - (d) as (c), and also store the turn count of every unwrapped angle in the file (a joint
     `@hint`), so that a pose written by `fmt --solve` keeps the turns of undriven coordinates.
3. **Dimensions of `couple`'s ratio:** a dimensionless number with angles in an implied unit, or a
   quantity whose dimension is that of the first coordinate over that of the second (`mm/deg`).

## Decision

- Couplings name joints by mate name, or one coordinate as `<mate>.<coordinate>`; a joint with one
  coordinate may be named bare. Mates may be named before they are declared.
- Option 2(c). An angle coordinate that a coupling uses is unwrapped: its drive and its limits are not
  taken modulo 360 deg, limits may be more than a turn apart, and its value is reported unwrapped.
  Drives fix the turns of every coordinate coupled to them; a coupled set with no drive starts in the
  window of ADR 0017 and counts turns continuously from the start, and a sweep step from the step
  before. Nothing new is stored in the file.
- `couple`'s ratio is a quantity of the dimension of the first coordinate over the second; mixed
  couplings write `mm/deg` or `deg/mm`. `rack_pinion` takes a radius (`distance = radius · angle` in
  radians) and `screw` a lead per turn, the units in which they are specified on drawings.

## Consequences

- A gear train, a rack and pinion or a lead screw reports exact coordinates through any number of
  turns when it is driven, which is how mechanisms are posed and swept; the conformance cases check
  this through two turns.
- Option 2(d) was not taken: an undriven coupled set that has turned several times (only possible by
  writing its poses, since a sweep is of a driving value) starts again within one turn when it is
  solved from the written poses. Where the ratios are whole numbers this changes nothing; otherwise
  the next solve may turn a member to the pose that matches the start's turns. A joint `@hint` can be
  added later without changing what this ADR fixes.
- A coordinate becomes unwrapped by being coupled, so adding a coupling changes how that joint's
  angle is reported (no longer windowed). Tools should show unwrapped values as such.
