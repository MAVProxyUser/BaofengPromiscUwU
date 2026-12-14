#!/usr/bin/env python3
"""Guided pristine-stock Moan/Groan regression; observations never masquerade as DBG2."""
import argparse,datetime,hashlib,json,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
from fetch_stock_images import CATALOG,ROOT,fetch_one,verify
from test_hardware_stock_matrix import Campaign,write_json
from firmware_scan_core import image

def ask(message,word):
    return input(message+'\nType '+repr(word)+' to continue: ').strip()==word

def saved_proof(row,mode):
    base=ROOT/'build/release/qemu-proof'/('stock-matrix' if mode=='moan' else 'groan-stock-matrix')
    q=json.loads((base/row['file'][:-4]/'result.json').read_text())
    records=base/row['file'][:-4]/'sender-records.bin'
    assert q['passed'] and q['stock_receipt']['stock_sha256']==row['sha256']
    assert hashlib.sha256(records.read_bytes()).hexdigest()==q['records_sha256']
    return {'result':str((base/row['file'][:-4]/'result.json').relative_to(ROOT)),
            'records_sha256':q['records_sha256'],'sender_sha256':q['sender_sha256'],'passed':True}

def flash_input(row,stock,dest,fetch=False):
    """Preserve vendor files; extract only unchanged application bytes from full dumps."""
    im=image(stock)
    if im['format']=='vendor-update':return stock,{'file_sha256':row['sha256'],'format':'original vendor file'}
    if row['version']=='DM32.00.01.048':
        full=json.loads(CATALOG.read_text())['supporting_images'][0]
        folder=ROOT/'build/release/standalone/fixtures'
        if fetch:fetch_one(full,folder,ROOT/'build/vendor-downloads')
        path=folder/full['file']
        if not verify(path.read_bytes(),full):raise ValueError('Full stock dump hash mismatch')
        complete=image(path)
        if complete['body'][:len(im['body'])]!=im['body']:raise ValueError('Full stock prefix differs')
        im=complete
    required=im['startup']['iram_flash']+im['startup']['iram_end']-im['startup']['iram_start']
    if im['base']+len(im['body'])<required:raise ValueError('Truncated image cannot be flashed')
    start=0x300c000-im['base'];end=min(len(im['body']),0x30e8000-im['base']);app=im['body'][start:end]
    sys.path.insert(0,str(ROOT/'build/release/serial-flasher'));import serial_loader
    serial_loader.check_image(app,serial_loader.MODELS['dm32'])
    out=dest/'unmodified-stock-application.bin';out.write_bytes(app)
    return out,{'source_sha256':im['sha256'],'source_format':im['format'],'source_offset':start,'bytes':len(app),'file_sha256':hashlib.sha256(app).hexdigest(),'format':'unchanged application slice'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--versions',nargs='+',default=['all']);p.add_argument('--stock-dir',type=Path,default=ROOT/'build/release/standalone/stock-images')
    p.add_argument('--source',type=Path,default=ROOT/'build/upstream-fixed');p.add_argument('--fetch',action='store_true');p.add_argument('--qemu',action='store_true');p.add_argument('--hardware',action='store_true');p.add_argument('--flash',action='store_true')
    p.add_argument('--sender-port');p.add_argument('--receiver-port');p.add_argument('--station',type=int,default=123);p.add_argument('--talkgroup',type=int,default=9);p.add_argument('--cc',type=int,choices=range(16),default=1);p.add_argument('--timeslot',type=int,choices=[1,2],default=1);p.add_argument('--frequency',type=int,choices=[144125000,145525000],default=145525000)
    p.add_argument('--out',type=Path,default=ROOT/'build/stock-radio-observations');a=p.parse_args()
    if a.hardware and not a.sender_port:p.error('--hardware requires --sender-port')
    if a.flash and (not a.hardware or not a.receiver_port):p.error('--flash requires --hardware and --receiver-port')
    if not 0<a.station<0x1000000 or not 0<a.talkgroup<0x1000000:p.error('IDs must be 1..16777215')
    rows=json.loads(CATALOG.read_text())['images'];selected=rows if a.versions==['all'] else [r for r in rows if r['version'] in a.versions]
    if not selected or (a.versions!=['all'] and set(a.versions)!={r['version'] for r in selected}):p.error('unknown stock version')
    a.out.mkdir(parents=True,exist_ok=True);results=[]
    for row in selected:
        stock=a.stock_dir/row['file']
        if a.fetch:fetch_one(row,a.stock_dir,ROOT/'build/vendor-downloads')
        if not stock.exists() or not verify(stock.read_bytes(),row):raise ValueError('Unverified stock image: '+str(stock))
        proofs={m:saved_proof(row,m) for m in ('moan','groan')}
        result={'version':row['version'],'stock_sha256':row['sha256'],'stock_md5':row['md5'],'stock_sha1':row['sha1'],'vendor_exact':bool(row['official_matches']),'saved_qemu':proofs,'observations':[]}
        dest=a.out/row['file'][:-4];dest.mkdir(exist_ok=True)
        print(row['version'],'hash verified; saved Moan/Groan QEMU proofs verified',flush=True)
        if a.qemu:
            for mode in ('moan','groan'):
                cmd=[sys.executable,str(ROOT/'tools/run_radio_pair.py'),'--source',str(a.source),'--stock',str(stock),'--uwu',str(ROOT/'build/release/baofeng-promiscuwu-moan-dm32-049.bin'),'--mode',mode,'--out',str(dest/('qemu-'+mode))]
                subprocess.run(cmd,check=True)
        if a.hardware:
            print('Stock image:',stock,'\nSHA256:',row['sha256'])
            if a.flash:
                flash,extraction=flash_input(row,stock,dest,a.fetch)
                if not ask('Confirm this exact firmware family is compatible with the receiving radio. Put that receiver into update mode (PTT + SK1). This will flash the unmodified file.',row['version']):continue
                with (dest/'flash.log').open('w') as log:
                    subprocess.run([sys.executable,str(ROOT/'build/release/serial-flasher/serial_loader.py'),'--model','dm32',str(flash),'--port',a.receiver_port,'--yes'],stdout=log,stderr=subprocess.STDOUT,check=True)
                result['flashed_unmodified_image']=extraction
            c=Campaign.__new__(Campaign);c.a=SimpleNamespace(sender_port=a.sender_port,source=a.source,sender_elf=ROOT/'build/release/baofeng-promiscuwu.elf')
            result['sender']=c.sender_command('info',capture=True)
            expected=json.loads((ROOT/'build/release/manifest.json').read_text())['version']
            actual=result['sender'].get('git','')
            if len(actual)<len(expected)-4 or not expected.startswith(actual):raise ValueError('Sender differs from the hash-bound release: '+actual)
            for mode in ('moan','groan'):
                ready='Power-cycle the stock receiver normally. Verify its About screen says '+row['version']+'. Select the authorized bench channel at '+str(a.frequency)+' Hz, CC '+str(a.cc)+', TS '+str(a.timeslot)+', ID '+str(a.station)+'. Check that menus respond.'
                if mode=='groan':c.sender_groan_setup(row['version'])
                if not ask(ready+'\nReady to send ONE finite '+mode.upper()+' batch?','send'):continue
                c.sender_command('send',mode,'--station',str(a.station),'--talkgroup',str(a.talkgroup),'--frequency',str(a.frequency),'--cc',str(a.cc),'--timeslot',str(a.timeslot),'--allow-rf',log=dest/(mode+'-send.log'))
                print('Batch queued. Watch the receiver; waiting 42 seconds for completion.',flush=True);time.sleep(42)
                prompt='Does the UI stay frozen when you press Menu/arrows?' if mode=='moan' else 'Do red and green alternate continuously?'
                answer=input(prompt+' [yes/no/uncertain]: ').strip().lower()
                if answer not in ('yes','no'):answer='uncertain'
                result['observations'].append({'mode':mode,'operator_observation':answer,'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'debugger_available':False,'receiver_memory_writes':False})
                write_json(dest/'result.json',result)
        write_json(dest/'result.json',result);results.append(result);write_json(a.out/'matrix.json',results)
    print('Saved',len(results),'image results to',a.out/'matrix.json')
if __name__=='__main__':main()
