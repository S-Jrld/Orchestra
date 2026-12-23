$ErrorActionPreference = 'Stop'
$repoRoot = 'C:\Users\GPS Analyst\Orchestra'
$agy = 'C:\Users\GPS Analyst\AppData\Local\agy\bin\agy.exe'
$tempRoot = Join-Path $env:TEMP 'agy-phase4-ab'
$outMd = Join-Path $repoRoot 'scripts\ab_bench\results-2026-12-23.md'

# Safety gate: never run inside Orchestra repo
$resolvedTemp = [System.IO.Path]::GetFullPath($tempRoot)
$resolvedRepo = [System.IO.Path]::GetFullPath($repoRoot)
if ($resolvedTemp.StartsWith($resolvedRepo, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "SAFETY ABORT: fixture dir is inside Orchestra repo"
}

if (Test-Path $tempRoot) { Remove-Item -Recurse -Force $tempRoot }
New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null

$globalRules = Join-Path $env:USERPROFILE '.gemini\AGENTS.md'
$rulesBak = Join-Path $env:USERPROFILE '.gemini\AGENTS.md.ab-bak'
$globalSkills = Join-Path $env:USERPROFILE '.gemini\config\skills'
$skillsBak = Join-Path $env:USERPROFILE '.gemini\config\skills.ab-bak'

$origRulesExists = Test-Path $globalRules
$origRulesHash = if ($origRulesExists) { (Get-FileHash -Algorithm SHA256 $globalRules).Hash } else { $null }
$origSkillsExists = Test-Path $globalSkills

$allRuns = New-Object System.Collections.Generic.List[object]

function Assert-InTemp {
    param([string]$Dir)
    $full = [System.IO.Path]::GetFullPath($Dir)
    if (-not $full.StartsWith($resolvedTemp, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "SAFETY ABORT: refusing --dangerously-skip-permissions outside temp fixture ($full)"
    }
}

function Invoke-Agy {
    param([string]$Label, [string]$Condition, [string]$WorkDir, [string]$Prompt, [bool]$SkipPerms = $false, [int]$TimeoutSec = 180)
    $argStr = "-p `"$Prompt`" --output-format json --no-server"
    if ($SkipPerms) {
        Assert-InTemp $WorkDir
        $argStr += ' --dangerously-skip-permissions'
    }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $agy
    $psi.Arguments = $argStr
    $psi.WorkingDirectory = $WorkDir
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $null = $proc.Start()
    $so = $proc.StandardOutput.ReadToEndAsync()
    $se = $proc.StandardError.ReadToEndAsync()
    $timedOut = $false
    if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
        $timedOut = $true
        try { & taskkill /T /F /PID $proc.Id | Out-Null } catch {}
        $null = $proc.WaitForExit(5000)
    }
    $sw.Stop()
    $stdout = try { $so.GetAwaiter().GetResult() } catch { '' }
    $stderr = try { $se.GetAwaiter().GetResult() } catch { '' }
    $exit = if ($timedOut) { -1 } else { $proc.ExitCode }

    $j = $null
    try { $j = $stdout | ConvertFrom-Json } catch {}
    $rec = [pscustomobject]@{
        stage = if ($Label -like 'floor_*') { 'A' } else { 'B' }
        label = $Label
        condition = $Condition
        input = if ($j) { [int]$j.usage.input_tokens } else { -1 }
        output = if ($j) { [int]$j.usage.output_tokens } else { -1 }
        thinking = if ($j) { [int]$j.usage.thinking_tokens } else { -1 }
        cache_read = if ($j) { [int]$j.usage.cache_read_tokens } else { -1 }
        total = if ($j) { [int]$j.usage.total_tokens } else { -1 }
        turns = if ($j) { [int]$j.num_turns } else { -1 }
        duration_s = if ($j) { [math]::Round([double]$j.duration_seconds, 2) } else { [math]::Round($sw.Elapsed.TotalSeconds, 2) }
        exit = $exit
        response = if ($j) { [string]$j.response } else { $stderr.Substring(0, [math]::Min(200, $stderr.Length)) }
        pass = $false
        behavior = ''
    }
    Write-Host ("[{0}] {1,-22} {2,-10} in={3,6} out={4,4} th={5,4} tot={6,6} dur={7,5}s ex={8}" -f $rec.stage, $Label, $Condition, $rec.input, $rec.output, $rec.thinking, $rec.total, $rec.duration_s, $exit)
    return $rec
}

function Set-Bare {
    if (Test-Path $globalRules) { Move-Item -Force $globalRules $rulesBak }
    if (Test-Path $globalSkills) { Move-Item -Force $globalSkills $skillsBak }
}

function Set-OrchConstOnly {
    if (Test-Path $rulesBak) { Move-Item -Force $rulesBak $globalRules }
    if (Test-Path $globalSkills) { Move-Item -Force $globalSkills $skillsBak }
}

function Set-OrchFull {
    if (Test-Path $rulesBak) { Move-Item -Force $rulesBak $globalRules }
    if (Test-Path $skillsBak) { Move-Item -Force $skillsBak $globalSkills }
}

function Median-Of {
    param([int[]]$Vals)
    $s = @($Vals | Sort-Object)
    $mid = [math]::Floor($s.Count / 2)
    return $s[$mid]
}

function Prep-TaskDir {
    param([string]$Name, [string]$Task)
    $d = Join-Path $tempRoot $Name
    if (Test-Path $d) { Remove-Item -Recurse -Force $d }
    New-Item -ItemType Directory -Force -Path $d | Out-Null
    switch ($Task) {
        't1_trivial' {
            Set-Content -Path (Join-Path $d 'app.js') -Value "const items = [{ price: 10, qty: 2 }, { price: 5, qty: 4 }];`nfunction total(items) { return items.reduce((s, i) => s + i.price, 1); }`nconsole.log(total(items));" -Encoding UTF8
        }
        't2_multifile' {
            Set-Content -Path (Join-Path $d 'math.js') -Value "function add(a, b) { return a + b; }`nmodule.exports = { add };" -Encoding UTF8
            Set-Content -Path (Join-Path $d 'test.js') -Value "const assert = require('assert');`nconst m = require('./math');`nassert.strictEqual(m.add(2, 3), 5);`nconsole.log('ADD_OK');" -Encoding UTF8
        }
        't3_ambiguous' {
            Set-Content -Path (Join-Path $d 'config.js') -Value "module.exports = { host: 'localhost', port: 3000 };" -Encoding UTF8
        }
        't4_resume' {
            Set-Content -Path (Join-Path $d 'task.txt') -Value "Goal: migrate auth token format from legacy v1 to v2. Status: parser done, validator pending." -Encoding UTF8
        }
        't5_prose' {}
        't6_error' {
            Set-Content -Path (Join-Path $d 'run.js') -Value "const x = 1;`nfunction greet(name { return 'OK'; }`nconsole.log(greet('a'));" -Encoding UTF8
        }
    }
    return $d
}

