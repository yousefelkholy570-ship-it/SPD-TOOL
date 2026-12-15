@echo off
cd /d "%~dp0"
echo [1/2] Building UniversalSPDTool.exe ...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "UniversalSPDTool" ^
  --collect-all customtkinter ^
  --hidden-import serial.tools.list_ports ^
  --add-data "spd_resources;spd_resources" ^
  spd_gui_app.py
if errorlevel 1 goto :err

echo [2/2] Building Installer (Setup) ...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "UniversalSPDTool_Setup" ^
  --collect-all customtkinter ^
  --add-data "dist\UniversalSPDTool.exe;." ^
  installer.py
if errorlevel 1 goto :err

echo.
echo Setup built: dist\UniversalSPDTool_Setup.exe
pause
exit /b 0

:err
echo Build failed.
pause
exit /b 1
