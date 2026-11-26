param(
    [int]$Port = 8765,
    [switch]$NoBrowser
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$argsList = @("app.py", "--port", $Port)
if ($NoBrowser) { $argsList += "--no-browser" }
py -3.14 @argsList
