@echo off
setlocal
title CommerceGEO
where py.exe >nul 2>nul
if not errorlevel 1 (
    py -3 -B -X utf8 "%~dp0scripts\workbench.py" --open
) else (
    python -B -X utf8 "%~dp0scripts\workbench.py" --open
)
if errorlevel 1 (
    echo CommerceGEO needs Python 3.11 or newer. See the error above.
    pause
)
