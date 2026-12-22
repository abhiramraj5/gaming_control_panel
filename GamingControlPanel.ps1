#Requires -Version 5.1
<#
.SYNOPSIS
    Gaming Control Panel v1.1.1 — Mod-Style PowerShell/CMD Console Toolkit
    Idea by razzprime23 | Built with Antigravity | Zero Telemetry | MIT License
#>
[CmdletBinding()]
param(
    [string]$Mode = '',
    [switch]$NoPause
)

$ErrorActionPreference = 'Continue'
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptRoot

function Write-Banner {
    Write-Host ''
    Write-Host '  ====================================================================' -ForegroundColor DarkCyan
    Write-Host '    GAMING CONTROL PANEL v1.1.1  (Console / PowerShell Mod Toolkit)' -ForegroundColor Cyan
    Write-Host '    Idea: razzprime23  |  Built w/ Antigravity  |  Zero Telemetry' -ForegroundColor DarkGray
    Write-Host '  ====================================================================' -ForegroundColor DarkCyan
}
function Write-Ok([string]$m)   { Write-Host "  [OK]   $m" -ForegroundColor Green }
function Write-Info([string]$m) { Write-Host "  [INFO] $m" -ForegroundColor Cyan }
function Write-Warn([string]$m) { Write-Host "  [WARN] $m" -ForegroundColor Yellow }
function Write-Fix([string]$m)  { Write-Host "  [FIX]  $m" -ForegroundColor Magenta }
function Write-Tip([string]$m)  { Write-Host "  [TIP]  $m" -ForegroundColor Gray }

function Get-PythonExe {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    $py3 = Get-Command py -ErrorAction SilentlyContinue
    if ($py3) { return $py3.Source }
    return $null
}

$Python = Get-PythonExe
if (-not $Python) {
    Write-Warn 'Python 3.10+ not found on PATH.'
    Write-Fix  'Install cleanly via: winget install -e --id Python.Python.3.12'
    if (-not $NoPause) { Read-Host 'Press Enter to exit' | Out-Null }
    exit 1
}

function Invoke-CpJson([string[]]$ArgsList) {
    $raw = & $Python main.py --cli @ArgsList 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "Engine returned code $LASTEXITCODE"
        return $null
    }
    $text = ($raw | Out-String).Trim()
    if (-not $text) { return $null }
    try { return ($text | ConvertFrom-Json) } catch { return $text }
}

function Show-HardwareAudit {
    Write-Banner
    Write-Host '  --- LAPTOP HARDWARE, DISPLAY SYNC & WINDOWS HEALTH ---' -ForegroundColor White
    $hw = Invoke-CpJson @('--scan-hw', '--json')
    if (-not $hw -or $hw -is [string]) { Write-Warn 'Could not read hardware snapshot.'; return }
    $gpu = $hw.primary_gpu
    Write-Ok ("Laptop Tier : {0} | RAM: {1:N1} GB | Drive: {2}" -f $hw.laptop_tier, ($hw.ram_mb / 1024), $hw.storage_type)
    Write-Info ("OS          : {0}" -f $hw.os_name)
    Write-Info ("CPU         : {0} ({1}C/{2}T, Hybrid P+E={3}, P-Core Hex={4})" -f $hw.cpu_name, $hw.cpu_cores, $hw.cpu_threads, $hw.is_hybrid_cpu, $(if ($hw.pcore_affinity_hex) { $hw.pcore_affinity_hex } else { 'N/A' }))
    if ($gpu) {
        Write-Info ("Primary GPU : {0} ({1} MB VRAM, {2}) | Hybrid MUX={3}" -f $gpu.name, $gpu.vram_mb, $gpu.vendor, ($(if ($hw.gpus.Count -gt 1) { 'True' } else { 'False' })))
    }
    $vrrStr = if ($hw.edid_range_hz -and $hw.edid_range_hz.Count -eq 2) { "$($hw.edid_range_hz[0])-$($hw.edid_range_hz[1]) Hz" } else { 'Fixed / Unknown' }
    Write-Info ("Display     : {0}x{1} @ {2}Hz (Supported: {3} | EDID 0xFD: {4})" -f $hw.screen_width, $hw.screen_height, $hw.current_hz, ($hw.supported_hz -join ', '), $vrrStr)
    if ($hw.on_battery) {
        Write-Warn "Power       : ON BATTERY ($($hw.battery_percent)%) — plug in AC charger before gaming!"
    } else {
        Write-Ok   "Power       : AC Plugged In ($($hw.battery_percent)%)"
    }
    Write-Info ("Win Flags   : HDR={0} | WinVRR={1} | SwapEff={2} | MPO_Off={3} | TDR={4}s | GameDVR={5}" -f $hw.hdr_enabled, $hw.windows_vrr_enabled, $hw.swap_effect_upgrade_enabled, $hw.mpo_disabled, $hw.tdr_delay_sec, $hw.game_dvr_enabled)
    if ($hw.sync_advice) {
        Write-Host ''
        Write-Fix $hw.sync_advice.summary
    }
}

