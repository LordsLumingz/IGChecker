@echo off
cd /d "%~dp0"
python cek_ejaan.py compare gambar --models claude-haiku-5-5:low,claude-haiku-5-5:medium,claude-haiku-5-5:high,claude-sonnet-5-5:high
pause
