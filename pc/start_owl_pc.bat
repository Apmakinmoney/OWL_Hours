@echo off
REM Owl PC helper: local AI for the robot reports (leave this window open).
REM For the later private-repo setup, use: py pc\owl_pc.py --robots
cd /d "%~dp0.."
title Owl PC helper
echo Getting the latest version...
git pull -q --rebase --autostash
py -3.13 pc\owl_pc.py %*
pause
