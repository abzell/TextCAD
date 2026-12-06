# 0022. Skeletons and `uses`

- Status: accepted
- Date: 2026-12-06

## Context

Top-down design keeps the layout of an assembly (lengths, pivot points, layout lines, the frames where
parts go) in one place and builds the parts from it. `spec/assembly.md` § Skeleton named `uses` and
`skeleton(...)` but did not fix what a part may read, how a part follows the skeleton's
configurations, whether an assembly may change the skeleton it places, how the skeleton enters the
source hash and the lock, or what makes a skeleton valid when it has no solid.

## Options

1. **What a part reads:** everything of the skeleton, faces and edges included; or only its parameters,
   datums, sketches and connectors.
2. **Which values a part reads:** the values the skeleton instance has in the assembly that places the
   part (in-context); or the skeleton file's own values in a configuration that the part names.
3. **Changing the layout from an assembly:** an override block on the skeleton instance; or only
   `config=`.
4. **Choosing the skeleton's configuration:** `config=` on `uses` only; also `<alias>.config = <name>`
   in a configuration of the part; or the skeleton's configuration follows the part's configuration of
   the same name.
5. **The skeleton in the source hash and the lock:** the skeleton's text in the part's hash; the
   skeleton's source hash in the part's hash; and in the part's lock entry or not.

## Decision

- Option 1, only parameters, datums, sketches and connectors. These are the layout; faces and edges of
  a skeleton's solids would make a part depend on the skeleton's persistent names and kernel results,
  which is the in-context modelling the format leaves out.
- Option 2, the file's own values. A part file then means the same thing wherever it is used, can be
  built, cached and checked on its own, and has one source hash per configuration. In-context values
  would make the same part file a different part in every assembly.
- Option 3, `config=` only (`E5001` for an override block). An override on the instance would change
  the layout the assembly is mated to but not the layout the parts were built from; variants of the
  layout are configurations of the skeleton, which every reader can name.
- Option 4, `config=` and `<alias>.config`, the same form an assembly uses for its instances' configurations
  (§ Configurations and suppression). Matching configurations by name would tie unrelated files'
  naming together. Because an assembly can still choose a part's configuration and the skeleton's
  independently, `W6016` reports a part built for another configuration of a skeleton than the one it
  is placed with.
- Option 5, the skeleton's source hash, as its own `uses:<alias>` piece of the part's hash: it carries
  the skeleton's configuration and, recursively, the skeletons it uses. The lock entry of the part leaves
  it out, as it leaves out imports: the skeleton is listed by itself, so a skeleton edit changes one
  lock line, not the line of every part that uses it.
- A part with no solid feature is valid; `E5006` keeps its meaning (a statement that needs a body).

## Consequences

- Parts read a skeleton in the skeleton's frame, which is taken to be their own; a part that builds
  its geometry from the skeleton's datums is placed by putting its `origin` on the skeleton's `origin`.
- A skeleton's connectors serve as coordinate systems in the part (`connector seat csys=layout.seat`),
  so a part can expose the frame where the layout puts it.
- A skeleton instance is a body of the solve but adds no geometry, mass, BOM line or interference
  check, even when the skeleton has solids.
- Changing the layout means editing the skeleton or adding a configuration to it; an assembly that
  wants two layouts at once places two configurations and gives each part the matching one.
