# 0021. Instance patterns and mirrored instances

- Status: proposed (Phase 2 draft, #40; accepted with its first implementation)
- Date: 2026-12-05

## Context

Assemblies repeat instances: a bolt in every hole of a flange, rails at a fixed spacing, spokes about
a hub, and the left and right brackets of a frame. `spec/assembly.md` § Repetition and variation named
the statements `pattern` and `mirror_instance` but did not fix when copies are placed, whether they take
part in the solve, how a copy follows a patterned connector, or how an opposite-hand part is posed.

## Options

1. **When copies are placed:** as bodies of the solve, with the seed's mates copied and re-bound; or
   after the solve, from the seed's solved pose.
2. **Following a connector:** copy every mate between the seed set and the followed connector,
   re-binding its argument to the next instance; or carry the seed's solved pose by the rigid motion
   that takes the first connector instance to the `k`-th.
3. **Choosing linear, circular or following:** flags `linear` and `circular`; or the one argument that
   only that kind takes (`follow=`, `dir=`, `axis=`).
4. **Pose of an opposite-hand part:** a least-squares fit over all its connectors; or one connector
   fixes it and the others are checked.

## Decision

- Option 1, after the solve. Copies of a bolt that is free to turn in its hole would add a degree of
  freedom each and leave the solve under-constrained in a way the author did not write; placing them
  from the solved seed gives every copy the seed's relation, adds nothing to the solve, and keeps its
  size independent of the number of copies. A mate may therefore not name a copy.
- Option 2, the rigid motion `F_k · F_1⁻¹`. It is what re-bound copies of the seed's mates would give
  when the seed holds its relation to the first instance, and it needs no mates to be found or copied.
  Connector order (suffixes compared level by level, by number) numbers the copies the way the part
  numbers its hole instances.
- Option 3, the argument. The canonical form puts flags after named arguments, so a flag would end
  the statement (`... skip=[3] linear`); the arguments already say which kind is meant, and naming two
  of them is an error either way.
- Option 4, one connector, the first the seed's part declares, with `W6015` for the others. The
  result does not depend on a fitting method, and a part modelled as the true mirror lands every
  connector exactly; a mismatch is a modelling error worth a warning, not a reason to move the part.

## Consequences

- Patterns and mirrors are evaluated in source order after § Solving; they never change the solution,
  the degrees of freedom or the joint coordinates.
- A mirror copy has a reflected transform (`mirrored: true` in results); kernels and exporters must
  carry a reflection, while an opposite-hand part is an ordinary right-handed instance.
- How a mirror copy is listed in a BOM (`meta mirrored_number`, `W6503`) is left to § BOM (#42).
- Copies cannot be mated. If a copy must be constrained differently from its seed, it is an instance
  of its own.
