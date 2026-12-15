@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "UniversalSPDTool" ^
  --collect-all customtkinter ^
  --hidden-import serial.tools.list_ports ^
  --add-data "spd_resources;spd_resources" ^
  spd_gui_app.py
echo.
echo Build finished: dist\UniversalSPDTool.exe
pause
