# OpenSCAD handoff · 2026-12-03

- Test ownership passes to the maintainer on the Mac mini.
- [PR #21](https://github.com/Altern92/openscad-cad-skills/pull/21) · agent/python-freeze documents the Python reference freeze.
- [PR #23](https://github.com/Altern92/openscad-cad-skills/pull/23) · agent/p60-fix fixes the nominal Ø5 bore at $fn=32 and removes a stale mutant.
- [PR #22](https://github.com/Altern92/openscad-cad-skills/pull/22) · agent/parity-corpus records and replays Python fixtures. CI covers Linux and Windows with FEA and STEP environments.
- P62, P81, P80 and P83 remain on their respective [PRs #13–#16](https://github.com/Altern92/openscad-cad-skills/pulls). P70, wave 1 status, P84 and P61 follow-up are [PRs #17–#20](https://github.com/Altern92/openscad-cad-skills/pulls).
- After #21 and #23 merge, select the exact reference SHA and run the corpus workflow once. Check totals on both platforms and require ENV-SKIP=0.
- Full parity remains unverified. Old CI Linux 6926/7039 and Windows 3627/4287. The 2752 missing Windows invocations still need full attribution.
- The targeted Windows parity batch matched 28/29. The p27_fasteners 300 mm lid case had one NumPy allocation failure. Two direct reruns and one wrapped rerun returned the intended geometry failure.
- [Sanitized Windows regression, probes and logs](bench/results-2026-12-03/) are in this branch. Older published evidence remains on results-2026-12-02.
- No repository tests were run for this handoff.
