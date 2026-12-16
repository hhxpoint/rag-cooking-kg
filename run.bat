@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"

REM ============================================================
REM  ShiJian - RAG Cooking Knowledge Graph Workbench
REM  Launcher delegates to scripts\launch.py:
REM    1) check Python 3.8+     2) auto-install networkx if missing
REM    3) rebuild data if missing
REM    4) open the native desktop window (pywebview + WebView2),
REM       or fall back to the browser automatically
REM  Options: run.bat --web   run.bat --devtools   run.bat --help
REM ============================================================

set "PY="
where python >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY (
    where py >nul 2>nul
    if not errorlevel 1 set "PY=py"
)
if not defined PY (
    echo [ERROR] Python 3.8+ not found. Please install Python and add it to PATH.
    pause
    exit /b 1
)

"%PY%" "scripts\launch.py" %*
if errorlevel 1 (
    echo.
    echo [ERROR] Launch failed, see messages above.
    pause
)
endlocal
