#!/usr/bin/env python3
"""Compile and exercise the exact shuffle helper used by the firmware."""
import subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
code=r'''
#include <assert.h>
#define CODEPLUG_ZONE_MAX 80
#include "promisc_scan.h"
static bool enabled(uint16_t i,void *p){return !p || i!=*(uint16_t*)p;}
int main(void){
 promisc_scan_t s;promisc_scan_begin(&s,12345,0);unsigned first[16],different=0;
 for(unsigned pass=0;pass<12;pass++){
  unsigned mask=0;
  for(unsigned j=0;j<16;j++){int n=promisc_scan_next(&s,16,enabled,0);assert(n>=0&&n<16);assert(!(mask&(1u<<n)));mask|=1u<<n;if(!pass)first[j]=n;else different+=first[j]!=(unsigned)n;}
  assert(mask==65535);
 }
 assert(different>60);
 uint16_t disabled=5;promisc_scan_begin(&s,37,0);unsigned mask=0;
 for(unsigned j=0;j<15;j++){int n=promisc_scan_next(&s,16,enabled,&disabled);assert(n!=5&&n>=0);assert(!(mask&(1u<<n)));mask|=1u<<n;}
 assert(mask==(65535u&~(1u<<5)));
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d);(p/'test.c').write_text(code)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-I',str(root/'overlay/core/radio'),str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
print('12 complete shuffled passes, no omissions/duplicates; disabled-position handling: PASS')
