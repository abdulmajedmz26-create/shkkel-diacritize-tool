@echo off
rem Double-click to run. First run downloads what the tool needs.
chcp 65001 >nul
title shkkel-tool
if not exist "%~dp0app\start.ps1" (
  echo Extract the ZIP file first, then run start.bat from the extracted folder.
  echo.
  pause
  exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\start.ps1" %*
if errorlevel 1 pause
