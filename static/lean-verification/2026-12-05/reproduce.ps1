[CmdletBinding()]
param([switch]$TestCacheFallback)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Toolchain = 'leanprover/lean4:v4.36.0'
$MathlibRevision = 'fc4f59e577feb1a4956671bc04ac18aaaf8cd842'
$BundleRoot = $PSScriptRoot
$LocalAppData = [Environment]::GetFolderPath('LocalApplicationData')
$Workspace = Join-Path $LocalAppData 'AsStatedLeanPublicCandidate-2026-12-05\workspace'
$BuildRoot = Join-Path (Split-Path -Parent $Workspace) 'build'
$Started = [DateTime]::UtcNow
$ResultsFile = Join-Path $Workspace 'PublicRunResults.json'
$Run = [ordered]@{
    status = 'running'
    started_utc = $Started.ToString('o')
    toolchain = $Toolchain
    mathlib_revision = $MathlibRevision
    source_hashes = @()
    pin_hashes = @()
    package_revisions = @()
    dependency_setup_required = $false
    checks = @()
    axiom_lines = @()
    error = $null
}

function Resolve-Tool([string]$Name, [string]$Fallback) {
    $found = Get-Command $Name -ErrorAction SilentlyContinue
    if ($found) { return $found.Source }
    if (Test-Path -LiteralPath $Fallback -PathType Leaf) { return (Resolve-Path -LiteralPath $Fallback).Path }
    throw "$Name is not available on PATH or at its elan fallback."
}

function Test-PinnedGitRevision([string]$GitExecutable, [string]$PackagePath, [string]$ExpectedRevision) {
    if (-not (Test-Path -LiteralPath $PackagePath -PathType Container)) { return $false }
    try {
        $rawHead = & $GitExecutable -C $PackagePath rev-parse HEAD 2>$null
        $gitExit = $LASTEXITCODE
    } catch {
        return $false
    }
    if ($gitExit -ne 0 -or $null -eq $rawHead) { return $false }
    $head = (@($rawHead) | ForEach-Object { $_.ToString() }) -join [Environment]::NewLine
    $head = $head.Trim()
    return ($head.Length -gt 0 -and $head -ceq $ExpectedRevision)
}