function Show-SteamScan {
    Write-Banner
    Write-Host '  --- INSTALLED STEAM GAMES & ENGINE CHECK ---' -ForegroundColor White
    $games = Invoke-CpJson @('--scan-steam', '--json')
    if (-not $games -or $games.Count -eq 0) { Write-Warn 'No Steam games detected.'; return }
    Write-Ok "Found $($games.Count) installed Steam title(s):"
    foreach ($g in $games) {
        $extra = @($g.storage_type)
        if ($g.has_pool_guard) { $extra += 'PoolGuard' }
        if ($g.extra_wrappers -and $g.extra_wrappers.Count -gt 0) { $extra += "$($g.extra_wrappers.Count) wrapper(s)" }
        if ($g.crash_files -and $g.crash_files.Count -gt 0) { $extra += "$($g.crash_files.Count) crash/dump(s)" }
        Write-Info ("[{0}] {1}  ->  {2}  [{3}]" -f $g.app_id, $g.name, $g.engine, ($extra -join ', '))
    }
}

function Show-GuidedPipeline {
    Write-Banner
    $game = Read-Host '  Game title [Control]'
    if (-not $game) { $game = 'Control' }
    $goal = Read-Host '  Simple goal (e.g. smooth 60 fps cool recording) [smooth 60 fps]'
    if (-not $goal) { $goal = 'smooth 60 fps' }
    $res = Invoke-CpJson @('--pipeline', '--game', $game, '--goal', $goal)
    if (-not $res -or $res -is [string]) { Write-Warn 'Pipeline failed to return structured output.'; return }
    $s1 = $res.stage_1_graphics_display_and_runtimes
    $s2 = $res.stage_2_ai_session_and_health
    Write-Host ''
    Write-Host '  [STAGE 1] GRAPHICS, DISPLAY SYNC & 2000-2026 RUNTIMES' -ForegroundColor Cyan
    Write-Ok   "Tier: $($s1.laptop_tier) | Runtimes: $($s1.runtimes_summary.installed_count) OK, $($s1.runtimes_summary.missing_count) missing"
    if ($s1.runtimes_summary.missing_count -gt 0) {
        Write-Fix ("Missing runtimes: " + ($s1.runtimes_summary.missing_ids -join ', '))
    }
    Write-Fix  $s1.sync_math
    if ($s1.graphics_plan.notes) {
        foreach ($n in ($s1.graphics_plan.notes | Select-Object -First 6)) { Write-Info $n }
    }
    if ($s1.graphics_plan.beginner_guide) {
        $bg = $s1.graphics_plan.beginner_guide
        Write-Host ''
        Write-Ok   ("KEEP HIGH : " + ($bg.keep -join ', '))
        Write-Warn ("TUNE FIRST: " + ($bg.tune_first -join ', '))
        Write-Fix  ("TURN OFF  : " + ($bg.turn_off -join ', '))
    }
    Write-Host ''
    Write-Host '  [STAGE 2] AI, SESSION RAM/VRAM & LAPTOP HEALTH' -ForegroundColor Cyan
    Write-Info "Pauseable services running: $($s2.boost_preview.pauseable_services.Count) | Heavy apps RAM: $($s2.boost_preview.heavy_apps_ram_mb) MB"
    Write-Ok   "Thermal: $($s2.health_baseline.thermal.grade) ($($s2.health_baseline.thermal.gpu_temp_c) C) | RAM Free: $($s2.health_baseline.memory.ram_free_mb) MB | SSD Free: $($s2.health_baseline.storage.free_gb) GB ($($s2.health_baseline.storage.free_pct)%)"
    Write-Host ''
    foreach ($step in $res.recommended_order) { Write-Tip $step }
}

