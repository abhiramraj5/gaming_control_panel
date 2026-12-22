<#
.SYNOPSIS
    Universal Game Graphic Optimizer v2.0.0 — Pure Graphics & 2000-2026 Runtime Doctor (PowerShell / CMD).
.DESCRIPTION
    Author: razzprime23
    Pure graphics settings, GPU driver pacing (NVIDIA NVAPI DRS opt-in w/ backup,
    AMD Adrenalin & Intel Graphics Software checklists, Windows GpuPreference=2),
    display/VRR sync math, engine config preview/apply/rollback, PresentMon v2 loop,
    and optional pre-launch Ollama / sanitized Cloud AI prompt.
    Zero DLL injection, zero binary patching, zero duplicate game executables.
#>
[CmdletBinding()]
param(
    [switch]$NonInteractiveProbe
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackupRoot = Join-Path $ScriptRoot 'backups'
$ReportsRoot = Join-Path $ScriptRoot 'reports'

# Generalized 64-bit NVIDIA NVAPI DRS helper for ANY executable name (read-only query + opt-in apply/restore).
$NvDrsSource = @'
using System;
using System.Runtime.InteropServices;
using System.Collections.Generic;
public class UniGfxNvDrs {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr LoadLibraryW(string lpFileName);
    [DllImport("kernel32.dll", CharSet = CharSet.Ansi)] static extern IntPtr GetProcAddress(IntPtr hModule, string procName);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate IntPtr QueryInterfaceDel(uint id);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int InitDel();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int CreateSessDel(out IntPtr sess);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int LoadDel(IntPtr sess);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int GetBaseDel(IntPtr sess, out IntPtr prof);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl, CharSet = CharSet.Unicode)] delegate int FindAppDel(IntPtr sess, string name, out IntPtr prof, IntPtr app);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int GetSetDel(IntPtr sess, IntPtr prof, uint id, IntPtr mem);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int SetSetDel(IntPtr sess, IntPtr prof, IntPtr mem);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int DelSetDel(IntPtr sess, IntPtr prof, uint id);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int SaveDel(IntPtr sess);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int EnumDispDel(uint idx, out IntPtr disp);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] delegate int DestroyDel(IntPtr sess);

    const int SETTING_SIZE = 4 + 4096 + 4 + 4 + 4 + 4 + 4 + 4100 + 4100;
    const int APP_SIZE = 4 + 4 + 4096 + 4096 + 4096;

    static IntPtr MakeSettingStruct(uint settingId, uint val) {
        IntPtr m = Marshal.AllocHGlobal(SETTING_SIZE);
        for (int b = 0; b < SETTING_SIZE; b++) Marshal.WriteByte(m, b, 0);
        Marshal.WriteInt32(m, 0, (int)((1u << 16) | (uint)SETTING_SIZE));
        Marshal.WriteInt32(m, 4100, (int)settingId);
        Marshal.WriteInt32(m, 4104, 0); // NVDRS_DWORD_TYPE
        Marshal.WriteInt32(m, 4108, 0); // CURRENT_PROFILE_LOCATION
        Marshal.WriteInt32(m, 8220, (int)val);
        return m;
    }

    static string ReadSettingRaw(GetSetDel getSet, IntPtr sess, IntPtr prof, uint sid) {
        IntPtr m = Marshal.AllocHGlobal(SETTING_SIZE);
        for (int b = 0; b < SETTING_SIZE; b++) Marshal.WriteByte(m, b, 0);
        Marshal.WriteInt32(m, 0, (int)((1u << 16) | (uint)SETTING_SIZE));
        try {
            int rc = getSet(sess, prof, sid, m);
            if (rc != 0) return "UNSET:0:0";
            uint predef = (uint)Marshal.ReadInt32(m, 4112);
            uint val = (uint)Marshal.ReadInt32(m, 8220);
            return "SET:" + predef + ":" + val;
        } finally { Marshal.FreeHGlobal(m); }
    }

    public static string QueryProfile(string exeName) {
        if (IntPtr.Size != 8) return "ERR:NOT_X64";
        IntPtr mod = LoadLibraryW("nvapi64.dll");
        if (mod == IntPtr.Zero) return "ERR:NO_NVAPI";
        IntPtr pQi = GetProcAddress(mod, "nvapi_QueryInterface");
        if (pQi == IntPtr.Zero) return "ERR:NO_QI";
        var qi = (QueryInterfaceDel)Marshal.GetDelegateForFunctionPointer(pQi, typeof(QueryInterfaceDel));
        var init = (InitDel)Marshal.GetDelegateForFunctionPointer(qi(0x0150E828), typeof(InitDel));
        if (init() != 0) return "ERR:INIT_FAIL";
        var enumDisp = (EnumDispDel)Marshal.GetDelegateForFunctionPointer(qi(0x9ABDD40D), typeof(EnumDispDel));
        IntPtr dh;
        bool nvDispActive = (enumDisp(0, out dh) == 0);
        var create = (CreateSessDel)Marshal.GetDelegateForFunctionPointer(qi(0x0694D52E), typeof(CreateSessDel));
        var load = (LoadDel)Marshal.GetDelegateForFunctionPointer(qi(0x375DBD6B), typeof(LoadDel));
        var getBase = (GetBaseDel)Marshal.GetDelegateForFunctionPointer(qi(0xDA8466A0), typeof(GetBaseDel));
        var findApp = (FindAppDel)Marshal.GetDelegateForFunctionPointer(qi(0xEEE566B2), typeof(FindAppDel));
        var getSet = (GetSetDel)Marshal.GetDelegateForFunctionPointer(qi(0x73BF8338), typeof(GetSetDel));
        var destroy = (DestroyDel)Marshal.GetDelegateForFunctionPointer(qi(0xDAD9CFF8), typeof(DestroyDel));
        IntPtr sess;
        if (create(out sess) != 0) return "ERR:SESSION_FAIL";
        try {
            if (load(sess) != 0) return "ERR:LOAD_FAIL";
            IntPtr baseProf; getBase(sess, out baseProf);
            IntPtr appMem = Marshal.AllocHGlobal(APP_SIZE);
            Marshal.WriteInt32(appMem, 0, (int)((1u << 16) | (uint)APP_SIZE));
            IntPtr appProf = IntPtr.Zero;
            bool appFound = !string.IsNullOrEmpty(exeName) && (findApp(sess, exeName, out appProf, appMem) == 0);
            Marshal.FreeHGlobal(appMem);
            uint[] ids = new uint[] { 0x10835002, 0x00A879CF, 0x005A375C, 0x007BA09E, 0x1057EB71, 0x10D2BB16, 0x101E61A9, 0x10E41E01, 0x10E41E02 };
            var parts = new List<string>();
            parts.Add("OK");
            parts.Add(nvDispActive ? "1" : "0");
            parts.Add(appFound ? "1" : "0");
            foreach (uint sid in ids) {
                parts.Add(sid.ToString("X8") + "=" + (appFound ? ReadSettingRaw(getSet, sess, appProf, sid) : ReadSettingRaw(getSet, sess, baseProf, sid)));
            }
            return string.Join("|", parts);
        } finally { destroy(sess); }
    }

    public static int ApplyProfile(string exeName, uint[] ids, uint[] vals, int[] deleteFlags) {
        if (IntPtr.Size != 8) return -1;
        if (string.IsNullOrEmpty(exeName)) return -10;
        IntPtr mod = LoadLibraryW("nvapi64.dll");
        if (mod == IntPtr.Zero) return -2;
        IntPtr pQi = GetProcAddress(mod, "nvapi_QueryInterface");
        if (pQi == IntPtr.Zero) return -3;
        var qi = (QueryInterfaceDel)Marshal.GetDelegateForFunctionPointer(pQi, typeof(QueryInterfaceDel));
        var init = (InitDel)Marshal.GetDelegateForFunctionPointer(qi(0x0150E828), typeof(InitDel));
        if (init() != 0) return -4;
        var create = (CreateSessDel)Marshal.GetDelegateForFunctionPointer(qi(0x0694D52E), typeof(CreateSessDel));
        var load = (LoadDel)Marshal.GetDelegateForFunctionPointer(qi(0x375DBD6B), typeof(LoadDel));
        var findApp = (FindAppDel)Marshal.GetDelegateForFunctionPointer(qi(0xEEE566B2), typeof(FindAppDel));
        var setSet = (SetSetDel)Marshal.GetDelegateForFunctionPointer(qi(0x577DD202), typeof(SetSetDel));
        var delSet = (DelSetDel)Marshal.GetDelegateForFunctionPointer(qi(0xE4A26362), typeof(DelSetDel));
        var saveSet = (SaveDel)Marshal.GetDelegateForFunctionPointer(qi(0xFCBC7E14), typeof(SaveDel));
        var destroy = (DestroyDel)Marshal.GetDelegateForFunctionPointer(qi(0xDAD9CFF8), typeof(DestroyDel));
        IntPtr sess;
        if (create(out sess) != 0) return -5;
        try {
            if (load(sess) != 0) return -6;
            IntPtr appMem = Marshal.AllocHGlobal(APP_SIZE);
            Marshal.WriteInt32(appMem, 0, (int)((1u << 16) | (uint)APP_SIZE));
            IntPtr appProf;
            int frc = findApp(sess, exeName, out appProf, appMem);
            Marshal.FreeHGlobal(appMem);
            if (frc != 0) return frc; // Caller informs user cleanly if no existing driver profile matches exeName.
            for (int i = 0; i < ids.Length; i++) {
                if (deleteFlags[i] != 0) {
                    delSet(sess, appProf, ids[i]);
                } else {
                    IntPtr st = MakeSettingStruct(ids[i], vals[i]);
                    try {
                        int src = setSet(sess, appProf, st);
                        if (src != 0) return src;
                    } finally { Marshal.FreeHGlobal(st); }
                }
            }
            return saveSet(sess);
        } finally { destroy(sess); }
    }
}
'@

