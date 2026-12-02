# Désinstalle CARim (garde Python).
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like "*carim.pyw*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Remove-Item (Join-Path ([Environment]::GetFolderPath("Desktop")) "CARim.lnk") -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath("Startup")) "CARim.lnk") -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:LOCALAPPDATA "CARim") -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:USERPROFILE ".carim") -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "CARim a été désinstallé." -ForegroundColor Green
Start-Sleep -Seconds 4
