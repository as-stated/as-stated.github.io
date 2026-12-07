# Lean verification source bundle

This bundle records source and dependency hashes for exact formal statements checked on 8 December 2026. Each case page states the theorem or counterexample encoded and the separately reviewed correspondence to its publication.

Install Lean through Elan, with Lake and Git on PATH, then extract the ZIP into a directory of your choice. On Windows run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1
```

The runner compares source and pin hashes with the recorded run, checks the package revisions, builds the library, and checks each Lean file with warnings as errors. It audits each proof declaration's transitive axiom dependencies. A matching LeanPilot cache is reused when available. The runner uses a new workspace under LocalAppData and prints the path of the new result file.

Toolchain: Lean 4.36.0. Mathlib: v4.36.0, revision fc4f59e577feb1a4956671bc04ac18aaaf8cd842. Package pins are in lake-manifest.json. The recorded time uses an existing pinned cache.
