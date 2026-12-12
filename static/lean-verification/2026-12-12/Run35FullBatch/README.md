# Run 35 full-batch Lean certificate

This pinned Lean 4.36.0 / Mathlib v4.36.0 bundle checks the finite null-coordinate witness described in public case TA-2026-179. The individual projected-gradient square sum is 2, the full-batch mean gradient is zero, and a null coordinate initialized at 1/10 retains square 1/100. The full SGD theorem is not encoded.

Run `reproduce.ps1` on Windows with `lake`, `lean`, `git` and the nine pinned package checkouts in `lake-manifest.json`. It byte-checks the source and pin files, verifies clean revisions, builds in an isolated workspace, and runs Lean with warnings treated as errors. `VerificationResults.json` records the successful checks and exact pins; the full local logs and independent review remain private. No third-party PDF is included.
