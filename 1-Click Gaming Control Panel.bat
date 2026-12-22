@echo off
title Gaming Control Panel v1.1.0 (Mod-Style Console Toolkit | razzprime23)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0GamingControlPanel.ps1" %*
if errorlevel 1 pause
