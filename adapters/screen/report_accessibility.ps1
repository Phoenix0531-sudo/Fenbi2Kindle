param([long]$Window)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName Accessibility
Add-Type -Path (Join-Path $PSScriptRoot 'report_accessibility.cs') -ReferencedAssemblies ([Accessibility.IAccessible].Assembly.Location) -IgnoreWarnings -WarningAction SilentlyContinue
ConvertTo-Json -Compress -InputObject ([PracticeAccessibility]::Read([IntPtr]$Window))
