#!/usr/bin/env python3
"""Compile the firmware's exact Groan-setting functions and test stored names."""
import subprocess,tempfile
from pathlib import Path
r=Path(__file__).resolve().parents[1]
s=(r/'overlay/core/radio/radio_sm.c').read_text()
s=s[s.index('static uint8_t groan_profile='):s.index('static dmrBurst_t moan_bursts')]
code=r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include "groan_records.h"
static struct { uint8_t state; } moan_req;
static char stored[80];static int length=-1;static bool refuse;
static int codeplug_kv_get(uint16_t key,void *p,uint16_t n){assert(key==0x7f01);if(length<0)return -1;memcpy(p,stored,n<length?n:length);return length;}
static bool codeplug_kv_set(uint16_t key,const void *p,uint16_t n){assert(key==0x7f01);if(refuse)return false;memcpy(stored,p,n);length=n;return true;}
'''+s+r'''
int main(void){
 groan_profile_load();assert(groan_profile==10);
 assert(radio_groan_profile_set(7));assert(!strcmp(groan_profile_names[7],stored));
 groan_profile=10;groan_profile_load();assert(groan_profile==7);
 refuse=true;assert(!radio_groan_profile_set(3));assert(groan_profile==7);refuse=false;
 moan_req.state=1;assert(!radio_groan_profile_set(3));moan_req.state=0;
 assert(!radio_groan_profile_set(GROAN_PROFILE_COUNT));
 strcpy(stored,"unknown future firmware");length=strlen(stored);groan_profile=10;groan_profile_load();assert(groan_profile==10);
 length=79;groan_profile_load();assert(groan_profile==10);
}
'''
with tempfile.TemporaryDirectory() as d:
 p=Path(d);(p/'test.c').write_text(code)
 subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-const-variable','-I',str(r/'overlay/core/radio'),str(p/'test.c'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
print('Groan saved version name, reload, invalid value, busy and write failure: PASS')
