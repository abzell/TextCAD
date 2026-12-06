# 0023. Bill of materials

- Status: accepted
- Date: 2026-12-06

## Context

`spec/assembly.md` § BOM said that lines are distinct (file, configuration, overrides, mirrored)
combinations, that phantom sub-assemblies dissolve and that items can be pinned, but not in which
order lines come, how item numbers are given out around pins, what a flat BOM counts, how mirror
copies and patterns are numbered, which fields a line has, or how two tools can tell that they made
the same BOM.

## Options

1. **What the format fixes:** only the lines and quantities; or also item numbers, fields and a
   canonical JSON form.
2. **Line order:** by first appearance in the source; by file path; by part number.
3. **Item numbers in an indented BOM:** one sequence over the whole tree; or one per level.
4. **Pins and the other numbers:** pinned lines push the others along; or the others skip pinned
   numbers.
5. **A flat BOM:** every line of every level; or only the lines that have no children.
6. **Mirror copies:** the seed's line; their own line, with their own part number.
7. **Kind in the key:** a line per (file, configuration, overrides, mirrored); or the kind too.

## Decision

- Option 1, all of it. A drawing's balloons, an ERP export and a conformance case need the same item
  numbers and fields from every tool; presentation (tables, CSV, columns shown) stays with tools, and
  `columns=` only says what a table shows.
- Option 2, first appearance: members in the source order of the statements that make them, pattern
  copies in copy order. It is stable under edits elsewhere in the file and is what a designer reads
  top to bottom. `numbering=sorted_by_number` sorts by part number for those who number by it.
- Option 3, one sequence per level, as drawings balloon one level at a time; a sub-assembly's lines
  are numbered the same wherever it is used. A flat BOM is its own list, numbered afresh.
- Option 4, the others skip pinned numbers, so a pin never moves another pinned line, and adding a pin
  moves only the unpinned lines from its number on.
- Option 5, only lines without children (parts and purchased assemblies): what is bought or made as
  a piece. Made sub-assemblies are the indented BOM's structure.
- Option 6, their own line, marked mirrored, with `meta mirrored_number` (`W6503` falls back to the
  part number). A mirror copy is a different physical part; an opposite-hand part is simply another
  file. Whether a member is mirrored is the parity of the mirror copies on its path, so a mirror of a
  mirrored sub-assembly is not mirrored.
- Option 7, the kind too: an instance marked `bom=purchased` is ordered differently from a made one
  of the same file.
- A phantom member is replaced by its contents where it stands, so dissolving keeps first-appearance
  order. `bom=exclude` and suppressed instances have no members; excluded instances still count in
  mass, which is physical.

## Consequences

- A BOM depends only on the files, the configuration and the volumes and materials of the parts;
  tools that agree on those agree on the BOM byte for byte in its canonical JSON (masses within a
  relative 1e-9).
- Lines for fastener stacks, routes and weldments come with those statements.
- `meta mirrored_number` is a new part metadata key.
