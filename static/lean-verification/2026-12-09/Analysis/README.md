# Lean verification, 9 December 2026

These certificates accompany versioned As Stated case records. Lean checks the encoded statements. Each case panel describes the scope of its separate source review.

Extract this ZIP and run the following command from the extracted folder with Git, Elan and Lake on PATH.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1
```

The runner checks the source and dependency hashes, builds the library, and checks every Lean module with warnings treated as errors. The recorded result includes transitive axiom dependencies. The runner prints the path of the fresh result in LocalAppData.
