@echo off
REM One-time: makes the Owl PC helper start by itself when you log in to Windows (minimized), always on the latest version.
set "S=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\owl_pc_helper.cmd"
> "%S%" echo @echo off
>> "%S%" echo timeout /t 60 /nobreak ^>nul
>> "%S%" echo cd /d "%~dp0.."
>> "%S%" echo git pull -q --rebase --autostash
>> "%S%" echo start "Owl PC helper" /min py -3.13 pc\owl_pc.py
echo.
echo Done. The Owl PC helper will now start by itself (minimized) about 1 minute after you log in.
echo To undo: delete owl_pc_helper.cmd from your Startup folder (Win+R, type shell:startup).
pause
