# Owl PC helper (Windows)

Adds a local-AI "take" under every robot report, free, using Ollama on your PC.
If the PC is off, nothing breaks: the plain-number report still posts from GitHub.

## One-time setup (about 10 minutes)

1. **Git**: install Git for Windows (git-scm.com) if you don't have it. Keep the default options.
2. **Get the repo**: open *Command Prompt* and run:
   ```
   cd %USERPROFILE%
   git clone https://github.com/Apmakinmoney/OWL_Hours.git
   ```
   The first push will ask you to sign in to GitHub in a browser window. Do it once.
3. **Time zones for Python**: `py -3.13 -m pip install tzdata`
4. **Model**: `ollama pull qwen3.5:4b` (skip if you already have it). Ollama must be running (tray icon).
5. **Start**: double-click `OWL_Hours\pc\start_owl_pc.bat`. Leave the window open.

You'll see lines like `AI take for brief-2026-12-08.json` and a 🧠 *The take* message in Discord after each report.

## What it does (when the window is open)
- 🧠 a short AI take under every robot report (brief, evening, watchlist, exec, CIO)
- 🤖 "why we did / didn't trade" after the ARCOS robot stops (~12:50 CT), in #arcos-trading
- 🦉 a daily-review draft with A/B/C picks after the 4:45 report, in #ceo-desk
- 🏛️ the Architect memo (Sun 7 PM, Wed 6 AM), in #vision-room
- answers to questions you type in Discord (within ~15 min)
- 📰 news: rewrites the robot's headlines (CNBC, Yahoo) into one-line causes the ARCOS executor reads
- 📊 earnings: pulls SEC earnings filings for the 46 names (~7:10 AM, ~4:40 PM) and summarizes them in #arcos-trading
- 📒 journal coach: after 4:20 PM, one lesson per closed trade into ARCOS memory
- 📦 COT: adds a read under the weekly COT report (Fridays ~2:50 PM, #ceo-desk). History: arcos/cot.csv (Excel/Sheets)

## Start by itself (one time)
Double-click `pc\install_autostart.bat`. From then on the helper starts minimized ~1 minute after you log in.

## Later: when the repo goes private (`--robots` mode)

Private repos get 2,000 free GitHub Actions minutes a month; the robots use more than that. Then the PC runs them:

1. Set your Discord bot token as a Windows variable (one time, in Command Prompt):
   `setx DISCORD_BOT_TOKEN "paste-token-here"` then close and reopen the window.
2. Also set `ROUTINE_FIRE_URL` and `ROUTINE_FIRE_TOKEN` the same way (the ARCOS executor wake-up).
3. Start with `py -3.13 pc\owl_pc.py --robots` (or edit the .bat).
4. Turn off the matching GitHub workflows (ARCOS Robot, Report robots, Owl HQ Discord bridge) so they don't double-post.
5. Keep the PC awake 7:15 AM–8:15 PM CT (Settings → Power → Sleep: Never while plugged in).

Never put a token in a file in this repo.
