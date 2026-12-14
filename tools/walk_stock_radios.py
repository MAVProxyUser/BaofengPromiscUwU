#!/usr/bin/env python3
"""Operator-gated, real-PTT stock firmware regression. Stops at every uncertainty."""
import argparse,datetime,json,re,struct,subprocess,sys,time
from pathlib import Path
from fetch_stock_images import ROOT,CATALOG,verify,fetch_one
from test_stock_radios import flash_input
from test_hardware_stock_matrix import write_json
from bench_stock_control import Sender,cps_exchange,stock_ptt

CASES=['moan','groan','uwu-moan','uwu-groan','auto-moan']
def gate(message,word='ready'):
    while True:
        answer=input(message+'\nType '+repr(word)+' to continue, or stop: ').strip()
        if answer==word:return
        if answer.lower()=='stop':raise SystemExit('Stopped at operator request')
        print('Waiting; no action taken.',flush=True)

def open_sender(a):return Sender(a.sender_port,a.source,a.elf)
def reset_sender(a):
    while True:
        try:
            d=open_sender(a)
            try:
                d.auto(False);d.scan(False);deadline=time.monotonic()+100
                while True:
                    before=d.state();v=before['state']
                    if not any(v[k] for k in ('moan_req','moan_voice_state','auto_pending','auto_resume')):break
                    if time.monotonic()>deadline:raise RuntimeError('sender did not become idle')
                    time.sleep(.5)
                reply=d.reboot()
            finally:d.close()
            break
        except Exception as exc:
            print('Sender reset unavailable:',exc,flush=True)
            gate('Power-cycle the sender normally. Confirm its heard screen is responsive.')
    deadline=time.monotonic()+20
    while True:
        try:
            d=open_sender(a);after=d.state();d.close()
            if int(after['version']['uptime_ms'])<int(before['version']['uptime_ms']):return {'before':before,'reply':reply,'after':after}
        except Exception:pass
        if time.monotonic()>deadline:
            gate('The sender did not return after its software reset. Power-cycle it normally.');deadline=time.monotonic()+20
        time.sleep(.5)

