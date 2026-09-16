@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
cls
echo ================================
echo          AUTO CLICK HUB
echo ================================
echo [1] Auto Combo Wuthering Waves
echo [2] 9Router Image helper
echo [3] Cai / sua dependency
echo [0] Thoat
choice /c 1230 /n /m "Chon: "
if errorlevel 4 goto END
if errorlevel 3 goto SETUP
if errorlevel 2 goto IMG
if errorlevel 1 goto COMBO
:COMBO
call "%ROOT%01_AUTO_COMBO.bat"
goto END
:IMG
call "%ROOT%02_9ROUTER_IMAGE.bat"
goto END
:SETUP
call "%ROOT%03_CAI_DEPENDENCY.bat"
:END
exit /b 0
