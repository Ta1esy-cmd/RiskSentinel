@echo off
cd /d "d:\文件\IEEE\备份1\BettaFish-main\BettaFish-main"
set PYTHONIOENCODING=utf-8
"d:\文件\IEEE\备份1\BettaFish-main\.venv\Scripts\python.exe" -m MindSpider.main --deep-sentiment --platforms wb --max-keywords 37 --max-notes 100
pause
