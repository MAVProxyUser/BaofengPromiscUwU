#!/usr/bin/env python3
"""Verify serial recovery and both captured payloads for every derived receiver."""
import argparse, concurrent.futures, hashlib, json, subprocess, sys, time
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--derived-dir',type=Path,required=True)
    p.add_argument('--groan-matrix',type=Path,required=True)
    p.add_argument('--moan-records',type=Path,required=True)
    p.add_argument('--jobs',type=int,default=2)
    p.add_argument('--wait-seconds',type=int,default=0)
    a=p.parse_args();tools=Path(__file__).resolve().parent
    def run(folder):
        m=json.loads((folder/'manifest.json').read_text())
        q=json.loads((folder/'qemu/result.json').read_text())
        assert q['passed'] and q['application_sha256']==m['application_sha256']
        records=a.groan_matrix/folder.name/'sender-records.bin'
        receipt=records.with_name('result.json');deadline=time.monotonic()+a.wait_seconds
        while not receipt.exists() and time.monotonic()<deadline:time.sleep(1)
        r=json.loads(receipt.read_text());assert r['passed'] and r['stock_receipt']['stock_sha256']==m['stock_sha256']
        assert hashlib.sha256(records.read_bytes()).hexdigest()==r['records_sha256']
        for script,record in [('test_debug_receiver_crash.py',a.moan_records),('test_debug_receiver_groan.py',records)]:
            with (folder/(script+'.log')).open('w') as log:
                subprocess.run([sys.executable,str(tools/script),'--derived',str(folder),'--records',str(record)],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
        c=json.loads((folder/'qemu-crash/result.json').read_text());g=json.loads((folder/'qemu-groan/result.json').read_text())
        assert c['passed'] and g['passed'] and c['application_sha256']==g['application_sha256']==m['application_sha256']
        row={'stock_version':m['stock_version'],'stock_sha256':m['stock_sha256'],'application_sha256':m['application_sha256'],'recovery':True,'moan':True,'groan':True,'passed':True}
        print(m['stock_version'],'PASS',flush=True);return row
    folders=sorted(x for x in a.derived_dir.iterdir() if (x/'manifest.json').exists())
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:rows=list(pool.map(run,folders))
    (a.derived_dir/'qemu-payload-matrix.json').write_text(json.dumps(rows,indent=2)+'\n')
    print(len(rows),'derived receiver images passed',flush=True)

if __name__=='__main__':main()
