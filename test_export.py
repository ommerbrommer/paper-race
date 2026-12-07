import sqlite3, tempfile, unittest
from pathlib import Path
import export
T = 1796684949
class Export(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = Path(d.name)
        for f in ("race.sqlite3", "paper.sqlite3"):
            db = sqlite3.connect(self.d / f); db.execute("CREATE TABLE ledger(id INTEGER PRIMARY KEY, account, at, asset, amount, kind)")
            db.execute("CREATE TABLE last_quotes(pair, bid)"); db.execute("CREATE TABLE race_checks(account, sunday, ran_at)")
            if f[0] == "p": db.execute("INSERT INTO last_quotes VALUES('BTC/EUR','100')")
            else:
                db.executemany("INSERT INTO ledger(account,at,asset,amount,kind) VALUES(?,?,?,?,?)", [("race-hold", T, "EUR", "10000", "deposit"), ("race-hold", T, "EUR", "-2000", "buy"), ("race-hold", T, "BTC/EUR", "20", "buy"), ("race-hold", T, "EUR", "-5", "fee"), ("race-hold", T + 9, "BTC/EUR", "-20", "sell")])
                db.execute("INSERT INTO race_checks VALUES('race-hold','2026-12-06',?)", (T,))
            db.commit(); db.close()
    def test_replays_holdings_and_leaves_out_deposits(self):
        a = export.build(self.d, T)["accounts"]; self.assertEqual(len(a), 1); self.assertEqual(a[0]["start"], 10000)
        self.assertEqual([(p["cash"], p["BTC/EUR"]) for p in a[0]["positions"]], [(7995, 20), (7995, 0)])
    def test_counts_only_finished_missed_weeks(self):
        self.assertEqual([export.build(self.d, T + n * 86400)["missed_weeks"] for n in (0, 12, 14, 21)], [0, 0, 1, 2])
    def test_publishes_on_change_or_after_20_hours(self):
        a = export.build(self.d, T); self.assertTrue(export.worth_publishing(None, a)); self.assertFalse(export.worth_publishing(a, export.build(self.d, T + 3600))); self.assertTrue(export.worth_publishing(a, export.build(self.d, T + 72000))); self.assertTrue(export.worth_publishing({**a, "last_check": 1}, a))
unittest.main()
