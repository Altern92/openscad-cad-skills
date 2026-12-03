# Windows temporary path parity probe

The Windows pilot reused the existing collision, dimension and motion fixtures
and ran both a passing and a failing single-part command through validate_scad.sh.
The recorder captured 19 calls across ten checker types, stored 278,730 bytes of
deduplicated input blobs and reported no capture errors.

Before the fix, Python replay matched 17 calls. Both shell validator invocations
returned 5 instead of their recorded exits 0 and 1. Git Bash could not create the
Python shim using the translated temporary directory. Windows drive, short-name,
and MSYS path spellings also affected corpus-relative encoding.

After the fix, replay used the original drive spelling for the scratch location
and rebased recorded path spellings. Replaying the same blobs and records matched
all 19 calls. No fixture recording had to be repeated. The updated parity_selfcheck
also matched 3 of 3 reference calls, flagged exactly one changed exit code and
reported three missing Rust mappings.

The full Windows and Linux recordings already in progress are independent of
this pilot.
