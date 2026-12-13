param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$bundle = $PSScriptRoot
$record = Get-Content (Join-Path $bundle 'VerificationResults.json') -Raw | ConvertFrom-Json
$manifest = Get-Content (Join-Path $bundle 'lake-manifest.json') -Raw | ConvertFrom-Json
if ($manifest.name -cne 'asStatedRun06Domains' -or @($manifest.packages).Count -ne 0) {
    throw 'Unexpected Lake manifest or dependencies'
}
$workspaceRoot = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'AsStatedLean'
$workspace = Join-Path $workspaceRoot ('Run06Domains-reproduce-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $workspace -Force | Out-Null
foreach ($name in @('Campaign.lean', 'lakefile.lean', 'lake-manifest.json', 'lean-toolchain')) {
    $source = Join-Path $bundle $name
    $actual = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -cne $record.file_hashes.$name) { throw "Input hash differs: $name" }
    Copy-Item -LiteralPath $source -Destination (Join-Path $workspace $name)
}

Push-Location $workspace
try {
    $version = & lake env lean --version
    if ($LASTEXITCODE -ne 0 -or $version -notmatch 'Lean \(version 4\.36\.0,') {
        throw 'Unexpected Lean toolchain'
    }
    $build = & lake build 2>&1
    if ($LASTEXITCODE -ne 0) { throw ('Build failed: ' + ($build | Select-Object -Last 8 | Out-String)) }
    $strict = & lake env lean -DwarningAsError=true Campaign.lean 2>&1
    if ($LASTEXITCODE -ne 0) { throw ('Strict check failed: ' + ($strict | Select-Object -Last 8 | Out-String)) }
    $noAxioms = @($strict | Where-Object { $_ -match 'does not depend on any axioms' })
    if ($noAxioms.Count -ne 4 -or ($strict | Select-String 'sorryAx|depends on axioms:')) {
        throw 'Axiom inventory differs'
    }
    [ordered]@{
        status = 'passed'
        toolchain = $version
        workspace = $workspace
        source_sha256 = (Get-FileHash -LiteralPath (Join-Path $workspace 'Campaign.lean') -Algorithm SHA256).Hash.ToLowerInvariant()
        no_axiom_declarations = $noAxioms
        checked_at = [DateTimeOffset]::UtcNow.ToString('o')
    } | ConvertTo-Json -Depth 5 | Set-Content (Join-Path $workspace 'ReproducedResult.json') -Encoding utf8
    Write-Output ('PASS: ' + $workspace)
} finally {
    Pop-Location
}
