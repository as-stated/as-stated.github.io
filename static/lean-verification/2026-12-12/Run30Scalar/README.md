# Run 30 scalar Lean certificate

This bundle checks exact real scalar arithmetic for the printed equation (2.2) in Dong, Guo and Wu, *Operators and Matrices* 19 (2025), DOI 10.7153/oam-2025-19-15. A separate source-fidelity review checked the admissible operator reduction. Lean does not encode the full operator theorem or a repaired inequality.

Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1` from the extracted bundle. The runner verifies source and pins, builds the target, checks strict Lean and audits axioms. It writes a fresh result under LocalAppData outside the source bundle. Do not run `lake update`.
