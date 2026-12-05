# 0017. Joint coordinates: definitions, angle windows and per-coordinate drives

- Status: proposed (Phase 2 draft, #34 and #35; accepted with their first implementation)
- Date: 2026-12-05

## Context

Joints (`revolute`, `slider`, `cylindrical`, `planar`, `ball`, `universal`, `pin_slot`) leave degrees
of freedom with names. The names and their values are part of the format, not of a tool:
`drive=`, `min=`, `max=`, poses, sweeps, couplings (#36) and the conformance cases all refer to them.
Three things had to be fixed: what each coordinate measures (zero and sign), how an angle that
wraps around is compared with a value or a limit, and how one coordinate of a joint with several is
driven or limited.

## Options

1. **Coordinates of `a` relative to `b`** (`F_a = F_b · J(q)`) versus the reverse. Relative to `b` matches
   the classic mates, where `distance` and the orientation flags are measured on `b`.
2. **Ball:** a rotation vector (no singularity at the identity, but three numbers that do not mean
   much one by one), Euler angles z-y-x (yaw, pitch, roll: familiar from vehicles and robotics;
   singular at pitch ±90 deg), or x-y-z.
3. **Angles that wrap:** always `(−180, 180]`; a window centred on the limits; or unbounded angles
   continued from the start (multi-turn). Unbounded angles make the reported value depend on the
   history of the solve, which a format cannot pin down; a window depends only on the text.
4. **Driving one coordinate of several:** a list (`drive=[10 mm, _]`) needs a placeholder for a free
   coordinate and makes the order of coordinates part of every file; per-coordinate arguments
   (`drive_distance=`) need no new syntax and name what they drive.

## Decision

- Every coordinate is of `a` relative to `b`, defined in spec/assembly.md § Joints with the motion
  `J` that places `a`; `opposed` applies to `a`'s frame first, as for `fastened`.
- `ball` reports z-y-x angles `rz`, `ry`, `rx` (`R = Rz · Ry · Rx`, `ry` in `[−90, 90]`); at the
  singularity `rx` is 0. `ball` takes no limits for now: limits on Euler angles do not describe a
  physical stop, and a cone limit is left for later.
- Angles are reported in a 360 deg window: `(−180, 180]` without limits, centred on the limits
  otherwise. Driving values and limits are taken into that window, so `270 deg` and `−90 deg` mean the
  same; limits more than 360 deg apart are an error (multi-turn motion is a `screw` or coupling, #36).
- `drive=`, `min=` and `max=` for joints with one coordinate; `drive_<coordinate>=`,
  `min_<coordinate>=` and `max_<coordinate>=` for any joint.
- A **sweep** steps a driving parameter and starts each step from the previous solution, so that the
  branch of a mechanism (the two closures of a four-bar) is the one it starts on, without unbounded
  angles.

## Consequences

- The conformance cases can give exact coordinates and transforms for every joint, including a four-bar
  through a sweep (Freudenstein's equation).
- A joint that turns through several revolutions cannot be limited or reported as one number; it
  needs the couplings of #36.
- `rz` and `rx` jump at the `ball` singularity; tools that animate a ball should interpolate rotations,
  not angles.
