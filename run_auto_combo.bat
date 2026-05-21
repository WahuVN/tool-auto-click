@echo off
setlocal

cd /d "%~dp0"

python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt

echo.
echo Dang chay auto combo...
python auto_combo.py

endlocal
