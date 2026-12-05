# As Stated Lean verification bundle

This optional bundle contains the exact Lean sources, toolchain pins, Lake manifests, and machine output used for the local checks dated 2026-12-05. Each source and pin file is hash-bound in this bundle’s `VerificationResults.json`. `VerificationResults.json` records all twelve successful checks, their elapsed times, source and pin hashes, dependency revisions, and the `#print axioms` output. Source-to-Lean translation was reviewed by GPT-6.2 Sol at Medium effort (AI-only; no human verification).

## Reproduce from a fresh copy

Requirements: Windows PowerShell 5.1 or later, Git, elan with Lean 4.36.0, and network access for first-time dependency/cache downloads. Install the pinned toolchain if needed:

    elan toolchain install leanprover/lean4:v4.36.0

Download and extract `lean-verification-2026-12-05.zip`. From the extracted folder, run:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1

The script checks the extracted source and pin hashes, copies the project to a generated workspace under the current user's LocalAppData, and keeps dependencies and build output outside the extracted source bundle. It reuses the external LeanPilot package cache only if all nine package revisions match the pinned manifest; otherwise it uses a dedicated LocalAppData cache. It suppresses Mathlib's full-cache hook during a first-time Lake update and fetches only the imported module closures. It then checks each Lean file with warnings-as-errors, audits proof placeholders and axiom declarations, and builds both Lake targets. Results and any `#print axioms` output are written to `PublicRunResults.json` in that generated workspace.

To smoke-test fallback from an incomplete shared package cache without downloading dependencies, run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1 -TestCacheFallback`. During a full run, the script verifies the Git command status before trimming revision output, checks `lake env lean --version` for Lean 4.36.0, and restores the hash-verified `lean-toolchain` file when reusing an existing generated workspace.

The Lakefiles in the archive are the exact files used for the recorded run. The script edits only their generated-workspace package/build paths; it preserves the Lean sources, toolchain, Mathlib tag, and package commit pins.

The recorded first-wave direct check suppresses only the existing `linter.unusedVariables` and `linter.style.haveILetI` warnings; the five second-wave modules remain fully warnings-as-errors. The reproduction runner reuses the generated workspace and overwrites `PublicRunResults.json` on rerun, so copy that file elsewhere if you need to preserve separate runs.

The portable runner's first attempt failed because it checked the top-level second-wave file before Lake had built its local imported modules. The runner now builds each Lake target before strict direct checks. The earlier warm generated-workspace regression passed all twelve checks in 95.879 seconds after a deliberately altered generated Lakefile was restored from the hash-verified bundle. This sanitized candidate copy passed all twelve checks in 95.539 seconds with no dependency downloads. The original pilot verification run took 71.274 seconds.

## What the checks cover

- Convexity classification: a scalar instance of Theorem 2 and formulation (8) violates the convexity conclusion under the printed Assumptions 1–2. The source-to-Lean upper-bound conjugacy bridge was reviewed separately. The equivalence conclusion is not challenged, and the publisher VOR evidence is partial.
- Adversarial fairness: the ordinary EOd and DP maxima for the eight-observation witness. The Lean classifier is a clipped-ramp plateau, not the released record's smooth classifier; Appendix D and threshold-saturation claims are outside scope.
- OUE variance: one fixed true-one-user conditional count variance. The source is PMC JATS text; no rendered PDF was retained.
- Safeguarded gradient: one admissible infinite weak-descent execution. Theorem 1's separate global-Lipschitz premise is not refuted.
- Parametric metric topology: only the symmetric two-point witness for Theorem 3.13 is checked; it differs from the public note's displayed infinite directed witness. A second case claim and Proposition 3.19 are unchecked. Theorem 3.11 is a separate supplementary theorem.
- Transportation simplex: only the initial zero-step loop and objective equality are checked. The later pivot, potentials, and optimality are unchecked; no cycling or nontermination claim is made. Proposition 1 is only the positive-step 2-by-2 rectangle specialization.

Lean checks the encoded mathematical statement. It does not by itself establish that the encoding reproduces the paper faithfully; the fidelity notes above and on each case page scope that separate review. Supplementary theorems do not extend or support the corresponding counterexample claims.

The original pilot verification run took 71.274 seconds. The sanitized candidate used the same nine package revisions, and its targeted Mathlib cache check reported “No files to download”; no dependency downloads were observed. A cold setup requires network access for source and Mathlib cache downloads. The generated workspace and builds are outside the extracted source bundle. See `VerificationResults.json` for the build results and axiom output.
