# PowerShell accepts .ps1 as the file entry point.
$ErrorActionPreference = 'Stop'
$implementation = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'stop.psh'))
& ([scriptblock]::Create($implementation)) -RepositoryRoot (Split-Path -Parent $PSScriptRoot)
