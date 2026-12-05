import Lake
open Lake DSL

package asStatedSecondWave where
  version := v!"0.1.0"
  packagesDir := "../../../../../../AppData/Local/LeanPilot/.lake/packages"
  buildDir := "../../../../../../AppData/Local/LeanPilot/SecondWave/build"

require mathlib from git
  "https://github.com/leanprover-community/mathlib4.git" @ "v4.36.0"

@[default_target]
lean_lib SecondWave
