@echo off
chcp 65001
echo ========================================
echo   BettaFish 启动脚本
echo ========================================
echo.

REM 切换到脚本所在目录
cd /d "%~dp0"

REM 检查是否有进程占用5000端口
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5000') do (
    echo [INFO] 发现占用5000端口的进程，PID: %%a
    taskkill /PID %%a /F 2>nul
)

echo [INFO] 正在启动 BettaFish...
echo.
echo 当前目录: %cd%
echo.

REM 设置UTF-8编码
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1

REM 启动应用
python app.py

pause