function Ensure-NvDrsType {
    if (-not ('UniGfxNvDrs' -as [type])) {
        Add-Type -TypeDefinition $NvDrsSource -Language CSharp | Out-Null
    }
}

function Get-PythonExe {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $cmd3 = Get-Command py -ErrorAction SilentlyContinue
    if ($cmd3) { return $cmd3.Source }
    throw 'Python 3.10+ was not found on PATH.'
}

function Invoke-EngineCli {
    param([string[]]$CliArgs)
    $py = Get-PythonExe
    Push-Location $ScriptRoot
    try {
        & $py -m engine.cli @CliArgs
    } finally {
        Pop-Location
    }
}

function Write-Banner {
    param([string]$Title)
    Write-Host ''
    Write-Host '==================================================================' -ForegroundColor Cyan
    Write-Host "  $Title" -ForegroundColor White
    Write-Host '==================================================================' -ForegroundColor Cyan
}

function Set-WindowsGpuPreferenceWithBackup {
    param(
        [Parameter(Mandatory)][string]$ExePath,
        [Parameter(Mandatory)][string]$GameName
    )
    $regPath = 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences'
    if (-not (Test-Path $regPath)) {
        New-Item -Path $regPath -Force | Out-Null
    }
    $prev = $null
    try {
        $props = Get-ItemProperty -Path $regPath -ErrorAction SilentlyContinue
        if ($props -and $props.PSObject.Properties.Name -contains $ExePath) {
            $prev = [string]$props.$ExePath
        }
    } catch {}
    $slug = ($GameName.ToLower() -replace '[^a-z0-9]+', '_').Trim('_')
    if (-not $slug) { $slug = 'game' }
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $bDir = Join-Path $BackupRoot "gpupref_${slug}_${stamp}"
    New-Item -ItemType Directory -Path $bDir -Force | Out-Null
    [PSCustomObject]@{
        Type = 'WindowsGpuPreference'
        ExePath = $ExePath
        PreviousValue = $prev
        AppliedValue = 'GpuPreference=2;'
        Timestamp = $stamp
    } | ConvertTo-Json | Set-Content -Path (Join-Path $bDir 'gpupref_backup.json') -Encoding UTF8

    Set-ItemProperty -Path $regPath -Name $ExePath -Value 'GpuPreference=2;'
    Write-Host "Applied Windows High-Performance GPU (GpuPreference=2) -> $ExePath" -ForegroundColor Green
    Write-Host "Backup saved: $bDir\gpupref_backup.json" -ForegroundColor DarkGray
}

