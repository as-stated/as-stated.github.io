# Run 07 media-boundary arithmetic certificate

This pinned Lean 4.36.0 bundle checks the exact rational initial-point arithmetic for the printed positive-invariance claim in Liu, Qiu and Liu, *Mathematical Biosciences and Engineering* 22(5) (2025), 1109–1139, DOI 10.3934/mbe.2025040, Theorem 3.1. The publisher PDF has SHA-256 `1abeba69a3a269a80e43127fabafe471d01c0a4d48ad6e731d1fb5dff71e96da`. `SOURCE_FIDELITY.md` explains the scaling and the analytic step outside Lean.

On Windows with Lean 4.36.0 and Lake installed, extract the ZIP and run `pwsh -NoProfile -File .\reproduce.ps1` in its directory. The runner checks the four input hashes and empty dependency manifest, creates a fresh workspace under LocalAppData, runs `lake build` and a strict warnings-as-errors Lean check, audits five axiom reports and writes `ReproducedResult.json` to that workspace. It does not run `lake update`.

The certificate verifies an initial point on the media cap with strictly positive outward media derivative. Local ODE existence and boundary exit are separately reasoned, not formalized. It does not check the full epidemic theorem, the separate persistence finding or numerical simulations.