function Show-UsageMode {
    Write-Banner
    $m = (Read-Host '  Pick mode: gaming / work / battery / recording [gaming]').Trim().ToLower()
    if (-not $m) { $m = 'gaming' }
    $p = Invoke-CpJson @('--usage', $m)
    if (-not $p -or $p -is [string]) { Write-Warn 'Invalid mode.'; return }
    Write-Ok $p.title
    Write-Host '  Windows Settings:' -ForegroundColor White
    $p.windows_settings.PSObject.Properties | ForEach-Object { Write-Info ("{0,-22}: {1}" -f $_.Name, $_.Value) }
    Write-Host '  Hygiene Tips:' -ForegroundColor White
    foreach ($h in $p.background_hygiene) { Write-Tip $h }
}

function Show-Runtimes {
    Write-Banner
    Write-Host '  --- 26-YEAR GAME RUNTIME & MISSING-DLL DOCTOR (2000-2026) ---' -ForegroundColor White
    $rep = Invoke-CpJson @('--scan-runtimes')
    if (-not $rep -or $rep -is [string]) { Write-Warn 'Scan failed.'; return }
    Write-Ok "Installed: $($rep.installed_count) | Missing: $($rep.missing_count)"
    if ($rep.missing_count -eq 0) {
        Write-Ok 'All tracked official runtimes (VC++, DirectX June 2010, XNA, OpenAL, PhysX, Vulkan, DX12) are present!'
    } else {
        foreach ($m in $rep.missing) {
            Write-Warn "MISSING [$($m.id)] $($m.label)"
            if ($m.winget_id) { Write-Fix "Official install: winget install -e --id $($m.winget_id)" }
        }
    }
    Write-Tip $rep.security_rule
}

function Show-BoostMenu {
    Write-Banner
    Write-Host '  --- GAMING SESSION RAM/VRAM BOOSTER (Reversible Journal) ---' -ForegroundColor White
    $sub = (Read-Host '  [S]can  /  [P]ause Safe Services  /  [R]estore After Game  [S]').Trim().ToLower()
    if ($sub -eq 'p') {
        $ok = Read-Host '  Pause allowlisted Tier-1 services now? (Needs Admin + Permission) [y/N]'
        if ($ok -match '^(y|yes)$') {
            $res = Invoke-CpJson @('--boost-start', '--confirm')
            if ($res.paused -and $res.paused.Count -gt 0) { Write-Ok ("Paused: " + ($res.paused -join ', ')) }
            else { Write-Warn ($res.reason) }
        }
    } elseif ($sub -eq 'r') {
        $res = Invoke-CpJson @('--boost-restore', '--confirm')
        if ($res.restored -and $res.restored.Count -gt 0) { Write-Ok ("Restored: " + ($res.restored -join ', ')) }
        else { Write-Info ($res.reason) }
    } else {
        $rep = Invoke-CpJson @('--boost-scan')
        Write-Info "Running as Admin: $($rep.is_admin)"
        Write-Info "Pauseable services running: $($rep.pauseable_running_services.Count)"
        foreach ($s in $rep.pauseable_running_services) { Write-Tip "[$($s.tier)] $($s.name) — $($s.benefit)" }
        if ($rep.heavy_background_apps.Count -eq 0) {
            Write-Ok 'No heavy background browsers/apps flagged (WebView2 runtime is safely protected).'
        } else {
            Write-Warn "Heavy background apps using ~$($rep.estimated_app_ram_mb) MB RAM:"
            foreach ($a in $rep.heavy_background_apps) { Write-Tip "$($a.label) ($($a.ram_mb) MB) — $($a.advice)" }
        }
    }
}