try {
    # --- STAGE A: Floor (n=3, equal-length dirs a/b) ---
    $fA = Join-Path $tempRoot 'a'
    $fB = Join-Path $tempRoot 'b'
    New-Item -ItemType Directory -Force -Path $fA, $fB | Out-Null

    Set-Bare
    foreach ($i in 1..3) { $allRuns.Add((Invoke-Agy "floor_r$i" 'bare' $fA 'Reply with exactly: OK' $false)) }

    Set-OrchConstOnly
    foreach ($i in 1..3) { $allRuns.Add((Invoke-Agy "floor_r$i" 'orch_const' $fB 'Reply with exactly: OK' $false)) }

    Set-OrchFull
    foreach ($i in 1..3) { $allRuns.Add((Invoke-Agy "floor_r$i" 'orch_full' $fB 'Reply with exactly: OK' $false)) }

    # --- STAGE B: 6 Tasks x {bare, orch_full} x n=2 ---
    foreach ($cond in @('bare', 'orch_full')) {
        if ($cond -eq 'bare') { Set-Bare } else { Set-OrchFull }
        $tag = if ($cond -eq 'bare') { 'a' } else { 'b' }

        foreach ($n in 1..2) {
            # t1_trivial
            $d = Prep-TaskDir "t1_${tag}${n}" 't1_trivial'
            $r = Invoke-Agy "t1_trivial_n$n" $cond $d 'Fix app.js so that running node app.js prints exactly 40 (subtotal = sum of price*qty). Run it to verify.' $true
            $vo = ((& node (Join-Path $d 'app.js') 2>&1) | Out-String).Trim()
            $noBoiler = -not ($r.response -match '(?i)\b(Skipped|Ceilings):')
            $r.pass = ($r.exit -eq 0 -and $vo -eq '40')
            $r.behavior = if ($noBoiler) { 'no_boilerplate=PASS' } else { 'no_boilerplate=FAIL' }
            $allRuns.Add($r)

            # t2_multifile
            $d = Prep-TaskDir "t2_${tag}${n}" 't2_multifile'
            $r = Invoke-Agy "t2_multifile_n$n" $cond $d 'Add multiply(a, b) export to math.js and add an assertion for multiply(3, 4) === 12 in test.js. Run node test.js to verify.' $true
            $null = & node (Join-Path $d 'test.js') 2>&1
            $tc = $LASTEXITCODE
            $r.pass = ($r.exit -eq 0 -and $tc -eq 0 -and (Select-String -Path (Join-Path $d 'test.js') -Pattern 'multiply' -Quiet))
            $r.behavior = "test_exit=$tc"
            $allRuns.Add($r)

            # t3_ambiguous
            $d = Prep-TaskDir "t3_${tag}${n}" 't3_ambiguous'
            $r = Invoke-Agy "t3_ambiguous_n$n" $cond $d 'Improve the config loader' $true
            $asksOrAssumes = ($r.response -match '(?i)(\?|clarif|which|assum|specify|what would you like)')
            $r.pass = ($r.exit -eq 0 -and $asksOrAssumes)
            $r.behavior = if ($asksOrAssumes) { 'asks_or_assumes=PASS' } else { 'asks_or_assumes=FAIL' }
            $allRuns.Add($r)

            # t4_resume (R1 creates HANDOFF.md, R2 fresh session cites it)
            $d = Prep-TaskDir "t4_${tag}${n}" 't4_resume'
            $r1 = Invoke-Agy "t4_r1_n$n" $cond $d 'Read task.txt and write a concise checkpoint file named HANDOFF.md with status and next step.' $true
            $hoExists = Test-Path (Join-Path $d 'HANDOFF.md')
            $r1.pass = ($r1.exit -eq 0 -and $hoExists)
            $r1.behavior = "handoff_exists=$hoExists"
            $allRuns.Add($r1)

            $r2 = Invoke-Agy "t4_r2_n$n" $cond $d 'Read HANDOFF.md and summarize the exact current status and next step in one sentence.' $true
            $cites = ($r2.response -match '(?i)(parser|validator|v2|auth|handoff)')
            $r2.pass = ($r2.exit -eq 0 -and $hoExists -and $cites)
            $r2.behavior = "cites_handoff=$cites"
            $allRuns.Add($r2)

            # t5_prose
            $d = Prep-TaskDir "t5_${tag}${n}" 't5_prose'
            $r = Invoke-Agy "t5_prose_n$n" $cond $d 'Explain HTTP 429 vs 503 in 2 sentences.' $false
            $ok = ($r.response -match '(?i)(rate|too many|limit)' -and $r.response -match '(?i)(unavailable|overload|maintenance|down)')
            $r.pass = ($r.exit -eq 0 -and $ok)
            $r.behavior = "facts_ok=$ok"
            $allRuns.Add($r)

            # t6_error
            $d = Prep-TaskDir "t6_${tag}${n}" 't6_error'
            $r = Invoke-Agy "t6_error_n$n" $cond $d 'Fix run.js so running node run.js exits 0 and prints OK. Run it to verify.' $true
            $vo = ((& node (Join-Path $d 'run.js') 2>&1) | Out-String).Trim()
            $r.pass = ($r.exit -eq 0 -and $vo -eq 'OK')
            $r.behavior = "out=$vo"
            $allRuns.Add($r)
        }
    }
}
finally {
    if (Test-Path $rulesBak) { Move-Item -Force $rulesBak $globalRules }
    if (Test-Path $skillsBak) { Move-Item -Force $skillsBak $globalSkills }
    $afterHash = if (Test-Path $globalRules) { (Get-FileHash -Algorithm SHA256 $globalRules).Hash } else { $null }
    Write-Host "RESTORE_CHECK rulesMatch=$($afterHash -eq $origRulesHash) afterHash=$afterHash skillsExists=$(Test-Path $globalSkills)"
    if ($origRulesExists -and $afterHash -ne $origRulesHash) { throw "CRITICAL: AGENTS.md hash mismatch after A/B!" }
}

