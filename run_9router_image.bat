@echo off
setlocal

cd /d "%~dp0"

if not exist ".env.9router" (
  echo Chua co .env.9router
  echo Ban hay copy .env.9router.example thanh .env.9router va dien URL/KEY.
  goto :eof
)

python nine_router_image.py discover

echo.
echo Vi du tao anh:
echo python nine_router_image.py generate --model openai/dall-e-3 --prompt "watercolor mountains at sunrise" --size 1024x1024 --output out.png

endlocal
