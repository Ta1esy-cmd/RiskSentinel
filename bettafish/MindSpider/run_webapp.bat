@echo off
REM MindSpider Web App Launcher (Windows)
REM Starts Redis, Celery worker, and Flask server

echo ================================================
echo   MindSpider Web App Launcher
echo ================================================
echo.

REM Go to project root (parent of MindSpider directory)
cd /d %~dp0..

set REDIS_AVAILABLE=0

REM Check if Redis is already running
"C:\redis\redis-cli.exe" ping >nul 2>&1
if not errorlevel 1 (
    echo [1/3] Redis already running.
    set REDIS_AVAILABLE=1
    goto :redis_done
)

REM Redis not running, try to start it
echo [1/3] Starting Redis...
start /b "Redis" "C:\redis\redis-server.exe" >nul 2>&1
timeout /t 3 >nul

"C:\redis\redis-cli.exe" ping >nul 2>&1
if not errorlevel 1 (
    echo   Redis started OK.
    set REDIS_AVAILABLE=1
    goto :redis_done
)

echo.
echo   WARNING: Failed to start Redis.
echo   The web app will start, but crawl tasks will NOT work.
echo.

:redis_done

REM Start Celery worker
if "%REDIS_AVAILABLE%"=="1" (
    echo.
    echo [2/3] Starting Celery worker...
    start "Celery Worker" cmd /k "cd /d %cd% && python -m celery -A MindSpider.webapp.celery_app worker --pool=solo -Q crawl,export,celery -l info"
    echo   Celery worker started.
) else (
    echo.
    echo [2/3] Skipping Celery worker ^(Redis not available^).
)

REM Start Flask
echo.
echo [3/3] Starting Flask server...
echo.
echo ================================================
echo   MindSpider Web App is running:
echo   http://localhost:8080
echo ================================================
echo.
echo   Press Ctrl+C to stop the Flask server.
echo.

python -m MindSpider.webapp.run
pause
