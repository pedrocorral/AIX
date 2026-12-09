@echo off
rem aix launcher for Windows. All logic lives in .aix\scripts\aix.py (Python 3.9+, no dependencies).
rem One command per line: cmd.exe fills in the errorlevel variable when it reads a line, so a line that runs
rem Python and exits with errorlevel returns the code of the line before it, not the code of Python.
setlocal
where py >nul 2>nul && goto :py
where python >nul 2>nul && goto :python
echo aix: Python 3 not found. Install it from https://www.python.org/downloads/ 1>&2
exit /b 127
:py
py -3 "%~dp0..\scripts\aix.py" %*
exit /b %errorlevel%
:python
python "%~dp0..\scripts\aix.py" %*
exit /b %errorlevel%
