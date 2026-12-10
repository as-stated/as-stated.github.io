# Lean certificate for the upper-equilibrium stability test

The certificate checks a specific strictly interior equilibrium of the vaccination-imitation
model in equation (2.5). It derives the Jacobian from the vector field and verifies a positive
real eigenvalue. The actual characteristic constant is −3/512, while the printed constant is
3/512 and gives a positive margin in equation (3.7). Source-to-Lean fidelity was reviewed
separately. The classical linearization theorem gives the nonlinear instability implication.
[Published article](https://doi.org/10.3934/mbe.2026048)

The bundle pins Lean 4.36.0 and Mathlib v4.36.0 at
fc4f59e577feb1a4956671bc04ac18aaaf8cd842. Extract the ZIP and run
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1` from the
extracted folder with Elan, Lake and Git available. The runner verifies source and dependency
hashes, builds the module, checks the proof again with warnings treated as errors, and checks
the declarations' axioms. It writes a fresh result outside the extracted folder.
`VerificationResults.json` contains the original successful run.
