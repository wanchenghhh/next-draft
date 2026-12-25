@echo off
cd /d "%~dp0"
title 下一稿 · 本地服务 8001

netstat -ano | findstr /R /C:":8001 .*LISTENING" >nul
if not errorlevel 1 goto :already

where python >nul 2>nul
if errorlevel 1 goto :nopython

echo [下一稿] 正在启动本地服务，2 秒后自动打开浏览器...
echo.
start "" /min cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8001/"
python web_server.py
if errorlevel 1 goto :failed
exit /b 0

:already
echo [下一稿] 服务已经在运行，直接打开页面...
start "" "http://127.0.0.1:8001/"
timeout /t 2 >nul
exit /b 0

:nopython
echo [下一稿] 没有找到 Python，请确认已安装 Python 并加入 PATH。
pause
exit /b 1

:failed
echo.
echo [下一稿] 服务启动失败，请查看上面的报错信息。
pause
exit /b 1