function Show-Bloatware {
    Write-Banner
    Write-Host '  --- BLOATWARE AWARENESS & SAFE REMOVAL ---' -ForegroundColor White
    $rep = Invoke-CpJson @('--bloat-scan')
    Write-Info "Detected optional consumer AppX packages: $($rep.detected_count)"
    foreach ($p in $rep.packages) {
        Write-Warn "$($p.package_name) ($($p.label)) — $($p.reason)"
    }
    Write-Tip $rep.safety_note
    $pkg = (Read-Host '  Exact package to permanently uninstall (Enter to skip)').Trim()
    if ($pkg) {
        $sure = Read-Host "  Permanently remove '$pkg'? (Requires permission enabled) [y/N]"
        if ($sure -match '^(y|yes)$') {
            $r = Invoke-CpJson @('--remove-bloat', $pkg, '--confirm')
            if ($r.removed) { Write-Ok "Removed $pkg" } else { Write-Warn $r.reason }
        }
    }
}

function Show-Diagnose {
    Write-Banner
    $q = Read-Host '  Describe problem (e.g. black screen HDR tearing 144hz stutter crash)'
    if (-not $q) { return }
    $d = Invoke-CpJson @('--diagnose', $q)
    if (-not $d -or $d -is [string]) { Write-Warn 'Diagnosis unavailable.'; return }
    foreach ($m in $d.matches) {
        Write-Host ''
        Write-Fix "$($m.title)  [$($m.category)]"
        foreach ($c in $m.root_causes) { Write-Warn "Cause: $c" }
        foreach ($f in $m.fixes)       { Write-Ok   "Fix  : $f" }
    }
    if ($d.contextual_notes) {
        Write-Host ''
        foreach ($n in $d.contextual_notes) { Write-Tip $n }
    }
}

function Show-AskAI {
    Write-Banner
    $q = Read-Host '  Ask anything (graphics, crashes, tearing, stutter, work/gaming mode)'
    if (-not $q) { return }
    Write-Info 'Querying local knowledge & optional Ollama (auto-unloads VRAM keep_alive=0)...'
    $a = Invoke-CpJson @('--ask', $q)
    if (-not $a -or $a -is [string]) { Write-Warn 'No response.'; return }
    if ($a.ai_used) {
        Write-Ok "Local AI ($($a.model)) answered & unloaded VRAM:"
    } else {
        Write-Tip "$($a.reason)"
    }
    Write-Host ''
    Write-Host $a.answer -ForegroundColor White
    if ($a.sources) { Write-Host ''; Write-Tip ("Sources: " + ($a.sources -join ' | ')) }
}

function Show-HealthReport {
    Write-Banner
    $g = Read-Host '  Game just played [Control]'
    if (-not $g) { $g = 'Control' }
    $r = Invoke-CpJson @('--post-game-report', '--game', $g)
    if (-not $r -or $r -is [string]) { Write-Warn 'Report failed.'; return }
    Write-Ok   "Thermal : $($r.thermal_health.grade) ($($r.thermal_health.gpu_temp_c) C) — $($r.thermal_health.advice)"
    Write-Info "Memory  : RAM free $($r.memory_health.ram_free_mb) MB / $($r.memory_health.ram_total_gb) GB | VRAM $($r.memory_health.vram_used_mb)/$($r.memory_health.vram_total_mb) MB"
    Write-Info "Storage : $($r.storage_health.drive) $($r.storage_health.free_gb) GB free ($($r.storage_health.free_pct)%)"
    Write-Info "Power   : On Battery=$($r.power_health.on_battery) ($($r.power_health.battery_percent)%)"
    foreach ($act in $r.next_actions) { Write-Fix $act }
}

function Show-VendorsAndMcp {
    Write-Banner
    $v = Invoke-CpJson @('--vendors')
    Write-Ok "Primary GPU Vendor: $($v.primary_vendor)"
    Write-Info "Installed: NVIDIA App=$($v.installed_software.nvidia_app) | AMD Adrenalin=$($v.installed_software.amd_adrenalin) | Intel Graphics=$($v.installed_software.intel_graphics)"
    $mcp = Invoke-CpJson @('--mcp-status')
    if ($mcp.available) {
        $drvVer = if ($mcp.driver_status.data.installedDriver.version) { $mcp.driver_status.data.installedDriver.version } else { 'Active' }
        Write-Ok "NVIDIA App MCP LIVE ($($mcp.url)) — Driver $drvVer"
    } else {
        Write-Tip "MCP: $($mcp.reason)"
    }
}

