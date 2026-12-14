#!/usr/bin/env python3
"""Check the selected-row marquee's timing, pauses, bounds and wraparound."""
import subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
code=r'''
#include <assert.h>
#include "ui_marquee.h"
int main(void){
 assert(ui_marquee_offset(99999,0)==0);
 for(int d=1;d<650;d++){
  unsigned travel=(unsigned)d*45,period=2400+2*travel;
  assert(ui_marquee_offset(0,d)==0);
  assert(ui_marquee_offset(1199,d)==0);
  assert(ui_marquee_offset(1200+travel,d)==d);
  assert(ui_marquee_offset(2399+travel,d)==d);
  assert(ui_marquee_offset(period,d)==0);
  for(unsigned t=0;t<period;t+=17){int x=ui_marquee_offset(t,d);assert(x>=0&&x<=d);assert(ui_marquee_offset(t+period,d)==x);}
 }
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d);(p/'test.c').write_text(code);subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-I',str(root/'overlay/core/ui'),str(p/'test.c'),'-o',str(p/'test')],check=True);subprocess.run([str(p/'test')],check=True)
print('Marquee endpoints, pauses, bounds and repeated cycles: PASS')
