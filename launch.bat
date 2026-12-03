@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto missing

".venv\Scripts\python.exe" -m scripts.launch_workspace
set "result=%errorlevel%"
if "%result%"=="0" goto finish
if "%result%"=="3" goto setup
echo ResearchFlow could not finish normally. See the message above.
goto wait_on_error

:missing
echo ResearchFlow needs a project-local Python 3.13 environment.
echo   py -3.13 -m venv .venv
set "result=3"
:setup
echo From the folder containing launch.bat, install the project requirements:
echo   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
echo Then run launch.bat again.
:wait_on_error
pause
:finish
popd
exit /b %result%
