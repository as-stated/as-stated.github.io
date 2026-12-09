import Lake
open Lake DSL

package asStatedRegistryCampaign where
  packagesDir := "../.lake/packages"

require mathlib from git
  "https://github.com/leanprover-community/mathlib4.git" @ "v4.36.0"

@[default_target]
lean_lib Campaign