function Get-FileHashText([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Invoke-Checked([string]$Label, [string]$Executable, [string[]]$Arguments, [string]$ExpectedPattern = '') {
    $start = [DateTime]::UtcNow
    $output = @(& $Executable @Arguments 2>&1)
    $code = $LASTEXITCODE
    $finish = [DateTime]::UtcNow
    $axioms = @()
    for ($i = 0; $i -lt $output.Count; $i++) {
        $line = $output[$i].ToString()
        if ($line -match 'depends on axioms:') {
            $fullLine = $line
            while ($fullLine -notmatch '\]\s*$' -and $i + 1 -lt $output.Count) {
                $i++
                $fullLine += ' ' + $output[$i].ToString().Trim()
            }
            $axioms += $fullLine
            if ($fullLine -match 'depends on axioms:\s*\[([^\]]*)\]') {
                $used = @($Matches[1] -split ',\s*')
                $extra = @($used | Where-Object { $_ -notin @('propext', 'Classical.choice', 'Quot.sound') })
                if ($extra.Count -gt 0) { throw ('Unapproved axiom dependency in {0}: {1}' -f $Label, ($extra -join ', ')) }
            }
        }
    }
    $script:Run.axiom_lines += $axioms
    $script:Run.checks += [ordered]@{
        label = $Label
        command = $Arguments -join ' '
        exit_code = $code
        started_utc = $start.ToString('o')
        finished_utc = $finish.ToString('o')
        elapsed_seconds = [Math]::Round(($finish - $start).TotalSeconds, 3)
        axiom_lines = $axioms
        cache_summary = @($output | ForEach-Object { $_.ToString() } | Where-Object { $_ -match 'Downloaded|already cached|no files' })
    }
    $combinedOutput = (($output | ForEach-Object { $_.ToString() }) -join [Environment]::NewLine)
    $expectedOutputFailed = $ExpectedPattern -and $combinedOutput -notmatch $ExpectedPattern
    if ($expectedOutputFailed) {
        $script:Run.checks[-1].expected_pattern = $ExpectedPattern
        $script:Run.checks[-1].output_validation = 'failed'
    }
    if ($code -ne 0 -or $expectedOutputFailed) {
        $text = $combinedOutput
        $text = $text -replace [regex]::Escape($BundleRoot), '<bundle>'
        $text = $text -replace [regex]::Escape($Workspace), '<workspace>'
        if ($code -ne 0) { throw "$Label failed with exit code $code. $text" }
        throw "$Label did not report the pinned Lean version. $text"
    }
}

function Rewrite-WorkspacePins([string]$WavePath, [string]$WaveName, [string]$PackagesRelative, [string]$BuildRelative, [string]$ManifestSource) {
    $lakefilePath = Join-Path $WavePath 'lakefile.lean'
    $bundleLakefilePath = Join-Path (Join-Path $BundleRoot $WaveName) 'lakefile.lean'
    $lakefileText = Get-Content -LiteralPath $bundleLakefilePath -Raw
    $lakefileText = [regex]::Replace($lakefileText, 'packagesDir\s*:=\s*"[^"]+"', ('packagesDir := "' + $PackagesRelative + '"'))
    $lakefileText = [regex]::Replace($lakefileText, 'buildDir\s*:=\s*"[^"]+"', ('buildDir := "' + $BuildRelative + '"'))
    [IO.File]::WriteAllText($lakefilePath, $lakefileText, (New-Object System.Text.UTF8Encoding($false)))
    $manifest = Get-Content -LiteralPath $ManifestSource -Raw | ConvertFrom-Json
    $manifest.packagesDir = $PackagesRelative
    $manifestText = ConvertTo-Json -InputObject $manifest -Depth 20
    [IO.File]::WriteAllText((Join-Path $WavePath 'lake-manifest.json'), $manifestText + [Environment]::NewLine,
        (New-Object System.Text.UTF8Encoding($false)))
}

$exitCode = 0
if ($TestCacheFallback) {
    $GitForProbe = Resolve-Tool 'git.exe' (Join-Path $env:ProgramFiles 'Git\cmd\git.exe')
    $ProbeDirectory = Join-Path ([IO.Path]::GetTempPath()) ('as-stated-lean-cache-probe-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $ProbeDirectory | Out-Null
    try {
        if (Test-PinnedGitRevision $GitForProbe $ProbeDirectory ('0' * 40)) {
            throw 'An incomplete package fixture was incorrectly accepted as an exact shared-cache hit.'
        }
        Write-Output 'PASS: an incomplete package safely falls back from shared-cache probing.'
    } finally {
        Remove-Item -LiteralPath $ProbeDirectory -Recurse -Force
    }
    exit 0
}
try {
    $Lean = Resolve-Tool 'lean.exe' (Join-Path $env:USERPROFILE '.elan\bin\lean.exe')
    $Lake = Resolve-Tool 'lake.exe' (Join-Path $env:USERPROFILE '.elan\bin\lake.exe')
    $Git = Resolve-Tool 'git.exe' (Join-Path $env:ProgramFiles 'Git\cmd\git.exe')
    $BundleResults = Get-Content -LiteralPath (Join-Path $BundleRoot 'VerificationResults.json') -Raw | ConvertFrom-Json
    if ($BundleResults.status -ne 'passed') { throw 'Bundled machine result is not a successful run.' }
    $expectedPins = @{}
    foreach ($pin in $BundleResults.pin_hashes) { $expectedPins[$pin.path] = $pin.sha256 }
    foreach ($source in $BundleResults.source_hashes) { $expectedPins[$source.path] = $source.sha256 }
    foreach ($relative in $expectedPins.Keys) {
        $path = Join-Path $BundleRoot ($relative.Replace('/', '\'))
        if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-FileHashText $path) -ne $expectedPins[$relative]) {
            throw "Bundled source or pin hash mismatch: $relative"
        }
    }
    if ((Get-Content -LiteralPath (Join-Path $BundleRoot 'FirstWave\lean-toolchain') -Raw).Trim() -ne $Toolchain -or
        (Get-Content -LiteralPath (Join-Path $BundleRoot 'SecondWave\lean-toolchain') -Raw).Trim() -ne $Toolchain) {
        throw 'Bundled Lean toolchain does not match v4.36.0.'
    }

    $expectedManifest = Get-Content -LiteralPath (Join-Path $BundleRoot 'FirstWave\lake-manifest.json') -Raw | ConvertFrom-Json
    $sharedCache = Join-Path $LocalAppData 'LeanPilot\.lake\packages'
    $sharedIsExact = Test-Path -LiteralPath $sharedCache -PathType Container
    if ($sharedIsExact) {
        foreach ($package in $expectedManifest.packages) {
            $packagePath = Join-Path $sharedCache $package.name
            if (-not (Test-Path -LiteralPath $packagePath -PathType Container)) { $sharedIsExact = $false; break }
            if (-not (Test-PinnedGitRevision $Git $packagePath $package.rev)) { $sharedIsExact = $false; break }
        }
    }
    if ($sharedIsExact) {
        $PackageRoot = $sharedCache
        $PackagesRelative = '../../../LeanPilot/.lake/packages'
    } else {
        $PackageRoot = Join-Path (Split-Path -Parent $Workspace) '.lake\packages'
        $PackagesRelative = '../../.lake/packages'
    }
    $PackagesRelative = $PackagesRelative.Replace('\', '/')
    if (-not (Test-Path -LiteralPath $Workspace -PathType Container)) {
        New-Item -ItemType Directory -Path $Workspace -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $BundleRoot 'FirstWave') -Destination $Workspace -Recurse
        Copy-Item -LiteralPath (Join-Path $BundleRoot 'SecondWave') -Destination $Workspace -Recurse
    } else {
        foreach ($source in $BundleResults.source_hashes) {
            $path = Join-Path $Workspace ($source.path.Replace('/', '\'))
            if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-FileHashText $path) -ne $source.sha256) {
                throw 'An existing generated workspace has different Lean sources; it was left untouched.'
            }
        }
        foreach ($waveName in @('FirstWave', 'SecondWave')) {
            $pinnedToolchain = Join-Path $BundleRoot ($waveName + '\lean-toolchain')
            $workspaceToolchain = Join-Path $Workspace ($waveName + '\lean-toolchain')
            Copy-Item -LiteralPath $pinnedToolchain -Destination $workspaceToolchain -Force
        }
    }
    $waves = @(
        [ordered]@{ name = 'FirstWave'; directory = (Join-Path $Workspace 'FirstWave'); target = 'LeanVerification'; manifest = (Join-Path $BundleRoot 'FirstWave\lake-manifest.json'); build = '../../build/FirstWave' },
        [ordered]@{ name = 'SecondWave'; directory = (Join-Path $Workspace 'SecondWave'); target = 'SecondWave'; manifest = (Join-Path $BundleRoot 'SecondWave\lake-manifest.json'); build = '../../build/SecondWave' }
    )
    foreach ($wave in $waves) { Rewrite-WorkspacePins $wave.directory $wave.name $PackagesRelative $wave.build $wave.manifest }

    $allPackagesExist = Test-Path -LiteralPath $PackageRoot -PathType Container
    if ($allPackagesExist) {
        foreach ($package in $expectedManifest.packages) {
            if (-not (Test-Path -LiteralPath (Join-Path $PackageRoot $package.name) -PathType Container)) { $allPackagesExist = $false; break }
        }
    }
    if (-not $allPackagesExist) {
        $Run.dependency_setup_required = $true
        $oldCacheHook = $env:MATHLIB_NO_CACHE_ON_UPDATE
        $env:MATHLIB_NO_CACHE_ON_UPDATE = '1'
        Push-Location $waves[0].directory
        try { Invoke-Checked 'Pinned Lake dependency setup' $Lake @('update') } finally {
            Pop-Location
            if ($null -eq $oldCacheHook) { Remove-Item Env:\MATHLIB_NO_CACHE_ON_UPDATE -ErrorAction SilentlyContinue }
            else { $env:MATHLIB_NO_CACHE_ON_UPDATE = $oldCacheHook }
        }
    }

    foreach ($package in $expectedManifest.packages) {
        $packagePath = Join-Path $PackageRoot $package.name
        if (-not (Test-Path -LiteralPath $packagePath -PathType Container)) { throw "Pinned dependency is missing after setup: $($package.name)" }
        if (-not (Test-PinnedGitRevision $Git $packagePath $package.rev)) {
            & $Git -C $packagePath fetch --quiet origin $package.rev 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Cannot fetch required pinned dependency revision: $($package.name)" }
            & $Git -C $packagePath checkout --quiet --detach $package.rev 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Cannot select required pinned dependency revision: $($package.name)" }
            if (-not (Test-PinnedGitRevision $Git $packagePath $package.rev)) {
                throw "Dependency did not resolve to the required pinned revision: $($package.name)"
            }
        }
        $Run.package_revisions += [ordered]@{ name = $package.name; revision = $package.rev }
    }
    foreach ($wave in $waves) { Rewrite-WorkspacePins $wave.directory $wave.name $PackagesRelative $wave.build $wave.manifest }

    $leanFiles = @()
    $leanFiles += Get-ChildItem -LiteralPath $waves[0].directory -File -Filter '*.lean' | Where-Object { $_.Name -ne 'lakefile.lean' }
    $leanFiles += Get-ChildItem -LiteralPath $waves[1].directory -File -Filter '*.lean' | Where-Object { $_.Name -ne 'lakefile.lean' }
    $leanFiles += Get-ChildItem -LiteralPath (Join-Path $waves[1].directory 'SecondWave') -File -Filter '*.lean'
    $imports = @()
    foreach ($file in $leanFiles) {
        $text = Get-Content -LiteralPath $file.FullName -Raw
        if ($text -match '\b(sorry|admit)\b' -or $text -match '(?im)^\s*axiom\s+[A-Za-z_]') {
            throw ('Forbidden proof placeholder or custom axiom declaration in {0}' -f $file.Name)
        }
        foreach ($match in [regex]::Matches($text, '(?m)^\s*import\s+([A-Za-z0-9_.]+)')) {
            if ($match.Groups[1].Value.StartsWith('Mathlib.')) { $imports += $match.Groups[1].Value }
        }
    }
    foreach ($source in $BundleResults.source_hashes) { $Run.source_hashes += $source }
    foreach ($pin in $BundleResults.pin_hashes) { $Run.pin_hashes += $pin }
    $modules = @($imports | Sort-Object -Unique)
    Push-Location $waves[0].directory
    try { Invoke-Checked 'Targeted Mathlib cache' $Lake (@('exe', 'cache', 'get') + $modules) } finally { Pop-Location }

    foreach ($wave in $waves) {
        Push-Location $wave.directory
        try {
            Invoke-Checked ($wave.name + ' pinned Lean version') $Lake @('env', 'lean', '--version') 'Lean \(version 4\.36\.0,'
            Invoke-Checked ($wave.name + ' Lake build') $Lake @('build', $wave.target)
            foreach ($file in @($leanFiles | Where-Object { $_.FullName.StartsWith($wave.directory, [StringComparison]::OrdinalIgnoreCase) })) {
                $relative = $file.FullName.Substring($wave.directory.Length).TrimStart('\').Replace('\', '/')
                $options = @('-DwarningAsError=true')
                if ($wave.name -eq 'FirstWave' -and $relative -eq 'LeanVerification.lean') {
                    $options += @('-Dlinter.unusedVariables=false', '-Dlinter.style.haveILetI=false')
                }
                Invoke-Checked ($wave.name + ' strict ' + $relative) $Lake (@('env', 'lean') + $options + @($relative))
            }
        } finally { Pop-Location }
    }
    $Run.status = 'passed'
} catch {
    $exitCode = 1
    $Run.status = 'failed'
    $message = $_.Exception.Message
    $Run.error = $message -replace [regex]::Escape($BundleRoot), '<bundle>' -replace [regex]::Escape($Workspace), '<workspace>'
} finally {
    $Finished = [DateTime]::UtcNow
    $Run.finished_utc = $Finished.ToString('o')
    $Run.elapsed_seconds = [Math]::Round(($Finished - $Started).TotalSeconds, 3)
    if (-not (Test-Path -LiteralPath (Split-Path -Parent $ResultsFile) -PathType Container)) {
        New-Item -ItemType Directory -Path (Split-Path -Parent $ResultsFile) -Force | Out-Null
    }
    [IO.File]::WriteAllText($ResultsFile, (ConvertTo-Json -InputObject $Run -Depth 12) + [Environment]::NewLine,
        (New-Object System.Text.UTF8Encoding($false)))
    Write-Output ('Reproduction {0}; {1} checks; {2} seconds.' -f $Run.status, $Run.checks.Count, $Run.elapsed_seconds)
    Write-Output 'Results saved in the generated LocalAppData workspace.'
    if ($Run.error) { Write-Output $Run.error }
}
exit $exitCode
