@echo off
setlocal
if exist "%~dp0runtime\python.exe" (
    "%~dp0runtime\python.exe" "%~dp0launcher\window.py"
) else (
    python -X utf8 "%~dp0launcher\window.py"
)
if errorlevel 1 pause
