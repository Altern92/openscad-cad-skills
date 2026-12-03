# P70 Windows toolchain failures on 3fa5f1f

Only fixtures with explicit Windows or POSIX-compatibility evidence are listed. The corresponding Mac and Linux fixture outcomes are pending. Generic package errors, timeouts and geometry assertions are tracked in the JSON.

| Fixture | First failing line | Platform evidence |
| --- | --- | --- |
| `bore_candidates` | `generator failed` | `FileNotFoundError: [WinError 2] The system cannot find the file specified` |
| `dynamics_gates` | `FAIL axis arm (rotary): J 0.000528567 kg m2 about (0.00, 10.00, 0.00) dir (0.00, 0.00, 1.00); required motor torque 0.5193 N m = (1e-05 + 0.0005286) x 500 rad/s2 + (0.2 + 0.05) / 1; motor 0.6 N m` | `OSError: [WinError 193] %1 is not a valid Win32 application` |
| `fail_hints` | `Traceback (most recent call last):` | `OSError: [WinError 1314] A required privilege is not held by the client: '<user>\\AppData\\Local\\Temp\\openscad-t2-3fa5f1f-2026-12-03\\.claude-plugin' -> '<user>/AppData/Local/Temp/tmp.BQjEXpPtIp/shim\\openscad-t2-3fa5f1f-2026-12-03\\.claude-plugin'` |
| `fea_gates` | `[ok] expected exit 0, got 1` | `OSError: [WinError 193] %1 is not a valid Win32 application` |
| `rules_cover_and_pervasive` | `Traceback (most recent call last):` | `FileNotFoundError: [WinError 3] The system cannot find the path specified` |
| `rules_gate_fails_unchecked_project` | `Traceback (most recent call last):` | `FileNotFoundError: [WinError 3] The system cannot find the path specified` |
| `sensitivity` | `Traceback (most recent call last):` | `FileNotFoundError: [WinError 2] The system cannot find the file specified` |
| `slicer_oracle_stub` | `agree/stricter: expected exit 0, got 1: Traceback (most recent call last):` | `OSError: [WinError 193] %1 is not a valid Win32 application` |
