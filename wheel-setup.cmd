@echo off
rem Sets up a steering wheel: pedals, paddles, lever, handbrake and buttons. Plug it in and close
rem the game first. Same launcher as install.cmd (uv, the game folder).
rem   wheel-setup.cmd         asks for one control after the other
rem   wheel-setup.cmd --help  its options
rem setlocal: DSFF_LAUNCH stays in this script, so an install.cmd run later in the same
rem window still installs
setlocal
set DSFF_LAUNCH=wheel_setup
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\release\launcher.ps1" %*
set DSFF_EXIT=%ERRORLEVEL%
if not "%~1"=="" exit /b %DSFF_EXIT%
setlocal EnableDelayedExpansion
set "DSFF_LINE=!cmdcmdline!"
if /i not "!DSFF_LINE:%~nx0=!"=="!DSFF_LINE!" pause
exit /b %DSFF_EXIT%
