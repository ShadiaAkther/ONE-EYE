@echo off
setlocal
cd /d "%~dp0"
echo ONE EYE - first-time setup. Internet is required for dependencies.
if exist .venv\Scripts\python.exe goto install
py -3.11 -m venv .venv 2>nul
if exist .venv\Scripts\python.exe goto install
py -3.12 -m venv .venv 2>nul
if exist .venv\Scripts\python.exe goto install
echo Please install Python 3.11 or 3.12 for Windows from python.org.
echo Include the Python launcher, then run this file again.
pause
exit /b 1
:install
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto failed
echo.
echo Setup complete. Double-click START_GAME.bat to launch.
pause
exit /b 0
:failed
echo.
echo Setup did not finish. Keep this window open to read the error.
echo Check your internet connection and run SETUP_WINDOWS.bat again.
pause
exit /b 1
