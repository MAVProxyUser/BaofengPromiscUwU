#!/usr/bin/env python3
"""Resumable, operator-confirmed UwU/Moan/Groan walk over pristine stock images."""
import argparse,datetime,fcntl,hashlib,json,os,re,subprocess,sys,time
from pathlib import Path
from fetch_stock_images import ROOT,CATALOG,verify
from test_stock_radios import flash_input
from bench_stock_control import Sender,cps_exchange,stock_ptt

CASES=('uwu','moan','groan')
QUESTIONS={'uwu':'Did you hear all five UwU voice clips on the target?',
 'moan':'Does the target UI remain frozen when you press Menu or an arrow?',
 'groan':'Are the target red and green LEDs alternating continuously?'}
BUSY=('meow_state','moan_req','moan_voice_state','auto_pending','auto_resume')
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def newest_first(rows):
    return sorted(rows,key=lambda r:(int(r['version'].rsplit('.',1)[1]),r['version']),reverse=True)
def family_rows(rows,family):
    if family=='standard':return [r for r in rows if not r['version'].startswith(('DM32.NRF.','DM32.NRFB.'))]
    if family=='mainline':return [r for r in rows if r['version'].startswith('DM32.01.01.')]
    if family=='all':return list(rows)
    raise ValueError('Unknown firmware family: '+str(family))
def start_rows(rows,start):
    name=start if start.startswith('DM32.') else 'DM32.'+start
    for i,row in enumerate(rows):
        if row['version']==name:return rows[i:]
    raise ValueError('Starting version is not in the selected firmware family: '+start)
def choose_rows(a,rows,audit):
    prior=[e for e in audit.events if e['event']=='firmware_selection']
    default=prior[-1]['family'] if prior else ('standard' if a.versions==['all'] else 'all')
    family=a.family or audit.ask('Firmware set: standard hides NRF/NRFB; mainline keeps only DM32.01.01.*; all includes every variant.',('standard','mainline','all'),default=default)
    selected=newest_first(family_rows(rows,family))
    if not selected:raise ValueError('No images remain in the chosen firmware family')
    if a.start_at:selected=start_rows(selected,a.start_at)
    else:
        print('\nChoose where the backward walk should begin:',flush=True)
        for i,row in enumerate(selected,1):print(f'  {i:2d}. {row["version"]}',flush=True)
        previous=prior[-1]['start_at'] if prior and prior[-1]['family']==family else None
        default_index=next((str(i) for i,r in enumerate(selected,1) if r['version']==previous),'1')
        number=audit.ask('Starting firmware number',tuple(str(i) for i in range(1,len(selected)+1)),default=default_index)
        selected=selected[int(number)-1:]
    audit.event('firmware_selection',family=family,start_at=selected[0]['version'],versions=[r['version'] for r in selected])
    print('Selected:',selected[0]['version'],'through',selected[-1]['version'],'('+str(len(selected))+' images)',flush=True)
    return selected
def tx_summary(timeline):
    active=[s for s in timeline if s.get('core',{}).get('state')=='tx']
    fields=('dmr.cc','dmr.ts','dmr.target_id','dmr.target_private','dmr.tx_error')
    return {'tx_observed':bool(active),'frequencies':sorted({s['core'].get('tx_hz') for s in active if s['core'].get('tx_hz')}),
            'dmr':{key:sorted({s.get('dmr',{}).get(key) for s in timeline if s.get('dmr',{}).get(key) is not None}) for key in fields},
            'max_voice_blocks':max((int(s.get('dmr',{}).get('voice.tx_mic_blocks','0')) for s in timeline),default=0)}
def atomic_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.new')
    with tmp.open('w') as f:json.dump(value,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)
def exclusions(events):
    current={}
    for event in events:
        if event['event']=='firmware_excluded':current[event['stock_sha256']]=event
        elif event['event']=='firmware_included':current.pop(event['stock_sha256'],None)
    return current