def baseline(a):
    while True:
        r=cps_exchange(a.receiver_port)
        if r['ack']:time.sleep(5);return r
        gate('The stock receiver did not acknowledge PROGRAM. Power-cycle it, reseat its Digirig, and restore the stated bench channel.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--regression',type=Path,required=True);p.add_argument('--versions',nargs='+',default=['all']);p.add_argument('--cases',nargs='+',choices=CASES,default=CASES)
    p.add_argument('--source',type=Path,default=ROOT/'build/upstream-fixed');p.add_argument('--elf',type=Path,default=ROOT/'build/release/baofeng-promiscuwu.elf')
    p.add_argument('--sender-port',required=True);p.add_argument('--receiver-port',required=True);p.add_argument('--allow-rf',action='store_true');p.add_argument('--frequency',type=int,choices=[144125000,145525000],default=145525000)
    p.add_argument('--station',type=int,default=123);p.add_argument('--cc',type=int,choices=range(16),default=1);p.add_argument('--timeslot',type=int,choices=[1,2],default=1)
    p.add_argument('--stock-dir',type=Path,default=ROOT/'build/release/standalone/stock-images');p.add_argument('--out',type=Path,default=ROOT/'build/physical-release-walk');p.add_argument('--fetch',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--already-flashed',action='store_true');a=p.parse_args()
    if a.sender_port==a.receiver_port:p.error('The two radios need distinct serial ports')
    if not a.allow_rf:p.error('Physical PTT and payload tests require --allow-rf')
    if not 0<a.station<=0xffffff:p.error('Station ID must be 1..16777215')
    allrows=json.loads(CATALOG.read_text())['images'];rows=allrows if a.versions==['all'] else [r for r in allrows if r['version'] in a.versions]
    if not rows or (a.versions!=['all'] and set(a.versions)!={r['version'] for r in rows}):p.error('Unknown version')
    if a.already_flashed and len(rows)!=1:p.error('--already-flashed requires one exact version')
    matrix=json.loads(a.regression.read_text())
    expected_versions=set()
    for row in rows:
        for case in CASES:
            proofs=[q for q in matrix if q.get('stock_sha256')==row['sha256'] and q.get('case')==case and q.get('passed')]
            if len(proofs)!=1:p.error('Fresh complete QEMU proof missing: '+row['version']+' '+case)
            expected_versions.add(proofs[0]['result']['sender_version']['git'])
    if len(expected_versions)!=1:p.error('Regression mixes sender builds')
    expected_sender=expected_versions.pop()
    groan_versions=re.findall(r'"(DM32[^" ]+)"',(ROOT/'overlay/core/radio/groan_records.h').read_text().splitlines()[2])
    a.out.mkdir(parents=True,exist_ok=True);index=a.out/'matrix.json'
    if index.exists() and not a.resume:p.error('Existing physical walk; use --resume or a new --out')
    results=json.loads(index.read_text()) if index.exists() else []
    for row in rows:
        stock=a.stock_dir/row['file'];dest=a.out/row['file'][:-4];dest.mkdir(exist_ok=True)
        completed={r['case'] for r in results if r.get('passed') and r.get('stock_sha256')==row['sha256'] and r.get('sender_build')==expected_sender} if a.resume else set()
        if set(a.cases)<=completed:continue
        if a.fetch:fetch_one(row,a.stock_dir,ROOT/'build/vendor-downloads')
        if not verify(stock.read_bytes(),row):raise ValueError('Stock image hash differs')
        if not a.already_flashed:
            flash,extraction=flash_input(row,stock,dest,a.fetch)
            gate('Next receiver: '+row['version']+'. Verify hardware-family compatibility, then enter update mode with PTT + SK1.',row['version'])
            with (dest/'flash.log').open('w') as log:subprocess.run([sys.executable,str(ROOT/'build/release/serial-flasher/serial_loader.py'),'--model','dm32',str(flash),'--port',a.receiver_port,'--yes'],stdout=log,stderr=subprocess.STDOUT,check=True)
            write_json(dest/'flash.json',extraction)
        for case in a.cases:
            if case in completed:continue
            attempt=max([int(q.name.rsplit('-',1)[1]) for q in dest.glob(case+'-*') if q.is_dir() and q.name.rsplit('-',1)[1].isdigit()]+[0])
            while True:
                attempt+=1;run=dest/(case+'-%02d'%attempt);run.mkdir(exist_ok=False)
                gate('Prepare '+row['version']+' / '+case+'. Confirm the receiver version, normal responsive screen, '+str(a.frequency)+' Hz, ID '+str(a.station)+', CC '+str(a.cc)+', TS '+str(a.timeslot)+'. The next step resets both radios.')
                result={'version':row['version'],'stock_sha256':row['sha256'],'sender_build':expected_sender,'case':case,'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'sender_reset':reset_sender(a),'baseline_cps':baseline(a),'receiver_memory_writes':False}
                write_json(run/'result.json',result)
                d=open_sender(a)
                try:
                    if d.d.version().get('git')!=expected_sender:raise RuntimeError('Physical sender differs from the freshly tested build')
                    d.limit();d.auto(False);result['source_identity']=d.distinct_source(a.station)
                    if 'groan' in case:d.groan_version(groan_versions.index(row['version']))
                    if case=='auto-moan':d.auto(True)
                    d.scan(True);result['before']=d.state();d.screenshot(run/'before.png');write_json(run/'result.json',result)
                    gate('Ready to key the STOCK target for eight seconds so the scanning sender can hear it'+(' and automatically respond with Moan?' if case=='auto-moan' else '?'),'ptt')
                    stock_ptt(a.receiver_port,8)
                    deadline=time.monotonic()+15
                    while not d.heard(a.station) and time.monotonic()<deadline:time.sleep(.3)
                    if not d.heard(a.station):
                        result['heard']=False;result['after']=d.state();write_json(run/'result.json',result)
                        gate('The expected station was not learned. No manual payload was sent. Check the RF path/channel and approve a fresh attempt.','retry');continue
                    result['heard']=True
                    if case!='auto-moan':
                        result['learned_settings']=d.prepare_heard(case,a.station,a.frequency,a.cc,a.timeslot);d.screenshot(run/'ready-to-send.png');write_json(run/'result.json',result)
                        gate('The heard ID, frequency, color code and slot match. Send one finite '+case+' batch?','send');d.fire_prepared()
                    deadline=time.monotonic()+100;active=False;timeline=[]
                    while time.monotonic()<deadline:
                        state=d.state();timeline.append(state);v=state['state'];busy=bool(v['moan_req'] or v['moan_voice_state'] or v['auto_pending'] or v['auto_resume'])
                        active|=busy
                        if active and not busy:break
                        time.sleep(.75)
                    result['sender_active_observed']=active;result['sender_timeline']=timeline;d.auto(False);d.scan(False);d.screenshot(run/'after.png')
                finally:d.close()
                question='Are the red and green LEDs alternating continuously?' if 'groan' in case else 'Does the target UI remain frozen when you press Menu or an arrow?'
                answer=input(question+' [yes/no/uncertain]: ').strip().lower();result['operator_observation']=answer if answer in ('yes','no') else 'uncertain'
                result['post_cps']=cps_exchange(a.receiver_port);time.sleep(5)
                result['passed']=result.get('heard') and result.get('sender_active_observed') and result['operator_observation']=='yes'
                result['verdict_basis']='operator-confirmed physical effect; PROGRAM is a destructive liveness/recovery probe, not an independent execution proof'
                write_json(run/'result.json',result);results.append(result);write_json(a.out/'matrix.json',results)
                if result['passed']:break
                gate('This case is NOT PROVEN. Inspect its logs and reset the receiver as needed. Approve another clean attempt or stop.','retry')
    print('Completed operator-confirmed stock walk:',a.out/'matrix.json')
if __name__=='__main__':main()
