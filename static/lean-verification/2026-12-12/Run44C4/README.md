# Run 44 finite C4 Lean certificate

This bundle checks the finite C4, k=1 maximality mismatch in *Efficient Enumeration of k-Plexes and k-Defective Cliques*, IPEC 2025, DOI 10.4230/LIPIcs.IPEC.2025.22. A separate source-fidelity review checked the published definitions and exact finite scope. Lean does not encode Algorithm 2 execution, all orders, the K4 threshold witness or an asymptotic bound.

Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1` from the extracted bundle. The runner verifies source and pins, builds the target, checks strict Lean and audits axioms. It writes a fresh result under LocalAppData outside the source bundle. Do not run `lake update`.