function Apply-NvidiaDrsWithBackup {
    param(
        [Parameter(Mandatory)][string]$ExeName,
        [Parameter(Mandatory)][int]$TargetFps,
        [Parameter(Mandatory)][bool]$OnAc,
        [Parameter(Mandatory)][bool]$VrrSupported
    )
    Ensure-NvDrsType
    $raw = [UniGfxNvDrs]::QueryProfile($ExeName)
    if (-not $raw.StartsWith('OK|')) {
        Write-Warning "NVAPI DRS unavailable ($raw). Use the manual NVIDIA Control Panel checklist instead."
        return
    }
    $tokens = $raw -split '\|'
    $appFound = ($tokens[2] -eq '1')
    if (-not $appFound) {
        Write-Warning "No existing NVIDIA driver profile found for '$ExeName' yet. Launch the game once OR add it in NVIDIA Control Panel / App, then re-run Option [5]."
        return
    }
    $slug = ($ExeName.ToLower() -replace '[^a-z0-9]+', '_').Trim('_')
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $bDir = Join-Path $BackupRoot "nvdrs_${slug}_${stamp}"
    New-Item -ItemType Directory -Path $bDir -Force | Out-Null
    [PSCustomObject]@{
        Type = 'NvidiaDrs'
        ExeName = $ExeName
        Timestamp = $stamp
        Snapshot = $raw
    } | ConvertTo-Json | Set-Content -Path (Join-Path $bDir 'nvdrs_backup.json') -Encoding UTF8

    # PS 5.1 safe uint32 conversion for hex values >= 0x80000000
    [uint32[]]$ids = @(
        [Convert]::ToUInt32('10835002', 16), # Max Frame Rate
        [Convert]::ToUInt32('00A879CF', 16), # Vertical Sync
        [Convert]::ToUInt32('005A375C', 16), # VSync Tear Control
        [Convert]::ToUInt32('007BA09E', 16), # Low Latency Mode
        [Convert]::ToUInt32('1057EB71', 16), # Power Management Mode
        [Convert]::ToUInt32('10D2BB16', 16), # Anisotropic Filtering Mode
        [Convert]::ToUInt32('101E61A9', 16), # Anisotropic Filtering Level
        [Convert]::ToUInt32('10E41E01', 16), # DLSS SR Override Flags (Use 3D app)
        [Convert]::ToUInt32('10E41E02', 16)  # DLSS SR Override Preset (Use 3D app)
    )
    $tearHex = '96861077' # Standard tear control (cleanest for both VRR and single-capped fixed refresh)
    $pwrVal = if ($OnAc) { [uint32]1 } else { [uint32]0 }
    [uint32[]]$vals = @(
        [uint32]$TargetFps,
        [Convert]::ToUInt32('47814940', 16),
        [Convert]::ToUInt32($tearHex, 16),
        [uint32]1,
        $pwrVal,
        [uint32]1,
        [uint32]16,
        [uint32]0,
        [uint32]0
    )
    [int[]]$del = @(0, 0, 0, 0, 0, 0, 0, 0, 0)
    $rc = [UniGfxNvDrs]::ApplyProfile($ExeName, $ids, $vals, $del)
    if ($rc -eq 0) {
        Write-Host "Applied per-game NVIDIA DRS profile for $ExeName (Cap=$TargetFps FPS, V-Sync=ON, Low Latency=ON, 16x AF, DLSS=App)." -ForegroundColor Green
        Write-Host "Backup saved: $bDir\nvdrs_backup.json" -ForegroundColor DarkGray
    } else {
        Write-Warning "NVAPI ApplyProfile returned code $rc. Original settings were backed up at $bDir."
    }
}

