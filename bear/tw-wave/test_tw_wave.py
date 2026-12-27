"""Synthetic entry, conservative same-day stop, dividend and fee tests."""
import tempfile,subprocess
from pathlib import Path
import pandas as pd
HERE=Path(__file__).parent
with tempfile.TemporaryDirectory() as t:
 t=Path(t); binaries=t/'engine';inp=t/'input';out=t/'out'
 subprocess.run(['g++','-std=c++17','-O2',str(HERE/'tw_wave.cpp'),'-o',str(binaries)],check=True)
 # Signal at 100; both 15% target and 4% stop on entry day.
 # Stop must win conservative same-bar collision, not profitable target.
 b=[(100,101,99,100,0,1),(100,105,84,90,0,0),(90,92,89,91,0,0)]
 lines=['1 1','1001 3']
 for i,(o,h,l,c,div,mask) in enumerate(b):
  lines.append(f'{i} 1 1 1 {mask} 0 {o} {h} {l} {c} {c} {div} 100000000')
 inp.write_text('\n'.join(lines)+'\n');subprocess.run([str(binaries),str(inp),str(out)],check=True)
 d=pd.read_csv(out)
 r=d[(d.target==15)&(d.stop==4)&(d.hold==20)&(d.env==0)].iloc[0]
 assert r.full_n==1 and r.full_wins==0
 assert abs(r.full_sum-(-4-.1425*2.04-.3-.05*2.04-6/365))<1e-6
 # Ex-date cash dividend paid by short seller and adverse gap.
 b=[(100,101,99,100,0,1),(100,102,99,100,0,0),(108,110,107,109,2,0)]
 lines=['1 1','1001 3']
 for i,(o,h,l,c,div,mask) in enumerate(b):lines.append(f'{i} 1 1 1 {mask} 0 {o} {h} {l} {c} {c} {div} 100000000')
 inp.write_text('\n'.join(lines)+'\n');subprocess.run([str(binaries),str(inp),str(out)],check=True)
 d=pd.read_csv(out);r=d[(d.target==15)&(d.stop==4)&(d.hold==20)&(d.env==0)].iloc[0]
 assert r.full_n==1 and abs(r.full_sum-(-10-.1425*2.08-.3-.05*2.08-6/365))<1e-6
print('Synthetic OHLC collision, adverse gap, dividend, fee tests passed')
