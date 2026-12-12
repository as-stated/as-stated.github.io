param()
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$sourceRoot=$PSScriptRoot
$record=Get-Content (Join-Path $sourceRoot 'VerificationResults.json') -Raw | ConvertFrom-Json
$manifest=Get-Content (Join-Path $sourceRoot 'lake-manifest.json') -Raw | ConvertFrom-Json
$warm=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'LeanPilot'
$workspace=Join-Path $warm ('Run35FullBatch-reproduce-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $workspace | Out-Null
foreach($name in @('Campaign.lean','lakefile.lean','lake-manifest.json','lean-toolchain')){
  $from=Join-Path $sourceRoot $name
  if((Get-FileHash $from -Algorithm SHA256).Hash.ToLowerInvariant() -cne $record.file_hashes.$name){throw "Input hash differs: $name"}
  Copy-Item -LiteralPath $from -Destination (Join-Path $workspace $name)
}
foreach($p in $manifest.packages){
  $folder=Join-Path $warm ('.lake/packages/'+$p.name)
  $head=& git -C $folder rev-parse HEAD
  if($LASTEXITCODE -ne 0 -or $head -cne $p.rev){throw "Pinned package differs: $($p.name)"}
  $dirty=& git -C $folder status --porcelain --untracked-files=no
  if($LASTEXITCODE -ne 0 -or $dirty){throw "Pinned package dirty: $($p.name)"}
}
Push-Location $workspace
try {
  $version=& lake env lean --version
  if($LASTEXITCODE -ne 0 -or $version -notmatch 'Lean \(version 4\.36\.0,'){throw 'Unexpected Lean toolchain'}
  $build=& lake build 2>&1
  if($LASTEXITCODE -ne 0){throw ('Build failed: '+($build | Select-Object -Last 5 | Out-String))}
  $strict=& lake env lean -DwarningAsError=true Campaign.lean 2>&1
  if($LASTEXITCODE -ne 0){throw ('Strict check failed: '+($strict | Select-Object -Last 5 | Out-String))}
  $lines=@($strict | Where-Object {$_ -match 'depends on axioms:'})
  if($lines.Count -ne 5 -or ($strict | Select-String 'sorryAx')){throw 'Axiom inventory differs'}
  [ordered]@{status='passed';toolchain=$version;workspace=$workspace;source_sha256=(Get-FileHash (Join-Path $workspace 'Campaign.lean') -Algorithm SHA256).Hash.ToLowerInvariant();axiom_lines=$lines;checked_at=[DateTimeOffset]::UtcNow.ToString('o')} | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $sourceRoot 'ReproducedResult.json') -Encoding utf8
  Write-Output 'PASS'
} finally {Pop-Location}
