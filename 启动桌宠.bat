@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" main.py
  exit /b
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
  pythonw -c "import PySide6" >nul 2>nul
  if not errorlevel 1 (
    start "" pythonw main.py
    exit /b
  )
)
echo 未找到可用的运行环境。
echo 免装 Python 请直接运行 dist\无名者桌宠.exe；
echo 源码运行请先执行 pip install -r requirements.txt
pause
