@echo off
setlocal
cd /d "%~dp0"

python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
  echo Thieu PyInstaller. Cai bang: python -m pip install pyinstaller
  exit /b 1
)

python -m PyInstaller --noconfirm --clean --onefile --windowed --name WAHU-Auto-Clicker auto_combo.py
if errorlevel 1 exit /b 1

echo.
echo Build thanh cong: dist\WAHU-Auto-Clicker.exe
endlocal
