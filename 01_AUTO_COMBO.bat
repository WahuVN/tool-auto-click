@echo off
cd /d "%~dp0"
python -c "import keyboard,pydirectinput,mouse" >nul 2>&1
if errorlevel 1 (
  echo Thieu dependency. Chay 03_CAI_DEPENDENCY.bat truoc.
  pause
  exit /b 1
)
python auto_combo.py
