# Run 06 finite local-domain certificate

This Lean 4.36.0 package checks one finite fragment of the Open finding in public report TA-2026-208: the non-bootstrapped joint action set is nonempty while both local domains required by the printed universal-completion rule are empty. `false` represents local action 0 and `true` action 1. The source is Bianchi et al., *Scalable Safe Policy Improvement for Factored Multi-Agent MDPs*, PMLR 235 (2024), Algorithms 2, 3 and 8 and equation (1), PDF pp. 4–6 and 17. Source PDF SHA-256: `312cb56c9c479dfb3ebd3a921a6887917ed6421e77343d4daf4af8960eb151cb`.

The certificate does not encode the entire MDP, the source's data identifiers or counts, Algorithm 2 control flow, released code, experiments, or conditional convergence theorem. Those are reviewed separately in `SOURCE_FIDELITY.md`. Lean acceptance is a machine check of this encoding, not human verification or a change of the Open status.

To reproduce on Windows with `lake` and the pinned toolchain available, extract the ZIP and run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1`. The runner verifies the four source-file hashes, builds and checks in a new LocalAppData workspace, and leaves a result there. It does not update dependencies.
