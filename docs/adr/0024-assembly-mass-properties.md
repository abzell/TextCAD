# 0024. Assembly mass properties

- Status: proposed
- Date: 2026-12-06

## Context

`spec/assembly.md` § Mass properties said that an assembly's mass, centre of mass and inertia come
from its parts' geometry and densities, with `meta mass` overriding, but not which instances count,
how a mass override changes the inertia, what a part without a material contributes, how mirrored
bodies and lumped sub-assemblies enter, which sign convention the tensor uses, how principal axes are
chosen, or how two tools can tell they agree.

## Options

1. **Which instances count:** what the BOM lists; or every physical body (excluded and phantom
   instances too, not suppressed or skeleton ones).
2. **`meta mass` on a part:** the mass only, inertia from the geometry at its own density; or the
   geometry's inertia scaled to the given mass.
3. **A part without a mass:** an error; a warning and zero mass; a default density.
4. **`meta mass` on a sub-assembly:** ignored; replaces its contents as one body.
5. **Tensor sign:** products of inertia `+∫xy dm`; or the tensor of `L = I ω` (negated products).
6. **Principal axes:** any eigenvectors; or a fixed order and sign rule.

## Decision

- Option 1, every physical body. A shim left off the BOM still weighs something; a phantom kit is a
  BOM device, not an absence. Suppressed instances are not in the product; skeletons have no solid.
- Option 2, scaled: `I_c = (m / V) J`. A purchased part modelled as an envelope with a datasheet mass
  should not carry the inertia of a solid block of steel; scaling assumes uniform density, which is
  the only assumption the file supports. `meta com` moves the centre without changing `J`.
- Option 3, `W6601` and zero mass, reported only when mass properties are made, so that a build or
  a BOM of an assembly with an unmaterialled label stays clean.
- Option 4, one body: the given mass, `meta com` or the computed centre, and the computed inertia
  scaled to the given mass. Its contents' `W6601` are not reported, since their masses are replaced.
- Option 5, the tensor of `L = I ω`, with negated products: it is what rotates as `R I Rᵀ` (also
  under a reflection, so mirror copies need no special case) and what solvers and most CAD tools show.
- Option 6, ascending moments; `a₁`, `a₂` with their largest component positive, `a₃ = a₁ × a₂`. A
  conformance case can then compare axes, except where moments coincide.

## Consequences

- Tools agree on mass properties to the T2 tolerances of § Comparing given the same part volumes,
  centroids and unit-density inertias, which spec/kernel.md already fixes for parts.
- Mass properties depend on the pose, so a sweep can report them at every step (a crane's centre of
  mass along its boom stroke).
- Non-uniform density within a part (inserts, coatings) is out of scope; model such parts as several
  bodies or give `meta mass` and `meta com`.
