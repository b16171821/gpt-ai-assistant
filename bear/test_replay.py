import unittest
from collections import Counter
from replay import terms, POLICIES,intraday,metric,periods,choose,year,enough,assess
from test_simulator import frame,DUAL,STANDARD

class Research(unittest.TestCase):
    def test_next_open_protection(self):
        policy=POLICIES['stock'][3]
        self.assertIsNone(terms(policy,50,50,False))
        t=terms(policy,50,51,False)
        self.assertEqual((t['lo'],t['hi'],t['stop'],t['target']),(50.4,52,52.6,49.75))
        alt=terms(POLICIES['etf'][0],11.27,11.27,True)
        self.assertTrue(alt['stop']<11.27<alt['target'])
        self.assertEqual(alt['lo'],11.16)
    def test_daily_conservative(self):
        f=frame(DUAL,STANDARD)
        setup=dict(i=0,stop=41.,target=39.,lo=39.,hi=40.,hold=0)
        a=intraday(f,[setup],'1000.TW',False,Counter())[0]
        self.assertEqual((a['exit'],a['reason']),(41.,'stop'))
        self.assertLess(a['net'],-1000)
        f=frame(STANDARD)
        t=intraday(f,[setup],'1000.TW',False,Counter())[0]
        self.assertEqual(t['reason'],'close')
        self.assertLess(t['ret'],0)
        f.loc[1,'dividends']=.01
        self.assertEqual(intraday(f,[setup],'1000.TW',False,Counter()),[])
    def test_cutoff_and_stress(self):
        self.assertEqual(year('2024-12-23'),2025)
        t=dict(signal_date='2024-12-21',entry_date='2024-12-22',exit_date='2024-12-24',
               net=100,ret=1,slippage=10,lots=1,entry=10)
        p=periods([t])
        self.assertEqual(p['full']['stress'],.8)
        self.assertEqual(p['full']['n'],1)
        self.assertEqual(p['test']['n']+p['validation']['n'],0)
        self.assertTrue(assess(p))
        self.assertFalse(enough(p['full']))
        self.assertIsNone(choose({'x':p['full']}))
    def test_no_simultaneous_positions(self):
        t=dict(entry_date='2024-11-01',exit_date='2024-11-04',net=500,ret=1,slippage=6,lots=1,entry=50)
        m=metric([t,t,t],1)
        self.assertEqual((m['book_n'],m['n'],m['days']),(1,3,1))
        self.assertEqual(m['years'],1)
