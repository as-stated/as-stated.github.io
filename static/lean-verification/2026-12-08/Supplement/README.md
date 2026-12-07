# Lean verification supplement

The source files and exact build results here accompany versioned case records checked on 8 December 2026. Each panel states the mathematical scope covered by its certificate.

Extract the ZIP. With Git, Elan and Lake on PATH, open a Windows PowerShell session in the extracted Supplement directory and run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\reproduce.ps1
```

The script checks the recorded source inventory and pins, builds the library and directly checks every Lean module with warnings treated as errors. It reports the transitive axiom dependencies of the checked declarations. The pinned revisions are in lake-manifest.json. The runner prints the fresh result path under LocalAppData.
