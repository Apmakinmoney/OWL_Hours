"""4.9.9 Never trade blind (CEO, Dec 3 2026): "as soon as you're late, we need to send a notice to me directly, to the CEO desk in Discord."

A robot that starts after its window opens calls notify(). It writes one message to hq/outbox/ceo-desk__*-late.md and
pushes it; a push to hq/outbox starts the Discord bridge right away, so the notice lands in #ceo-desk within a minute or two
(GitHub's timer is not involved). One notice per robot per window per day.
"""
import os, subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")
GRACE_MIN = 5


def minutes_late(due_ct, now_ct=None):
    now_ct = now_ct or datetime.now(CT)
    return int((now_ct - due_ct).total_seconds() // 60)


def notify(robot, due_ct, what, now_ct=None, push=True):
    """robot: short name; due_ct: when it should have been running (datetime, CT); what: what is missing meanwhile."""
    now_ct = now_ct or datetime.now(CT)
    late = minutes_late(due_ct, now_ct)
    if late < GRACE_MIN:
        return None
    os.makedirs(os.path.join(HERE, "hq", "outbox"), exist_ok=True)
    tag = f"{robot.lower().replace(' ', '-')}-{due_ct:%H%M}"
    path = os.path.join("hq", "outbox", f"ceo-desk__{now_ct:%Y%m%d-%H%M}-late-{tag}.md")
    msg = (f"⚠️ LATE: {robot} started at {now_ct:%H:%M} CT, {late} min after its {due_ct:%H:%M} CT start.\n"
           f"Missing until now: {what}.\n"
           f"Cause: GitHub started the robot late. ARCOS opens no new trades while its data is stale.")
    with open(os.path.join(HERE, path), "w") as f:
        f.write(msg + "\n")
    print(msg)
    if push:
        subprocess.run(["bash", ".github/push.sh", f"Late notice: {robot}", path], cwd=HERE, check=False)
    return msg
