@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" scripts\make_icon.py
".venv\Scripts\pyinstaller.exe" --noconfirm --clean NotchFlow.spec
if errorlevel 1 exit /b 1
echo Build complete: dist\NotchFlow\NotchFlow.exe
