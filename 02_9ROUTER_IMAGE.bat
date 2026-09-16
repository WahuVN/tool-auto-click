@echo off
cd /d "%~dp0"
if not exist ".env.9router" (
  echo Chua co .env.9router. Hay tao tu file example va dien cau hinh.
  pause
  exit /b 1
)
python nine_router_image.py discover
pause