if ($Mode -eq 'Audit') {
    Show-HardwareAudit
    exit 0
}

while ($true) {
    Write-Banner
    Write-Host '  [1]  Full Laptop, Refresh-Sync & Windows Health Check' -ForegroundColor White
    Write-Host '  [2]  Scan Installed Steam Games & Engine Check' -ForegroundColor White
    Write-Host '  [3]  Guided 2-Stage Optimizer (Graphics First -> AI & Health)' -ForegroundColor Cyan
    Write-Host '  [4]  Dual-Mode Guide (Gaming / Daily Work / Battery / Recording)' -ForegroundColor White
    Write-Host '  [5]  26-Year Runtime & Missing-DLL Doctor (2000-2026)' -ForegroundColor White
    Write-Host '  [6]  Gaming Session RAM/VRAM Booster (Pause & Restore After Game)' -ForegroundColor White
    Write-Host '  [7]  Bloatware Scanner & Safe User-Permissioned Removal' -ForegroundColor White
    Write-Host '  [8]  Troubleshooter (Crashes, Black Screen, Tearing, Stutter, Sync)' -ForegroundColor White
    Write-Host '  [9]  Ask Offline AI Doctor (SQLite FTS5 RAG + Ollama keep_alive=0)' -ForegroundColor Cyan
    Write-Host '  [10] Post-Gaming Laptop Health Review' -ForegroundColor White
    Write-Host '  [11] GPU Vendor Panel & Opt-In NVIDIA App MCP Status' -ForegroundColor White
    Write-Host '  [12] Rebuild Local FTS5 Knowledge Base / Learn Game From PCGW' -ForegroundColor White
    Write-Host '  [13] Export Zero-PII AI Prompt (Paste Into Any Trusted AI)' -ForegroundColor White
    Write-Host '  [14] Configure My Permissions & Custom MCP URL (DPAPI Vault)' -ForegroundColor White
    Write-Host '  [15] Run 1-Click Setup Wizard (Ollama + Best Model Picker)' -ForegroundColor White
    Write-Host '  [P]  Open Direct PowerShell / CMD Shell Inside Toolkit Folder' -ForegroundColor DarkGray
    Write-Host '  [0]  Exit' -ForegroundColor DarkGray
    Write-Host ''
    $ch = (Read-Host '  Select option').Trim().ToUpper()

    switch ($ch) {
        '0'  { Write-Ok 'Stay cool, smooth frames! Goodbye.'; exit 0 }
        '1'  { Show-HardwareAudit }
        '2'  { Show-SteamScan }
        '3'  { Show-GuidedPipeline }
        '4'  { Show-UsageMode }
        '5'  { Show-Runtimes }
        '6'  { Show-BoostMenu }
        '7'  { Show-Bloatware }
        '8'  { Show-Diagnose }
        '9'  { Show-AskAI }
        '10' { Show-HealthReport }
        '11' { Show-VendorsAndMcp }
        '12' {
            $t = (Read-Host '  Optional game title to learn from PCGamingWiki (Enter to just rebuild KB)').Trim()
            if ($t) { & $Python main.py --cli --learn $t --confirm } else { & $Python main.py --cli --kb-rebuild }
        }
        '13' {
            $g = (Read-Host '  Game title [Control]').Trim(); if (-not $g) { $g = 'Control' }
            $goal = (Read-Host '  Goal [smooth 60 fps]').Trim(); if (-not $goal) { $goal = 'smooth 60 fps' }
            & $Python main.py --cli --export-prompt --game $g --goal $goal
        }
        '14' { & $Python main.py --cli --permissions }
        '15' { & $Python setup_wizard.py }
        'P'  {
            Write-Tip "Type 'exit' to return to Gaming Control Panel."
            powershell -NoExit -NoProfile -Command "Set-Location '$ScriptRoot'; Write-Host 'Gaming Control Panel shell ready (e.g. python main.py --cli --help)' -ForegroundColor Cyan"
        }
        default { Write-Warn 'Invalid choice — pick 0-15 or P.' }
    }
    if (-not $NoPause) {
        Write-Host ''
        Read-Host '  Press Enter to return to menu' | Out-Null
    }
}
