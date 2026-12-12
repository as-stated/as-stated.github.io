# Run 45 L5 signed-flip witness

This pinned Lean 4.36.0 bundle verifies a finite coordinate witness against the printed L5 symmetry description in Cohn and Rajagopal (2026), DOI 10.1007/s00454-026-00841-x, paragraph after Theorem 2.1. The final publisher source is identified and the scaling bridge explained in `SOURCE_FIDELITY.md`.

Run `pwsh -File reproduce.ps1` on Windows with Lean 4.36.0, Lake and the manifest-pinned Mathlib packages available under `%LOCALAPPDATA%\LeanPilot\.lake\packages`. The script checks input and dependency revisions, builds the project and runs a strict theorem/axiom check in a fresh workspace. `VerificationResults.json` records the original successful run and exact source/pin hashes. The certificate covers the concrete signed-flip witness; the full symmetry group and main construction theorem are outside its formal scope.