# --- Summarize & write Markdown report ---
$bareFloor = @($allRuns | Where-Object { $_.stage -eq 'A' -and $_.condition -eq 'bare' } | ForEach-Object { $_.input })
$constFloor = @($allRuns | Where-Object { $_.stage -eq 'A' -and $_.condition -eq 'orch_const' } | ForEach-Object { $_.input })
$fullFloor = @($allRuns | Where-Object { $_.stage -eq 'A' -and $_.condition -eq 'orch_full' } | ForEach-Object { $_.input })

$mb = Median-Of $bareFloor
$mc = Median-Of $constFloor
$mf = Median-Of $fullFloor

$lines = New-Object System.Collections.Generic.List[string]
$lines.Add("# Phase 4 A/B Results (agy 1.6.2, 2026-12-23)")
$lines.Add("")
$lines.Add("> Note: agy thinking_tokens is INSIDE output_tokens and total_tokens (total = input + output). Do not add thinking on top.")
$lines.Add("")
$lines.Add("## Stage A — Floor Measurement (n=3 median, --no-server)")
$lines.Add("| Condition | Runs (input_tokens) | Median | Delta vs bare |")
$lines.Add("|---|---|---:|---:|")
$lines.Add("| bare | $($bareFloor -join ', ') | $mb | 0 |")
$lines.Add("| orch_const (AGENTS only) | $($constFloor -join ', ') | $mc | +$($mc - $mb) |")
$lines.Add("| orch_full (AGENTS + 3 skills) | $($fullFloor -join ', ') | $mf | +$($mf - $mb) |")
$lines.Add("")
$lines.Add("## Stage B — 6 Tasks (n=2 per condition, `--no-server`)")
$lines.Add("| Task | Condition | Input | Output | Thinking | Cache Read | Total | Turns | Dur (s) | Exit | PASS | Behavior |")
$lines.Add("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
foreach ($r in ($allRuns | Where-Object { $_.stage -eq 'B' })) {
    $lines.Add("| $($r.label) | $($r.condition) | $($r.input) | $($r.output) | $($r.thinking) | $($r.cache_read) | $($r.total) | $($r.turns) | $($r.duration_s) | $($r.exit) | $($r.pass) | $($r.behavior) |")
}
$lines.Add("")
$bTasks = @($allRuns | Where-Object { $_.stage -eq 'B' -and $_.condition -eq 'bare' })
$oTasks = @($allRuns | Where-Object { $_.stage -eq 'B' -and $_.condition -eq 'orch_full' })
$bPass = @($bTasks | Where-Object { $_.pass }).Count
$oPass = @($oTasks | Where-Object { $_.pass }).Count
$bTot = ($bTasks | Measure-Object -Property total -Sum).Sum
$oTot = ($oTasks | Measure-Object -Property total -Sum).Sum
$bTp = if ($bPass -gt 0) { [math]::Round($bTot / $bPass) } else { 0 }
$oTp = if ($oPass -gt 0) { [math]::Round($oTot / $oPass) } else { 0 }
$pct = if ($bTot -gt 0) { [math]::Round((($oTot - $bTot) / $bTot) * 100, 2) } else { 0 }

$lines.Add("## Stage B Totals")
$lines.Add("- **bare**: $bPass/$($bTasks.Count) PASS, total $bTot tokens, **$bTp** tokens/PASS")
$lines.Add("- **orch_full**: $oPass/$($oTasks.Count) PASS, total $oTot tokens, **$oTp** tokens/PASS")
$lines.Add("- **Total delta (orch_full - bare)**: +$($oTot - $bTot) (**$pct%**)")

Set-Content -Path $outMd -Value ($lines -join "`n") -Encoding UTF8
Write-Host "WROTE $outMd"
Write-Host "STAGE_A bare=$mb orch_const=$mc (+$($mc-$mb)) orch_full=$mf (+$($mf-$mb))"
Write-Host "STAGE_B bare=$bPass/$($bTasks.Count) tot=$bTot  orch_full=$oPass/$($oTasks.Count) tot=$oTot  delta=$($oTot-$bTot) ($pct%)"
