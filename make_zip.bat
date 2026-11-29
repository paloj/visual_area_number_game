@echo off
setlocal
cd /d "%~dp0"
set "ZIP=%~dp0visual_area_number_game.zip"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$root = (Get-Location).Path; $zip = '%ZIP%'; if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip }; Add-Type -AssemblyName System.IO.Compression.FileSystem; $files = Get-ChildItem -LiteralPath $root -Recurse -File -Force | Where-Object { $rel = $_.FullName.Substring($root.Length + 1); $parts = $rel -split '[\\/]'; -not ($parts | Where-Object { $_.StartsWith('.') -or $_ -eq '__pycache__' }) -and $parts[0] -ne 'saves' -and -not ($parts.Count -eq 1 -and $_.Extension -eq '.zip') }; $archive = [System.IO.Compression.ZipFile]::Open($zip, 'Create'); try { foreach ($f in $files) { $rel = $f.FullName.Substring($root.Length + 1).Replace('\', '/'); [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $f.FullName, $rel, 'Optimal') } } finally { $archive.Dispose() }; Write-Host ('Created ' + $zip + ' with ' + $files.Count + ' files')"
if errorlevel 1 (
    echo Could not create the zip archive.
)
pause
