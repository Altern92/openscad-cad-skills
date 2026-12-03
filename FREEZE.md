# Python checker freeze

The Python implementation is the reference for the Rust implementation, `scad-check`.

## Allowed

- Fix a reproduced false PASS or crash in an existing check.
- Show a reproducer on current `main`, add a fixture that fails before the patch, and show that the fixture kills a relevant mutant.
- Keep each change on its own branch and PR. The maintainer merges PRs and creates tags.

## Frozen interface

New gates, new fields in checker JSON inputs or outputs, and CLI changes belong in Rust. Keep parity recording and replay outside the Python checker interfaces.

## Verdict differences

Treat a Rust/Python verdict difference as a Rust defect until a reproducer proves the Python result incorrect. For a confirmed reference defect, land the narrow Python correction with its evidence and regenerate the applicable parity records.

PRs #13–#16 remain under maintainer review. The maintainer decides acceptance based on the full suite.
