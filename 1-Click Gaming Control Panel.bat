@echo off
title Gaming Control Panel v1.1.1 (1-Click Console Toolkit | razzprime23)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0GamingControlPanel.ps1" %*
if errorlevel 1 pause
