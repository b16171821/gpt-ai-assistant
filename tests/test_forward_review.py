import unittest
from scripts.update_forward_review import record, advance, update, admissible, apply_cost, legacy_seed, seed, preserve_original_card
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
    def test_cost_long_and_short_and_inverse(self):
        for side in ["long","short","inverse"]:
            r=plan(side)
            price=85 if side=="short" else 115
            r.update(status="TARGET",entry=100,exit=price,entryDate="2026-12-29",exitDate="2026-12-29")
            apply_cost(r)
            self.assertGreater(r["cost"]["total"],0)
            self.assertAlmostEqual(r["netReturnPct"],15-r["cost"]["total"]/1000,places=3)
            self.assertAlmostEqual(r["cost"]["tax"],300 if side=="short" else 115 if side=="inverse" else 345)
            self.assertEqual(r["cost"]["borrow"]>0,side=="short")
    def test_cost_minimum_and_calendar(self):
        r=plan("short");r.update(status="TIMEOUT",entry=10,exit=9,entryDate="2026-12-25",exitDate="2026-12-28")
        apply_cost(r);self.assertEqual(r["cost"]["fee"],40);self.assertEqual(r["cost"]["calendarDays"],4)
        self.assertAlmostEqual(r["cost"]["borrow"],6.58,places=2)
    def test_point_in_time_archive(self):
        dates=["2026-12-24","2026-12-28"]
        self.assertTrue(admissible(dates[0],"2026-12-24T18:00:00+08:00",dates))
        self.assertFalse(admissible(dates[0],"2026-12-28T09:01:00+08:00",dates))
        self.assertFalse(admissible(dates[0],"2026-12-24T13:00:00+08:00",dates))
    def test_three_strategies_next_day_idempotent(self):
        day="2026-12-28";next_day="2026-12-29"
        rows=[plan(side) for side in ["long","short","inverse"]]
        for i,r in enumerate(rows):r["code"]=str(i);r["source"]="archive"
        quotes={next_day:{str(i):bar(100,102,84,90) if r["side"]=="short" else bar(100,116,98,110) for i,r in enumerate(rows)}}
        args=({"stocks":[]},{},{},[day,next_day],quotes,next_day)
        a=update({"records":[]},*args,archived=rows)
        self.assertEqual({r["status"] for r in a["records"]},{"TARGET"})
        self.assertTrue(all(r["netReturnPct"]<r["returnPct"] for r in a["records"]))
        b=update(a,*args,archived=rows)
        self.assertEqual(a,b)
    def test_late_archive_not_counted(self):
        r=plan();r["status"]="ARCHIVE_ONLY"
        out=update({"records":[]},{"stocks":[]},{},{},["2026-12-29"],{"2026-12-29":{"1234":bar(100,102,84,90)}},"2026-12-29",archived=[r])
        self.assertEqual(out["records"][0]["status"],"ARCHIVE_ONLY")
        self.assertNotIn("netReturnPct",out["records"][0])
    def test_short_original_card_immutable_and_archive_backfill(self):
        day="2026-12-24"
        wave={"date":day,"rows":[{"code":"1815","name":"富喬","close":86.9,"pattern":"下降趨勢續跌",
            "rule":"原始規則","stats":{"win_rate":50,"n":8,"wins":4,"mean_ret":2.99},
            "plan":{"key":"W","lo":85.6,"hi":88.2,"stop":90.3,"target":69.6,"hold":20,"gain":17.58,"gainTop":19.98}}]}
        candidate=seed({"stocks":[]},wave,{},day)[0]
        old={k:v for k,v in candidate.items() if k!="originalCard"}
        old["status"]="NO_ENTRY"
        preserve_original_card(old,{**candidate,"target":60})
        self.assertNotIn("originalCard",old)
        preserve_original_card(old,candidate)
        self.assertEqual(old["originalCard"]["winRate"],50)
        self.assertEqual(old["status"],"NO_ENTRY")
        preserve_original_card(old,{**candidate,"originalCard":{"winRate":100}})
        self.assertEqual(old["originalCard"]["winRate"],50)
        out=update({"records":[old]},{"stocks":[]},{},{},["2026-12-28"],{},"2026-12-28")
        self.assertEqual(out["records"][0]["target"],69.6)
        self.assertEqual(out["records"][0]["originalCard"]["sample"],8)
    def test_legacy_requires_original_plan_and_separate_cohort(self):
        d="2026-12-24"
        p={"lo":9,"hi":11,"stop":8,"target":12,"hold":5}
        v={"flags":[True]*4+[False],"market":True,"plan":p}
        raw={"date":d,"etf":{"code":"00632R","close":10,"history":True},"experiments":{"asOf":d,"etf":{"E1":v,"E2":{**v,"plan":None}}}}
        rows=legacy_seed(raw,d,"inverse")
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]["cohort"],"legacy");self.assertEqual(rows[0]["rule"],"legacy-E1")
        self.assertEqual(legacy_seed(raw,"2026-12-28","inverse"),[])
if __name__=="__main__":unittest.main()