function Restore-DriverBackup {
    if (-not (Test-Path $BackupRoot)) {
        Write-Host 'No backups folder found yet.' -ForegroundColor Yellow
        return
    }
    $items = @(Get-ChildItem -Path $BackupRoot -Directory | Sort-Object Name -Descending)
    if ($items.Count -eq 0) {
        Write-Host 'No backup entries found.' -ForegroundColor Yellow
        return
    }
    for ($i = 0; $i -lt $items.Count; $i++) {
        Write-Host "  [$($i + 1)] $($items[$i].Name)"
    }
    $choice = Read-Host 'Select backup number to restore (blank to cancel)'
    if (-not $choice) { return }
    $idx = 0
    if (-not [int]::TryParse($choice, [ref]$idx) -or $idx -lt 1 -or $idx -gt $items.Count) {
        Write-Warning 'Invalid selection.'
        return
    }
    $dir = $items[$idx - 1].FullName
    $gpuBak = Join-Path $dir 'gpupref_backup.json'
    $nvBak = Join-Path $dir 'nvdrs_backup.json'
    $cfgBak = Join-Path $dir 'manifest.json'
    if (Test-Path $gpuBak) {
        $obj = Get-Content $gpuBak -Raw | ConvertFrom-Json
        $regPath = 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences'
        if ($null -eq $obj.PreviousValue -or $obj.PreviousValue -eq '') {
            Remove-ItemProperty -Path $regPath -Name $obj.ExePath -ErrorAction SilentlyContinue
        } else {
            Set-ItemProperty -Path $regPath -Name $obj.ExePath -Value $obj.PreviousValue
        }
        Write-Host "Restored Windows GpuPreference for $($obj.ExePath)." -ForegroundColor Green
    } elseif (Test-Path $nvBak) {
        $obj = Get-Content $nvBak -Raw | ConvertFrom-Json
        Ensure-NvDrsType
        $tokens = ($obj.Snapshot -split '\|')
        [uint32[]]$ids = @()
        [uint32[]]$vals = @()
        [int[]]$dels = @()
        for ($t = 3; $t -lt $tokens.Count; $t++) {
            $kv = $tokens[$t] -split '='
            if ($kv.Count -ne 2) { continue }
            $sid = [Convert]::ToUInt32($kv[0], 16)
            $meta = $kv[1] -split ':'
            $ids += $sid
            if ($meta[0] -eq 'UNSET') {
                $vals += [uint32]0
                $dels += 1
            } else {
                $vals += [uint32]$meta[2]
                $dels += 0
            }
        }
        $rc = [UniGfxNvDrs]::ApplyProfile($obj.ExeName, $ids, $vals, $dels)
        if ($rc -eq 0) {
            Write-Host "Restored NVIDIA DRS profile for $($obj.ExeName)." -ForegroundColor Green
        } else {
            Write-Warning "NVAPI restore returned code $rc."
        }
    } elseif (Test-Path $cfgBak) {
        Invoke-EngineCli -CliArgs @('--restore', $dir)
    } else {
        Write-Warning "Unrecognized backup folder: $dir"
    }
}

