"""Read-only Windows lab telemetry; no additional Python dependencies."""
import json
import os
import subprocess
import time

_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$cpu = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'"
$os = Get-CimInstance Win32_OperatingSystem
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$env:SystemDrive'"
$activity = Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Filter "Name='_Total'"
$python = @(Get-Process -Name python,pythonw -ErrorAction SilentlyContinue)
[pscustomobject]@{
 cpu_percent = [double]$cpu.PercentProcessorTime
 ram_total_mb = [math]::Round($os.TotalVisibleMemorySize / 1024)
 ram_available_mb = [math]::Round($os.FreePhysicalMemory / 1024)
 disk_total_gb = [math]::Round($disk.Size / 1GB, 1)
 disk_free_gb = [math]::Round($disk.FreeSpace / 1GB, 1)
 disk_active_percent = [math]::Min(100,[double]$activity.PercentDiskTime)
 uptime_seconds = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalSeconds)
 python_count = $python.Count
} | ConvertTo-Json -Compress
'''

def collect_system_health():
    try:
        if os.name != 'nt':
            raise OSError('Windows required')
        output = subprocess.check_output(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', _SCRIPT], timeout=25, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        data = json.loads(output)
        data['sampled_at'] = time.time()
        return data
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'sampled_at': time.time(), 'error': 'System health sample unavailable'}
