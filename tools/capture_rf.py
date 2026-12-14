#!/usr/bin/env python3
"""Receive-only HackRF recording of an authorized DM32 bench channel."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--frequency',type=int,choices=[144125000,145525000],required=True);p.add_argument('--seconds',type=int,default=30);p.add_argument('--serial');p.add_argument('--hackrf-transfer',default=shutil.which('hackrf_transfer') or 'hackrf_transfer');p.add_argument('--out',type=Path,required=True);a=p.parse_args()
if not 1<=a.seconds<=300:p.error('--seconds must be 1..300')
a.out.mkdir(parents=True,exist_ok=False);raw=a.out/'rx.cs8';fs=8000000;center=a.frequency-250000;cmd=[a.hackrf_transfer]+(['-d',a.serial] if a.serial else [])+['-r',str(raw),'-f',str(center),'-s',str(fs),'-b','1750000','-a','0','-p','0','-l','16','-g','24','-n',str(a.seconds*fs),'-B']
with (a.out/'receiver.log').open('w') as f:rc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
h=hashlib.sha256()
with raw.open('rb') as f:
 for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
r={'receiver_command':cmd,'receiver_returncode':rc,'sample_rate':fs,'center_hz':center,'target_hz':a.frequency,'capture_sha256':h.hexdigest(),'capture_bytes':raw.stat().st_size,'format':'signed int8 interleaved I,Q','passed':rc==0 and raw.stat().st_size==2*fs*a.seconds};(a.out/'result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2));raise SystemExit(0 if r['passed'] else 1)
