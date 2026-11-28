@echo off
rem GLK Parts: start the price + AI server and open http://127.0.0.1:8000
rem Close this window to stop the server.
cd /d "%~dp0"
python server.py
echo.
echo Server stopped. If you see an error above, send it to support.
pause