class Audit:
    def __init__(self,out):
        self.out=out;out.mkdir(parents=True,exist_ok=True);self.path=out/'audit.jsonl';self.events=[]
        if self.path.exists():
            with self.path.open('rb+') as f:
                while True:
                    start=f.tell();line=f.readline()
                    if not line:break
                    if not line.endswith(b'\n'):
                        tail=f.read();recovery=out/('interrupted-tail-'+str(time.time_ns())+'.bin');recovery.write_bytes(line+tail);f.truncate(start);f.flush();os.fsync(f.fileno());break
                    self.events.append(json.loads(line))
        self.snapshot()
    def snapshot(self):
        atomic_json(self.out/'matrix.json',{'updated_utc':stamp(),'events':len(self.events),
            'observations':[e for e in self.events if e['event']=='observation'],
            'completed_cases':[e for e in self.events if e['event']=='case_complete'],
            'excluded_firmware':list(exclusions(self.events).values())})
    def event(self,event,**fields):
        item={'sequence':len(self.events)+1,'time_utc':stamp(),'event':event,**fields}
        with self.path.open('a') as f:f.write(json.dumps(item,sort_keys=True)+'\n');f.flush();os.fsync(f.fileno())
        self.events.append(item);self.snapshot();return item
    def ask(self,question,choices,context=None,default=None):
        context=context or {};self.event('prompt',question=question,choices=list(choices),default=default,**context)
        while True:
            raw=input(question+'\n['+'/'.join(choices)+'/stop]'+(' (Enter = '+default+')' if default else '')+' > ').strip()
            answer=raw or default or ''
            self.event('answer',question=question,answer=raw,effective_answer=answer,**context)
            if answer.lower()=='stop':raise KeyboardInterrupt
            if answer.lower() in choices:return answer.lower()
            if answer in choices:return answer
            print('Please enter one of the displayed answers. Nothing has advanced.',flush=True)
    def yes(self,question,context=None):
        while self.ask(question,('yes','no'),context)!='yes':
            print('Paused. Make the radio ready, then answer yes; stop exits safely.',flush=True)

