"""Unit/integration regression tests for synthetic closing-price paths."""
from pathlib import Path
import subprocess,tempfile,math
import pandas as pd
HERE=Path(__file__).resolve().parent
def test():
 with tempfile.TemporaryDirectory() as t:
  t=Path(t);runner=t/'runner'
  subprocess.run(['g++','-std=c++17','-O2',str(HERE/'deep_bear.cpp'),'-o',str(runner)],check=True)
  # Signal at i0; i1 entry 100; i2 closed 104 => stop 3 crossed.
  # Only next close i3=112 can be used as stop execution, not 103.
  # Other signal i2 must be dropped due to existing position.
  p=[100,100,104,112,90,85,80,80,80,80]
  rows=[f'{len(p)} 1 1 2 1']+[f'{v} {i} 1 1' for i,v in enumerate(p)]
  rows+=['1 0 1 0 0 0 0 0 0 0','1 1 1 1 1 1 1 1 1 1','1 1 1 1 1 1 1 1 1 1']
  ip=t/'input';op=t/'out';ip.write_text('\n'.join(rows)+'\n')
  subprocess.run([str(runner),str(ip),str(op)],check=True)
  d=pd.read_csv(op)
  r=d[(d.entry==0)&(d.target==15)&(d.stop==3)&(d.hold==20)].iloc[0]
  assert r.full_n==1 and abs(r.full_mean-(-12-.7-9*2/365))<1e-7 and r.full_wins==0
  assert abs(r.full_stress-(r.full_mean-.5-3*2/365))<1e-7
  # Bounce mode: confirmation at i1=100, execution at i2=104;
  # i3=112 crosses stop, i4=90 closes, rather than filling at theoretical stop.
  b=d[(d.entry==1)&(d.target==15)&(d.stop==3)&(d.hold==20)].iloc[0]
  assert b.full_n==1 and abs(b.full_mean-(100*(1-90/104)-.7-9*2/365))<1e-7
  assert b.full_wins==1 and abs(b.full_worst-b.full_mean)<1e-7
  assert len(d)==200
 print('synthetic delay, gap, cost, nonoverlap, bounce, and grid-count checks passed')
if __name__=='__main__':test()
