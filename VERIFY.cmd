@echo off
setlocal
cd /d "%~dp0"
if not defined GPC_PYTHON set "GPC_PYTHON=python"
"%GPC_PYTHON%" tools\verify_candidate12.py
exit /b %errorlevel%