if ($NonInteractiveProbe) {
    Ensure-NvDrsType
    $probe = [UniGfxNvDrs]::QueryProfile('')
    Write-Output "NVDRS_PROBE=$probe"
    exit 0
}

while ($true) {
    Write-Banner 'UNIVERSAL GAME GRAPHIC OPTIMIZER v2.0.0 (Pure Graphics + 2000-2026 Runtime Doctor)'
    Write-Host '  [1] Scan PC Hardware, GPU Vendor, Displays & VRR'
    Write-Host '  [2] Scan Installed Steam Library'
    Write-Host '  [3] Analyze ANY Game Folder & Preview Pure-Graphics Plan'
    Write-Host '  [4] Apply Safe Allowlisted Graphics Config (Preview + .bak Backup)'
    Write-Host '  [5] Apply Driver Profile / Windows GpuPreference=2 (Opt-In + Backup)'
    Write-Host '  [6] Analyze PresentMon v2 CSV (Long-Term Smoothness Loop)'
    Write-Host '  [7] PCGamingWiki Lookup / Optional AI Goal / Sanitized Cloud Prompt'
    Write-Host '  [8] Restore Any Config or Driver Backup'
    Write-Host '  [9] Export Sanitized Hardware + Game Report'
    Write-Host ' [10] 2000-2026 Runtime & Missing-DLL Doctor (Official Winget/URL Repair)'
    Write-Host ' [11] Hand Off to Step 2: Smart Game Optimizer AI (Services/Health/RAG)'
    Write-Host '  [0] Exit'
    Write-Host ''
    $sel = (Read-Host 'Choose option [0-11]').Trim()
    try {
        switch ($sel) {
            '1' {
                Write-Banner 'Hardware & Display Scan (Read-Only)'
                Invoke-EngineCli -CliArgs @('--scan-hw')
            }
            '2' {
                Write-Banner 'Installed Steam Games (Read-Only)'
                Invoke-EngineCli -CliArgs @('--scan-steam')
            }
            '3' {
                $folder = (Read-Host 'Paste ANY game folder path').Trim('"')
                $mode = (Read-Host 'Mode [UltraSmooth60 / AdaptiveVRR / CrispQuality / BatteryLowSpec] (Enter=UltraSmooth60)').Trim()
                if (-not $mode) { $mode = 'UltraSmooth60' }
                $rec = (Read-Host 'Recording at 60 FPS? [y/N]').Trim().ToLower()
                $cliArgs = @('--plan', '--folder', $folder, '--mode', $mode)
                if ($rec -eq 'y') { $cliArgs += '--recording' }
                Invoke-EngineCli -CliArgs $cliArgs
            }
            '4' {
                $folder = (Read-Host 'Paste ANY game folder path').Trim('"')
                $mode = (Read-Host 'Mode [UltraSmooth60 / AdaptiveVRR / CrispQuality / BatteryLowSpec] (Enter=UltraSmooth60)').Trim()
                if (-not $mode) { $mode = 'UltraSmooth60' }
                Invoke-EngineCli -CliArgs @('--plan', '--folder', $folder, '--mode', $mode)
                $confirm = (Read-Host 'Apply the previewed plain-text graphics diff(s) above with atomic .bak backup? [y/N]').Trim().ToLower()
                if ($confirm -eq 'y') {
                    Invoke-EngineCli -CliArgs @('--plan', '--folder', $folder, '--mode', $mode, '--apply-config')
                } else {
                    Write-Host 'Cancelled — zero files changed.' -ForegroundColor Yellow
                }
            }
            '5' {
                $folder = (Read-Host 'Paste ANY game folder path').Trim('"')
                $mode = (Read-Host 'Mode [UltraSmooth60 / AdaptiveVRR / CrispQuality / BatteryLowSpec] (Enter=UltraSmooth60)').Trim()
                if (-not $mode) { $mode = 'UltraSmooth60' }
                $jsonText = (Invoke-EngineCli -CliArgs @('--plan', '--folder', $folder, '--mode', $mode, '--json')) -join "`n"
                $data = $jsonText | ConvertFrom-Json
                $exePath = $data.plan.game.exe_path
                $exeName = $data.plan.game.exe_name
                $vendor = $data.plan.hardware_summary.vendor
                $fps = [int]$data.plan.sync_plan.target_fps
                $onAc = [bool]$data.plan.hardware_summary.on_ac
                $vrr = [bool]$data.plan.hardware_summary.vrr_supported
                if (-not $exePath) {
                    Write-Warning 'Could not identify a main game executable in that folder.'
                } else {
                    Write-Host "Target EXE: $exePath | Vendor: $vendor | Target FPS: $fps" -ForegroundColor Cyan
                    $c1 = (Read-Host 'Set Windows High-Performance GPU (GpuPreference=2) with backup? [y/N]').Trim().ToLower()
                    if ($c1 -eq 'y') {
                        Set-WindowsGpuPreferenceWithBackup -ExePath $exePath -GameName $data.plan.game.name
                    }
                    if ($vendor -eq 'nvidia') {
                        $c2 = (Read-Host "Apply NVIDIA DRS per-app profile for $exeName ($fps FPS, V-Sync ON, Low Latency ON, 16x AF) with backup? [y/N]").Trim().ToLower()
                        if ($c2 -eq 'y') {
                            Apply-NvidiaDrsWithBackup -ExeName $exeName -TargetFps $fps -OnAc $onAc -VrrSupported $vrr
                        }
                    } else {
                        Write-Host "For $vendor GPUs, follow the printed AMD Adrenalin / Intel Graphics Software checklist from Option [3]." -ForegroundColor Yellow
                    }
                }
            }
            '6' {
                $csv = (Read-Host 'Paste PresentMon v2 CSV file path').Trim('"')
                $tf = (Read-Host 'Target FPS used during capture (Enter=60)').Trim()
                if (-not $tf) { $tf = '60' }
                Invoke-EngineCli -CliArgs @('--telemetry', $csv, '--target-fps', $tf)
            }
            '7' {
                Write-Host '  [a] PCGamingWiki API Lookup   [b] Goal -> Plan (Optional Ollama)   [c] Export Sanitized Cloud AI Prompt'
                $sub = (Read-Host 'Choose [a/b/c]').Trim().ToLower()
                if ($sub -eq 'a') {
                    $title = Read-Host 'Exact game title'
                    Invoke-EngineCli -CliArgs @('--pcgw', $title)
                } elseif ($sub -eq 'b') {
                    $folder = (Read-Host 'Paste game folder path (optional, Enter to skip)').Trim('"')
                    $goal = Read-Host 'Describe your goal (e.g. cool quiet 60 fps recording)'
                    $useAi = (Read-Host 'Query local Ollama (keep_alive: 0)? [y/N]').Trim().ToLower()
                    $a = @('--plan', '--goal', $goal)
                    if ($folder) { $a += @('--folder', $folder) }
                    if ($useAi -eq 'y') { $a += '--ai' }
                    Invoke-EngineCli -CliArgs $a
                } elseif ($sub -eq 'c') {
                    $folder = (Read-Host 'Paste game folder path').Trim('"')
                    $mode = (Read-Host 'Mode (Enter=UltraSmooth60)').Trim()
                    if (-not $mode) { $mode = 'UltraSmooth60' }
                    Invoke-EngineCli -CliArgs @('--export-prompt', '--folder', $folder, '--mode', $mode)
                }
            }
            '8' { Restore-DriverBackup }
            '9' {
                $folder = (Read-Host 'Paste game folder path').Trim('"')
                New-Item -ItemType Directory -Path $ReportsRoot -Force | Out-Null
                $out = Join-Path $ReportsRoot ("report_" + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.json')
                Invoke-EngineCli -CliArgs @('--plan', '--folder', $folder, '--save-report', $out)
                Write-Host "Saved privacy-scrubbed report -> $out" -ForegroundColor Green
            }
            '10' {
                $folder = (Read-Host 'Paste ANY game folder path (2000-2026)').Trim('"')
                Invoke-EngineCli -CliArgs @('--audit-runtimes', '--folder', $folder)
                $rawJson = (Invoke-EngineCli -CliArgs @('--audit-runtimes', '--folder', $folder, '--json')) -join "`n"
                $aud = ($rawJson | ConvertFrom-Json).runtime_audit
                if ($aud -and $aud.recommendations -and $aud.recommendations.Count -gt 0) {
                    foreach ($rec in $aud.recommendations) {
                        Write-Host ""
                        Write-Host "Package: $($rec.name)" -ForegroundColor Cyan
                        if ($rec.local_installers -and $rec.local_installers.Count -gt 0) {
                            Write-Host "  Local bundled installer found: $($rec.local_installers[0])" -ForegroundColor Green
                        }
                        if ($rec.winget_id) {
                            $go = (Read-Host "  Install OFFICIAL '$($rec.winget_id)' via winget now? [y/N]").Trim().ToLower()
                            if ($go -eq 'y') {
                                $wg = Get-Command winget -ErrorAction SilentlyContinue
                                if ($wg) {
                                    & $wg.Source install --id $rec.winget_id --exact --accept-source-agreements --accept-package-agreements
                                } else {
                                    Write-Warning "winget not found — official URL: $($rec.official_url)"
                                }
                            }
                        } elseif ($rec.official_url) {
                            $op = (Read-Host "  Open official publisher page ($($rec.official_url)) in browser? [y/N]").Trim().ToLower()
                            if ($op -eq 'y') { Start-Process $rec.official_url }
                        }
                    }
                }
            }
            '11' {
                $folder = (Read-Host 'Paste game folder path for Step 1 -> Step 2 handover').Trim('"')
                $mode = (Read-Host 'Mode [UltraSmooth60 / AdaptiveVRR / CrispQuality / BatteryLowSpec] (Enter=UltraSmooth60)').Trim()
                if (-not $mode) { $mode = 'UltraSmooth60' }
                $hoJson = (Invoke-EngineCli -CliArgs @('--handoff-smart-opt', '--folder', $folder, '--mode', $mode, '--json')) -join "`n"
                $ho = $hoJson | ConvertFrom-Json
                Write-Host "Handover JSON saved: $($ho.handover_file)" -ForegroundColor Green
                if ($ho.smart_game_optimizer_dir) {
                    Write-Host "Step 2 found: $($ho.smart_game_optimizer_dir)" -ForegroundColor Cyan
                    $launch = (Read-Host 'Launch Smart Game Optimizer (Step 2 AI) interactive menu now? [y/N]').Trim().ToLower()
                    if ($launch -eq 'y') {
                        $py = Get-PythonExe
                        Push-Location $ho.smart_game_optimizer_dir
                        try { & $py -m optimizer.cli } finally { Pop-Location }
                    }
                } else {
                    Write-Host 'Smart Game Optimizer is not located next to this folder. Clone/extract smart_game_optimizer to run Step 2.' -ForegroundColor Yellow
                }
            }
            '0' { break }
            default { Write-Host 'Unknown option.' -ForegroundColor Yellow }
        }
    } catch {
        Write-Warning $_.Exception.Message
    }
    Write-Host ''
    [void](Read-Host 'Press Enter to return to menu')
}
