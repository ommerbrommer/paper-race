"""Writes status.json for the phone app from the paper databases, and pushes it to GitHub.

Reads only. Paper money only. status.json holds account names, holdings and dates: no keys,
no tokens, no personal data. `python export.py` writes the file; `--push` also publishes it
when holdings changed or the last publish is over 20 hours old.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "lt-crypto" / "artifacts" / "trader"
PAIRS = ("PAXG/EUR", "BTC/EUR", "ETH/EUR")
ACCOUNTS = (  # id, database, name, what it does, in the race
    ("race-hold", "race.sqlite3", "80/20 hold", "80% gold, 20% crypto, reset every quarter", True),
    ("race-dollar", "race.sqlite3", "Dollar speed", "More crypto when the dollar falls fast", True),
    ("race-profit", "race.sqlite3", "Holder profit", "More crypto when Bitcoin holders' profit trends up", True),
    ("race-team", "race.sqlite3", "Team of 5", "Average of five rules", True),
    ("hold", "paper.sqlite3", "Old hold", "Your first paper account, since 4 December. Not in the race", False),
)
FIRST_SUNDAY = date(2026, 12, 6)
PUBLISH_EVERY = 20 * 3600


def read(path):
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, timeout=30)


def positions(db, account):
    """(start money, [holdings after each moment of trading]) replayed from the ledger."""
    start, held, out = Decimal(0), {}, []
    for at, asset, amount, kind in db.execute(
            "SELECT at, asset, amount, kind FROM ledger WHERE account = ? ORDER BY id", (account,)):
        held[asset] = held.get(asset, Decimal(0)) + Decimal(amount)
        if kind == "deposit":
            start += Decimal(amount)
            continue
        row = {"at": at * 1000, "cash": float(held.get("EUR", 0)), **{p: float(held.get(p, 0)) for p in PAIRS}}
        if out and out[-1]["at"] == row["at"]:
            out[-1] = row
        else:
            out.append(row)
    return float(start), out


def build(data=DATA, now=None):
    now = int(time.time() if now is None else now)
    status = {"made": now * 1000, "first_look": "2027-06-07", "verdict": "2027-12-06", "accounts": [],
              "last_check": None, "missed_weeks": 0}
    for account, file, name, about, race in ACCOUNTS:
        if not (Path(data) / file).exists():
            continue
        db = read(Path(data) / file)
        try:
            start, rows = positions(db, account)
        finally:
            db.close()
        if rows:
            status["accounts"].append({"id": account, "name": name, "about": about, "race": race,
                                       "start": start, "positions": rows})
    db = read(Path(data) / "paper.sqlite3")
    try:
        status["prices"] = {pair: float(bid) for pair, bid in db.execute("SELECT pair, bid FROM last_quotes")}
    finally:
        db.close()
    if (Path(data) / "race.sqlite3").exists():
        db = read(Path(data) / "race.sqlite3")
        try:
            checks = db.execute("SELECT sunday, ran_at FROM race_checks WHERE account = 'race-hold'").fetchall()
        finally:
            db.close()
        if checks:
            status["last_check"] = max(at for _, at in checks) * 1000
            judged = {sunday for sunday, _ in checks}
            day, today = FIRST_SUNDAY, datetime.fromtimestamp(now, timezone.utc).date()
            while day + timedelta(days=7) < today:  # the running week still has time
                status["missed_weeks"] += str(day) not in judged
                day += timedelta(days=7)
    return status


def worth_publishing(old, new):
    if not old:
        return True
    same = all(old.get(key) == new[key] for key in ("accounts", "last_check", "missed_weeks"))
    return not same or new["made"] - old.get("made", 0) >= PUBLISH_EVERY * 1000


def git(*args):
    subprocess.run(["git", *args], cwd=HERE, check=True, timeout=120, capture_output=True, text=True)


def main(push):
    target = HERE / "status.json"
    try:
        old = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = None
    new = build()
    if worth_publishing(old, new):
        target.write_text(json.dumps(new, indent=1), encoding="utf-8")
    elif not push:
        return "nothing new"
    if push:
        changed = subprocess.run(["git", "status", "--porcelain", "status.json"], cwd=HERE, capture_output=True,
                                 text=True, timeout=60).stdout.strip()
        if changed:
            git("add", "status.json")
            git("commit", "-m", "Update status", "--", "status.json")
        git("push", "--quiet")  # also sends a commit that an earlier run could not push
    return "published" if push else "written"


if __name__ == "__main__":
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    try:
        print(stamp, main("--push" in sys.argv[1:]))
    except subprocess.CalledProcessError as error:
        print(stamp, "git failed:", (error.stderr or "").strip()[:300])
        sys.exit(1)
    except Exception as error:
        print(stamp, f"failed: {type(error).__name__}: {error}")
        sys.exit(1)
