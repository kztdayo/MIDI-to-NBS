@echo off
cd /d "%~dp0"

set PY=python
%PY% --version >nul 2>nul || set PY=py
%PY% --version >nul 2>nul || (echo Python was not found. Install Python from python.org and check Add python.exe to PATH. & pause & exit /b 1)

for %%F in (main.py converter.py i18n.py icon.ico) do if not exist %%F (echo %%F was not found in this folder. & pause & exit /b 1)

echo [1/2] Installing / updating packages...
%PY% -m pip install -U pyinstaller || (echo Package install failed. & pause & exit /b 1)

echo [2/2] Building Midi2Nbs.exe...
%PY% -m PyInstaller --onefile --noconsole --clean --name Midi2Nbs --icon icon.ico --add-data "icon.ico;." main.py || (echo Build failed. See the messages above. & pause & exit /b 1)

if not exist dist\Midi2Nbs.exe (echo Midi2Nbs.exe was not created. & pause & exit /b 1)

set "OUT=%~dp0dist\Midi2Nbs.exe"
echo.
echo Done: %OUT%
echo.

powershell -NoProfile -Command "Write-Host 'Create a desktop shortcut?  ' -NoNewline; Write-Host '[Y] Yes' -ForegroundColor Green -NoNewline; Write-Host '  ' -NoNewline; Write-Host '[N] No' -ForegroundColor Red"
choice /c YN /n >nul
if errorlevel 2 goto ask_launch
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Midi2Nbs.lnk')); $s.TargetPath=$env:OUT; $s.WorkingDirectory=(Split-Path $env:OUT); $s.IconLocation=$env:OUT; $s.Save()" && echo Shortcut created on the desktop. || echo Failed to create the shortcut.

:ask_launch
echo.
powershell -NoProfile -Command "Write-Host 'Launch Midi2Nbs now?  ' -NoNewline; Write-Host '[Y] Yes' -ForegroundColor Green -NoNewline; Write-Host '  ' -NoNewline; Write-Host '[N] No' -ForegroundColor Red"
choice /c YN /n >nul
if errorlevel 2 goto finish
start "" "%OUT%"

:finish
exit /b 0