class Burndown:
    def __init__(self,a,rows,audit,expected):self.a=a;self.rows=rows;self.log=audit;self.expected=expected
    def context(self,row,case=None):
        return {'version':row['version'],'stock_sha256':row['sha256'],'sender_build':self.expected,**({'case':case} if case else {})}
    def sender(self):return Sender(self.a.sender_port,self.a.source,self.a.elf)
    def checked_sender(self):
        d=self.sender()
        try:
            actual=d.d.version().get('git')
            if actual!=self.expected:raise RuntimeError('Sender is '+str(actual)+'; expected '+self.expected)
            return d
        except BaseException:d.close();raise
    def flash(self,path,port,dest,context):
        self.log.event('flash_start',image_sha256=sha(path),port=port,**context)
        with dest.open('a') as f:
            rc=subprocess.run([sys.executable,str(ROOT/'build/release/serial-flasher/serial_loader.py'),'--model','dm32',str(path),'--port',port,'--yes'],stdout=f,stderr=subprocess.STDOUT).returncode
        self.log.event('flash_end',returncode=rc,log=str(dest),**context)
        if rc:raise RuntimeError('Flasher failed; see '+str(dest))
    def ensure_sender(self):
        try:
            d=self.checked_sender()
            try:d.auto(False);d.scan(False);self.log.event('sender_identified',state=d.state())
            finally:d.close()
            return
        except Exception as exc:self.log.event('sender_unavailable',error=str(exc));print(exc,flush=True)
        self.log.yes('Put only the SENDER on '+self.a.sender_port+' into update mode (PTT + SK1, steady green LED). Install the packaged QEMU-validated sender?')
        image=ROOT/'build/release/baofeng-promiscuwu-moan-dm32-049.bin';manifest=json.loads((ROOT/'build/release/manifest.json').read_text())
        assert sha(image)==manifest['vendor_image']['sha256']
        self.flash(image,self.a.sender_port,self.log.out/'sender-flash.log',{'role':'sender'})
        self.log.yes('Power the sender on normally. Is its PromiscUwU heard screen responsive?')
        d=self.checked_sender()
        try:d.auto(False);d.scan(False);self.log.event('sender_identified',state=d.state())
        finally:d.close()
    def idle(self,d,timeout=110):
        end=time.monotonic()+timeout;timeline=[];active=False
        while True:
            s=d.state();timeline.append(s);busy=any(s['state'][k] for k in BUSY);active|=busy
            if not busy:return {'active_observed':active,'timeline':timeline}
            if time.monotonic()>=end:raise RuntimeError('Sender did not become idle')
            time.sleep(.5)
    def reset_sender(self,ctx):
        try:
            d=self.checked_sender()
            try:d.auto(False);d.scan(False);self.idle(d);before=d.d.version();reply=d.reboot()
            finally:d.close()
            self.log.event('sender_reset',before=before,reply=reply,**ctx);time.sleep(5)
            d=self.checked_sender()
            try:
                now=d.d.version()
                if int(now['uptime_ms'])>=int(before['uptime_ms']):raise RuntimeError('Reboot uptime did not decrease')
                d.auto(False);d.scan(False)
            finally:d.close()
        except Exception as exc:
            self.log.event('sender_reset_unavailable',error=str(exc),**ctx)
            self.log.yes('Power-cycle the SENDER normally. Is its heard screen responsive?',ctx)
            d=self.checked_sender()
            try:d.auto(False);d.scan(False)
            finally:d.close()
    def reset_target(self,ctx):
        try:r=cps_exchange(self.a.receiver_port)
        except Exception as exc:r={'ack':False,'error':str(exc)}
        self.log.event('target_program_reset',response=r,**ctx);time.sleep(5)
        self.log.yes('Is the TARGET back at its normal responsive screen on '+str(self.a.frequency)+' Hz, ID '+str(self.a.station)+', CC '+str(self.a.cc)+', TS '+str(self.a.timeslot)+'? If frozen or in PC PROGRAM, power-cycle it first.',ctx)
    def one_case(self,row,case,run):
        ctx=self.context(row,case);self.log.yes('Prepare '+row['version']+' / '+case+'. Reconnect both Digirig radio plugs for CPS/PTT. Reset both radios now?',ctx)
        self.reset_sender(ctx);self.reset_target(ctx);d=self.checked_sender()
        try:
            d.limit();d.auto(False);identity=d.distinct_source(self.a.station)
            if case=='groan':
                names=re.findall(r'"(DM32[^" ]+)"',(ROOT/'overlay/core/radio/groan_records.h').read_text().splitlines()[2]);d.groan_version(names.index(row['version']))
            d.scan(True);self.log.event('sender_prepared',state=d.state(),source_identity=identity,**ctx)
            self.log.yes('Key the stock TARGET for eight seconds so the sender can learn it?',ctx)
            self.log.event('target_ptt_start',seconds=8,**ctx);stock_ptt(self.a.receiver_port,8);self.log.event('target_ptt_end',**ctx)
            end=time.monotonic()+15
            while not d.heard(self.a.station) and time.monotonic()<end:time.sleep(.3)
            if not d.heard(self.a.station):raise RuntimeError('Expected target was not heard; no payload sent')
            values=d.prepare_heard(case,self.a.station,self.a.frequency,self.a.cc,self.a.timeslot)
            d.screenshot(run/'ready-to-send.png');self.log.event('heard_target',settings=list(values),**ctx)
            detail='Station '+str(values[3])+', '+str(values[0])+' Hz, CC '+str(values[1])+', TS '+str(values[2])+', voice talkgroup '+str(values[4])+'.'
            if case=='uwu':
                route=self.log.ask('The target Digirig plug can divert its built-in speaker. Listen through the Digirig USB audio input, or remove only the target radio-side plug for its speaker. Which listening path is ready?',('speaker','digirig'),ctx)
                self.log.event('audio_listening_route',route=route,**ctx)
                detail+=' Check that the target accepts this group and its selected audio output is audible.'
            self.log.yes(detail+' Send ONE finite '+case.upper()+' batch?',ctx)
            self.log.event('send_start',**ctx);d.fire_prepared();first=d.state();time.sleep(1)
            done=self.idle(d);done['active_observed']|=any(first['state'][k] for k in BUSY);done['timeline'].insert(0,first)
            atomic_json(run/'sender-timeline.json',done);d.auto(False);d.scan(False);d.screenshot(run/'after.png')
            self.log.event('send_end',active_observed=done['active_observed'],tx_summary=tx_summary(done['timeline']),**ctx)
        finally:d.close()
        answer=self.log.ask(QUESTIONS[case],('yes','no'),ctx)
        result=self.log.event('observation',answer=answer,passed=answer=='yes',verdict_basis='operator observation on pristine stock',receiver_memory_writes=False,**ctx)
        atomic_json(run/'result.json',result)
        # Never issue PROGRAM until the operator has observed the effect.
        if case=='moan':
            try:r=cps_exchange(self.a.receiver_port)
            except Exception as exc:r={'ack':False,'error':str(exc)}
            self.log.event('post_moan_program',response=r,interpretation='potentially resetting liveness/recovery probe',**ctx)
        return answer=='yes'
    def complete(self,ctx):return any(e['event']=='case_complete' and all(e.get(k)==v for k,v in ctx.items()) for e in self.log.events)
    def approve_firmware(self,row):
        ctx=self.context(row)
        while True:
            answer=self.log.ask('NEXT: '+row['version']+'. Confirm hardware compatibility and put only the TARGET into update mode (PTT + SK1, steady green LED). Ready to flash? Choose incompatible to exclude this variant from this target.',('yes','no','incompatible'),ctx)
            if answer=='yes':
                if row['sha256'] in exclusions(self.log.events):self.log.event('firmware_included',**ctx)
                return True
            if answer=='incompatible':
                self.log.event('firmware_excluded',status='incompatible',reason='operator declared incompatible with this target hardware',action='skip remaining tests',new_flash_performed=False,**ctx)
                print('Recorded INCOMPATIBLE; no flash or payload test will run for this variant.',flush=True)
                return False
            print('Not ready. No action taken; choose yes when ready, incompatible to exclude, or stop.',flush=True)
    def run(self):
        self.log.yes('Confirm roles: SENDER '+self.a.sender_port+'; pristine-stock TARGET '+self.a.receiver_port+'. Both are your conducted bench radios. Is this correct?')
        self.ensure_sender()
        for row in self.rows:
            ctx=self.context(row)
            if row['sha256'] in exclusions(self.log.events) and not self.a.retry_incompatible:continue
            if all(self.complete(self.context(row,c)) for c in CASES):continue
            stock=self.a.stock_dir/row['file'];assert verify(stock.read_bytes(),row)
            dest=self.log.out/row['file'][:-4];dest.mkdir(exist_ok=True)
            if not self.approve_firmware(row):continue
            image,receipt=flash_input(row,stock,dest,False)
            self.flash(image,self.a.receiver_port,dest/'flash.log',ctx);self.log.event('flash_image',receipt=receipt,**ctx)
            self.log.yes('Power the target on normally and open its version/About screen. Is it ready for version confirmation?',ctx)
            self.log.ask('Type the exact displayed stock version. Expected '+row['version'],(row['version'],row['version'].removeprefix('DM32.')),ctx)
            for case in CASES:
                context=self.context(row,case)
                if self.complete(context):continue
                while True:
                    number=1+sum(e['event']=='case_start' and all(e.get(k)==v for k,v in context.items()) for e in self.log.events)
                    run=dest/(case+'-%03d'%number);run.mkdir(exist_ok=True);self.log.event('case_start',attempt=number,**context)
                    try:passed=self.one_case(row,case,run)
                    except (KeyboardInterrupt,EOFError):raise
                    except Exception as exc:
                        self.log.event('case_error',error=str(exc),**context);print('Stopped case:',exc,flush=True)
                        if self.log.ask('Retry this case after correcting the problem?',('yes','no'),context)=='yes':continue
                        raise KeyboardInterrupt
                    if passed:self.log.event('case_complete',passed=True,**context);break
                    action=self.log.ask('The observation is FAIL. Retry it, or explicitly continue with this failure recorded?',('retry','continue'),context)
                    if action=='retry':continue
                    self.log.event('case_complete',passed=False,operator_authorized_continue=True,**context);break
            self.log.event('firmware_complete',**ctx)
        self.log.event('burndown_complete');print('Burndown complete:',self.log.out/'matrix.json',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sender-port');p.add_argument('--receiver-port');p.add_argument('--allow-rf',action='store_true')
    p.add_argument('--source',type=Path,default=ROOT/'build/burndown-source');p.add_argument('--elf',type=Path,default=ROOT/'build/release/baofeng-promiscuwu.elf')
    p.add_argument('--regression',type=Path,default=ROOT/'build/release/qemu-proof/release-regression/matrix.json')
    p.add_argument('--stock-dir',type=Path,default=ROOT/'build/release/standalone/stock-images');p.add_argument('--versions',nargs='+',default=['all'])
    family=p.add_mutually_exclusive_group();family.add_argument('--family',choices=['standard','mainline','all']);family.add_argument('--hide-nrf',dest='family',action='store_const',const='standard');family.add_argument('--include-nrf',dest='family',action='store_const',const='all')
    p.add_argument('--start-at',help='Begin at this exact version and walk backward within the selected family')
    p.add_argument('--frequency',type=int,choices=[144125000,145525000],default=145525000);p.add_argument('--station',type=int,default=123)
    p.add_argument('--cc',type=int,choices=range(16),default=1);p.add_argument('--timeslot',type=int,choices=[1,2],default=1)
    p.add_argument('--out',type=Path,default=ROOT/'build/final-radio-burndown');p.add_argument('--list',action='store_true');p.add_argument('--ports',action='store_true');p.add_argument('--status',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--retry-incompatible',action='store_true',help='Ask again about variants previously excluded for this target');a=p.parse_args()
    if a.ports:
        from serial.tools.list_ports import comports
        for port in sorted(comports(),key=lambda x:x.device):print(port.device,'serial='+str(port.serial_number),port.description)
        return 0
    allrows=json.loads(CATALOG.read_text())['images'];rows=newest_first(allrows if a.versions==['all'] else [r for r in allrows if r['version'] in a.versions])
    if not rows or (a.versions!=['all'] and {r['version'] for r in rows}!=set(a.versions)):p.error('Unknown stock version')
    if a.list:
        rows=newest_first(family_rows(rows,a.family or ('standard' if a.versions==['all'] else 'all')))
        if a.start_at:
            try:rows=start_rows(rows,a.start_at)
            except ValueError as exc:p.error(str(exc))
        for r in rows:print(r['version'],r['sha256'])
        return 0
    if a.status:
        path=a.out/'matrix.json';print(path.read_text() if path.exists() else 'No burndown started.');return 0
    if not a.allow_rf or not a.sender_port or not a.receiver_port or a.sender_port==a.receiver_port:p.error('Distinct sender/receiver ports and --allow-rf are required')
    if not 0<a.station<=0xffffff:p.error('Station ID must be 1..16777215')
    if (a.out/'audit.jsonl').exists() and not a.resume:p.error('Audit already exists; use --resume to preserve and continue it')
    a.out.mkdir(parents=True,exist_ok=True)
    lock=(a.out/'run.lock').open('a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:p.error('Another burndown process already owns this audit directory')
    audit=Audit(a.out)
    try:
        rows=choose_rows(a,rows,audit)
        matrix=json.loads(a.regression.read_text());expected=set()
        for r in rows:
            if not verify((a.stock_dir/r['file']).read_bytes(),r):raise ValueError('Stock image hash mismatch: '+r['file'])
            for case in ('moan','groan','uwu-moan','uwu-groan','auto-moan'):
                matches=[q for q in matrix if q.get('stock_sha256')==r['sha256'] and q.get('case')==case and q.get('passed')]
                if len(matches)!=1:raise ValueError('Current QEMU proof missing: '+r['version']+' '+case)
                expected.add(matches[0]['result']['sender_version']['git'])
        if len(expected)!=1:raise ValueError('QEMU proof mixes sender versions')
        from prepare_upstream import prepare
        a.source=prepare(a.source)
        session={'sender_build':next(iter(expected)),'sender_port':a.sender_port,'receiver_port':a.receiver_port,'frequency':a.frequency,'station':a.station,'cc':a.cc,'timeslot':a.timeslot}
        previous=[e for e in audit.events if e['event']=='session']
        if previous and any(previous[0].get(k)!=v for k,v in session.items() if k not in ('sender_port','receiver_port')):raise ValueError('Session identity/settings changed; use a new --out')
        if previous and any(previous[-1].get(k)!=session[k] for k in ('sender_port','receiver_port')):
            audit.yes('Serial paths changed. Confirm the NEW roles: sender '+a.sender_port+'; target '+a.receiver_port+'. Is this mapping correct?')
        audit.event('session',versions=[r['version'] for r in rows],**session)
        Burndown(a,rows,audit,session['sender_build']).run()
    except (KeyboardInterrupt,EOFError):audit.event('paused');print('\nPaused. Resume with the same command plus --resume.',flush=True);return 130
    except Exception as exc:audit.event('fatal_error',error=str(exc));raise
    return 0
if __name__=='__main__':raise SystemExit(main())
