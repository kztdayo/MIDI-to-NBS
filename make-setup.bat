@echo off
cd /d "%~dp0"

set PY=python
%PY% --version >nul 2>nul || set PY=py
%PY% --version >nul 2>nul || (echo Python was not found. Install Python from python.org and check Add python.exe to PATH. & pause & exit /b 1)

for %%F in (installer.py main.py converter.py uninstall.py i18n.py icon.ico) do if not exist %%F (echo %%F was not found in this folder. & pause & exit /b 1)

echo [1/2] Installing PyInstaller...
%PY% -m pip install -U pyinstaller || (echo Package install failed. & pause & exit /b 1)

echo [2/2] Building Midi2Nbs-setup.exe...
set WORK=%TEMP%\m2n_setup_build
%PY% -m PyInstaller --onefile --noconsole --clean --noconfirm --name Midi2Nbs-setup --icon "%~dp0icon.ico" --add-data "%~dp0main.py;." --add-data "%~dp0converter.py;." --add-data "%~dp0uninstall.py;." --add-data "%~dp0i18n.py;." --add-data "%~dp0icon.ico;." --distpath "." --workpath "%WORK%" --specpath "%WORK%" "%~dp0installer.py"
set RESULT=%errorlevel%

rmdir /s /q "%WORK%" 2>nul

if not %RESULT%==0 (echo Build failed. See the messages above. & pause & exit /b 1)
if not exist Midi2Nbs-setup.exe (echo Midi2Nbs-setup.exe was not created. & pause & exit /b 1)

explorer /select,"%~dp0Midi2Nbs-setup.exe"
exit /b 0