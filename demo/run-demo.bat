@echo off
rem CareerOS synthetic demo: rebuild demo data, then run the self-checking tour.
chcp 65001 >nul
cd /d "%~dp0.."
python demo\build_demo.py
if errorlevel 1 exit /b 1
python -m careeros demo
