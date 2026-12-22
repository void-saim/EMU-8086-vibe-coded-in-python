@echo off
rem emu8086 for Windows - double-click to install (no admin rights needed).
title emu8086 for Windows - Installer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 (
  echo.
  pause
)
