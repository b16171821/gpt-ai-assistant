import numpy as np
import unittest
from short_patterns import detect, plan, net
from shortlist import select
from unittest.mock import patch


class Measured(unittest.TestCase):
    def test_costed_price_bounds(self):
        s=dict(key='D3',level=51,stop=51.5,target=43.2,i=59,hold=7)
        p=plan(s,50.,1)
        self.assertLess(p['lo'],p['hi'])
        self.assertGreaterEqual(p['gain'],3)
        self.assertLess(p['hi'],s['level'])
        self.assertAlmostEqual(net(p['hi'],p['target']),p['gainTop'])
        self.assertGreater(p['gainTop'],p['gain'])
        self.assertLessEqual(p['stop']/p['lo'],1.0400001)
        self.assertIsNone(plan(dict(s,target=49.95),50.,1))
        self.assertIsNone(plan(dict(s,stop=66),50.,1))

    def test_no_peeking_and_rebase(self):
        a=np.array([[50,51,49,50]]*59+[[50,50.3,48,48.5]],float)
        s=next(t for t in detect(a) if t['key']=='D2')
        self.assertAlmostEqual(s['level'],49)
        self.assertAlmostEqual(s['target'],47)
        b=np.vstack([a,[[33,45,28,31]]])
        self.assertEqual([r for r in detect(b) if r['i']==59],detect(a))
        self.assertEqual(plan(s,48.5,1),plan(next(t for t in detect(a/2) if t['key']=='D2'),48.5,2))

    @patch('shortlist.detect')
    def test_filters_and_ties(self,detect_mock):
        from datetime import date,timedelta
        codes=['1001','1002','1003','1004','1005']
        bars=[[str(date(2026,12,23)-timedelta(days=i)),51,52,49,50] for i in reversed(range(60))]
        d=dict(date='2026-12-23',market={'ready':True},stats={'total':5},
            experiments=dict(asOf='2026-12-23',shapeVersion=1,shapeCharts=dict.fromkeys(codes,bars)),
            rows=[dict(code=code,name=code,market='上市',history=True,liquid=True,close=50) for code in codes])
        stats={code:dict(n=n,wins=w,win_rate=100*w/n,mean_ret=r,test={},stress=0) for code,(n,w,r)
            in zip(codes,[(10,6,1),(10,6,1),(10,7,.25),(3,3,1),(10,9,-.2)])}
        h=dict(version=1,stocks=5,stats=stats,from_date='2016-12-23',to_date='2026-12-22')
        detect_mock.side_effect=[[dict(key='D3',level=51,stop=51.5,target=x,i=59,hold=7)] for x in [43,42,44,40,40]]
        self.assertEqual([a['code'] for a in select(d,h)['rows']],['1003','1002','1001'])
        h['to_date']=d['date']
        with self.assertRaises(ValueError):
            select(d,h)

