@echo off
cd /d "%~dp0"
python -m pip install --upgrade requests
echo.
echo Done. Next: 2_test_keys.bat
pause
