"""Commit + push helper that works on GitHub's runners AND on Windows (no bash needed). Same as .github/push.sh."""
import os, subprocess, time

ROOT = os.path.dirname(os.path.abspath(__file__))


def push(msg, *paths, name="owl-bot", email="owl-bot@users.noreply.github.com"):
    g = lambda *a: subprocess.run(["git", "-c", f"user.name={name}", "-c", f"user.email={email}", *a],
                                  cwd=ROOT, capture_output=True, text=True)
    for p in paths:
        if os.path.exists(os.path.join(ROOT, p)):
            g("add", "-A", "--", p)
    if g("diff", "--cached", "--quiet").returncode == 0:
        print("Nothing new to save."); return True
    g("commit", "-q", "-m", msg)
    for i in range(1, 6):
        if g("pull", "-q", "--rebase").returncode == 0 and g("push", "-q").returncode == 0:
            print("Saved:", msg); return True
        print(f"Push attempt {i} failed, retrying..."); time.sleep(i * 7)
    print("Could not push after 5 attempts."); return False
