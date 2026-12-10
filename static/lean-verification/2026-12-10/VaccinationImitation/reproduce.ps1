param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$toolchain = 'leanprover/lean4:v4.36.0'
$revision = 'fc4f59e577feb1a4956671bc04ac18aaaf8cd842'
$sourceRoot = $PSScriptRoot
$localData = [Environment]::GetFolderPath('LocalApplicationData')
$warmRoot = Join-Path $localData 'LeanPilot'
$manifest = Get-Content -LiteralPath (Join-Path $sourceRoot 'lake-manifest.json') -Raw | ConvertFrom-Json
$priorFile = Join-Path $sourceRoot 'VerificationResults.json'
$lakeExe = (Get-Command lake.exe -ErrorAction Stop).Source
$gitExe = (Get-Command git.exe -ErrorAction Stop).Source
function Digest([string]$path) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() }
function PinnedPackages([string]$root) {
    foreach ($p in $manifest.packages) {
        $path = Join-Path $root ('.lake/packages/' + $p.name)
        if (!(Test-Path -LiteralPath (Join-Path $path '.git'))) { return $false }
        $head = & $gitExe -C $path rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $head -cne $p.rev) { return $false }
        $changed = & $gitExe -C $path status --porcelain --untracked-files=no
        if ($LASTEXITCODE -ne 0 -or $changed) { return $false }
    }
    return $true
}
$reuse = PinnedPackages $warmRoot
if ($reuse) { $parent = $warmRoot } else { $parent = Join-Path $localData 'AsStatedLeanReproduction-2026-12-08' }
$workspace = Join-Path $parent ('Reproduction-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path (Join-Path $workspace 'Campaign') -Force | Out-Null
$started = [Diagnostics.Stopwatch]::StartNew()
$pinPaths = @('lean-toolchain','lakefile.lean','lake-manifest.json')
$modules = @(Get-ChildItem -LiteralPath (Join-Path $sourceRoot 'Campaign') -Filter '*.lean' | Sort-Object Name | ForEach-Object { 'Campaign/' + $_.Name }) + @('Campaign.lean')
$run = [ordered]@{
    status = 'running'; toolchain = $toolchain; mathlib_tag = 'v4.36.0'; mathlib_revision = $revision
    started_utc = [DateTime]::UtcNow.ToString('o'); source_hashes = @(); pin_hashes = @()
    package_revisions_before = @(); package_revisions_after = @(); reused_pinned_cache = $reuse; checks = @(); axiom_lines = @()
}
foreach ($rel in ($pinPaths + $modules)) {
    $path = Join-Path $sourceRoot $rel
    $item = [ordered]@{path = $rel; sha256 = (Digest $path)}
    if ($rel -in $pinPaths) { $run.pin_hashes += $item } else { $run.source_hashes += $item }
    Copy-Item -LiteralPath $path -Destination (Join-Path $workspace $rel)
}
if (Test-Path -LiteralPath $priorFile) {
    $prior = Get-Content $priorFile -Raw | ConvertFrom-Json
    foreach ($key in @('pin_hashes','source_hashes')) {
        $actual = @($run[$key] | ForEach-Object { $_.path + ' ' + $_.sha256 } | Sort-Object)
        $expected = @($prior.$key | ForEach-Object { $_.path + ' ' + $_.sha256 } | Sort-Object)
        if (Compare-Object $actual $expected) { throw "Hash inventory mismatch for $key." }
    }
}
$declarations = @()
foreach ($rel in $modules) {
    $source = Get-Content -LiteralPath (Join-Path $workspace $rel) -Raw -Encoding UTF8
    if ($source -match '\b(sorry|admit|sorryAx|native_decide|unsafe|axiom|implemented_by|run_tac|trustCompiler|ofReduceBool|ofReduceNat|debug\.skipKernelTC)\b') { throw "Prohibited proof mechanism in $rel." }
    $decl = @([regex]::Matches($source,'(?m)^#print axioms ([\w.]+)') | ForEach-Object { $_.Groups[1].Value })
    $declarations += $decl
    if ([regex]::Matches($source,'(?m)^(theorem|lemma) ').Count -ne $decl.Count) { throw "Missing declaration dependency audit in $rel." }
}
function Invoke-Checked([string[]]$arguments) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $previousErrorAction = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = @(& $lakeExe @arguments 2>&1 | ForEach-Object { $_.ToString() }) -join [char]10
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorAction
    }
    $run.checks += [ordered]@{command = 'lake ' + ($arguments -join ' '); exit_code = $code
        elapsed_seconds = [Math]::Round($timer.Elapsed.TotalSeconds,3); output = $output}
    if ($code -ne 0) { throw ('Lake command failed: ' + ($arguments -join ' ') + [char]10 + $output) }
    return $output
}
$exitCode = 0
Push-Location -LiteralPath $workspace
try {
    if ((Get-Content -LiteralPath 'lean-toolchain' -Raw).Trim() -cne $toolchain) { throw 'Unexpected toolchain pin.' }
    $run.lean_version = Invoke-Checked @('env','lean','--version')
    $run.lake_version = Invoke-Checked @('--version')
    if ($run.lean_version -notmatch '^Lean \(version 4\.36\.0,' -or $run.lake_version -notmatch '^Lake version 5\.0\.0') { throw 'Unexpected executable version.' }
    if (!(PinnedPackages $parent)) { throw 'Lake did not materialize the exact manifest revisions.' }
    $run.package_revisions_before = @($manifest.packages | ForEach-Object { @{name = $_.name; revision = $_.rev} })
    if (($manifest.packages | Where-Object name -eq 'mathlib').rev -cne $revision) { throw 'Unexpected Mathlib pin.' }
    $imports = @($modules | ForEach-Object {
        Select-String -LiteralPath $_ '^import (Mathlib\S+)' -Encoding UTF8 |
            ForEach-Object { $_.Matches[0].Groups[1].Value }
    } | Sort-Object -Unique)
    $mathlibBuild = Join-Path $parent '.lake/packages/mathlib/.lake/build/lib/lean'
    $missingImports = @($imports | Where-Object {
        !(Test-Path -LiteralPath (Join-Path $mathlibBuild ($_.Replace('.', '/') + '.olean')))
    })
    if ($missingImports.Count) {
        $null = Invoke-Checked (@('exe','cache','get') + $missingImports)
    }
    $null = Invoke-Checked @('build')
    $reported = @()
    foreach ($rel in $modules) {
        $log = Invoke-Checked @('env','lean','-DwarningAsError=true',$rel)
        foreach ($entry in [regex]::Matches($log,"'([\w.]+)' (?:depends on axioms:\s*\[([^\]]*)\]|does not depend on any axioms)")) {
            $reported += $entry.Groups[1].Value
            $dependencies = @($entry.Groups[2].Value -split ',\s*' | Where-Object { $_ })
            if (@($dependencies | Where-Object { $_ -notin @('propext','Classical.choice','Quot.sound') }).Count) { throw "Unapproved axiom in $rel." }
            $run.axiom_lines += ($entry.Value -replace '\s+',' ')
        }
    }
    if (Compare-Object ($reported | Sort-Object) ($declarations | Sort-Object)) { throw 'The dependency report differs from the declaration inventory.' }
    if (!(PinnedPackages $parent)) { throw 'Dependency revision changed during verification.' }
    $run.package_revisions_after = $run.package_revisions_before
    $run.status = 'passed'
} catch {
    $run.status = 'failed'
    $run.error = $_.Exception.Message
    $exitCode = 1
} finally {
    Pop-Location
    $run.elapsed_seconds = [Math]::Round($started.Elapsed.TotalSeconds,3)
    $run.finished_utc = [DateTime]::UtcNow.ToString('o')
    $out = Join-Path $workspace 'VerificationResults.json'
    [IO.File]::WriteAllText($out, (($run | ConvertTo-Json -Depth 12) + [Environment]::NewLine), [Text.UTF8Encoding]::new($false))
    Write-Output $run.status
    Write-Output $out
}
exit $exitCode


