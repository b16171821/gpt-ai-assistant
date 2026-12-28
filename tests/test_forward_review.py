import unittest
from scripts.update_forward_review import record, advance, update
def plan(side="short"):
    return record(side,"2026-12-28","1234","測試","W","research",99,101,104 if side=="short" else 96,85 if side=="short" else 115,2,100)
def bar(o,h,l,c):
    return dict(open=o,high=h,low=l,close=c)
class ReviewTest(unittest.TestCase):
    def test_short_target(self):
        r=plan();advance(r,"2026-12-29",bar(100,102,84,90));self.assertEqual((r["status"],r["returnPct"]),("TARGET",15))
    def test_both_conservative(self):
        r=plan();advance(r,"2026-12-29",bar(100,105,84,90));self.assertEqual(r["status"],"STOP");self.assertTrue(r["sameDayBoth"])
    def test_open_outside(self):
        r=plan();advance(r,"2026-12-29",bar(98,100,85,90));self.assertEqual(r["status"],"NO_ENTRY");self.assertIsNone(r["returnPct"])
    def test_long_gap(self):
        r=plan("long");advance(r,"2026-12-29",bar(100,103,99,101));advance(r,"2026-12-30",bar(94,99,93,98));self.assertEqual((r["status"],r["exit"]),("STOP",94))
    def test_timeout(self):
        r=plan();advance(r,"2026-12-29",bar(100,102,95,98));advance(r,"2026-12-30",bar(98,101,94,95));self.assertEqual((r["status"],r["returnPct"]),("TIMEOUT",5))
    def test_missing_no_skip(self):
        r=plan();advance(r,"2026-12-29",None);self.assertEqual(r["lastDate"],"2026-12-28");self.assertEqual(r["gapDate"],"2026-12-29")
        out=update({"records":[r]},{"stocks":[]},{},{},["2026-12-29","2026-12-30"],{"2026-12-30":{"1234":bar(100,102,80,90)}},"2026-12-30")
        self.assertEqual(out["records"][0]["status"],"WAIT")
    def test_same_date_no_rewrite(self):
        r=plan();advance(r,"2026-12-28",bar(100,105,80,90));self.assertEqual(r["status"],"WAIT")
if __name__=="__main__":unittest.main()
