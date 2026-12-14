#!/usr/bin/env python3
"""One finite UwU-only bench test, with DBG2 RX observations and Digirig audio."""
import argparse,hashlib,json,re,struct,subprocess,sys,time,wave
from pathlib import Path
from bench_stock_control import Sender,stock_ptt
from test_hardware_stock_matrix import Campaign,ReliableLink,write_json
from dbg2_client import Dbg
from final_radio_burndown import tx_summary
from receiver_audio import decode_pcm
R=Path(__file__).resolve().parents[1]

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--sender-port',required=True);p.add_argument('--receiver-port',required=True);p.add_argument('--source',type=Path,default=R/'build/burndown-source');p.add_argument('--elf',type=Path,default=R/'build/release/baofeng-promiscuwu.elf');p.add_argument('--derived',type=Path,default=R/'build/release/debug-receivers/DM32.01.01.049-03107b6f600e');p.add_argument('--frequency',type=int,choices=[144125000,145525000],default=145525000);p.add_argument('--direct',action='store_true',help='Use verified target settings through the normal serial-send action');p.add_argument('--talkgroup',type=int,default=1);p.add_argument('--audio-devices',nargs='*',type=int,default=[]);p.add_argument('--out',type=Path,required=True);p.add_argument('--allow-rf',action='store_true');a=p.parse_args()
 if not a.allow_rf or a.sender_port==a.receiver_port:p.error('Distinct serial ports and --allow-rf required')
 if not 0<a.talkgroup<=0xffffff:p.error('Invalid talkgroup')
 if a.audio_devices:
  inventory=subprocess.run(['ffmpeg','-hide_banner','-f','avfoundation','-list_devices','true','-i',''],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True).stdout
  audio_section=inventory.split('AVFoundation audio devices:',1)[-1]
  allowed={int(n) for n in re.findall(r'\[(\d+)\] USB PnP Sound Device\s*$',audio_section,re.M)}
  if not set(a.audio_devices)<=allowed:p.error('Audio indexes must identify attached USB PnP Sound Device inputs')
 a.out.mkdir(parents=True,exist_ok=False);m=json.loads((a.derived/'manifest.json').read_text())
 if m.get('voice_pcm'):
  q=json.loads((a.derived/'qemu/result.json').read_text());assert q['passed'] and q['application_sha256']==m['application_sha256']==hashlib.sha256((a.derived/'receiver-application.bin').read_bytes()).hexdigest()
 else:m=Campaign.validated_manifest(a.derived,True)
 if not a.audio_devices and not m.get('voice_pcm'):p.error('Select USB audio inputs or a validated PCM-trace receiver')
 profile=next(json.loads(x.read_text()) for x in (R/'build/release/standalone/profiles').glob('*.json') if json.loads(x.read_text())['sha256']==m['stock_sha256']);sy=lambda n:profile['symbols'][n]['address']
 result={'stock_version':m['stock_version'],'stock_sha256':m['stock_sha256'],'receiver_application_sha256':m['application_sha256'],'receiver_build_id':m['build_id'],'mode':'uwu','receiver_memory_writes':False,'physical_audio_capture':bool(a.audio_devices)};save=lambda:write_json(a.out/'result.json',result)
 def connect():
  end=time.monotonic()+60;last=None
  while time.monotonic()<end:
   link=None
   try:
    link=ReliableLink(a.receiver_port,timeout=3,retries=2);dbg=Dbg(link,chunk=64);info=dbg.info();assert info['build_id']==m['build_id'];return link,dbg,info
   except Exception as exc:
    last=exc
    if link:link.close()
    time.sleep(.5)
  raise RuntimeError('DBG2 unavailable: '+str(last))
 def snapshot(d):
  trace=d.readw(m['trace_address'],m.get('trace_words',90));return {'tick':d.readw(sy('os.tick'),1)[0],'frequency_hz':d.readw(sy('radio.frequency_pair'),1)[0]*10,'own_id':d.readw(sy('dmr.own_id'),1)[0],'cc':d.peek(sy('dmr.configured_cc'),1)[0]&15,'trace':trace,'rx_type_info':d.readw(0x11000390,1)[0],'audio_control':d.readw(0x11000080,1)[0],'rx_lc':d.peek(0x160004b0,12).hex(),'voice_ram':d.peek(0x16000960,27).hex()}
 link,d,info=connect()
 try:
  result['receiver_initial_info']=info;st,_=link.xfer_resync(0x5e,struct.pack('<I',0x21544252));assert st==0
 finally:link.close()
 time.sleep(4);link,d,info=connect();result['receiver_reset_info']=info;result['before']=snapshot(d);save()
 assert result['before']['frequency_hz']==a.frequency,('receiver channel mismatch',result['before']['frequency_hz'])
 sender=None;captures=[];logs=[]
 try:
  sender=Sender(a.sender_port,a.source,a.elf);version=sender.d.version();manifest=json.loads((a.elf.parent/'manifest.json').read_text());expected=version['git'];assert manifest['version'].startswith(expected)
  result['sender_version']=version
  if not a.direct:sender.auto(False);sender.scan(False)
  sender.reboot();sender.close();sender=None;time.sleep(6)
  sender=Sender(a.sender_port,a.source,a.elf);assert sender.d.version()['git']==expected
  station=result['before']['own_id'];cc=result['before']['cc'];sender.limit()
  if not a.direct:sender.auto(False);sender.scan(False)
  assert not sender.number('auto_moan'),'Auto moan must be off for UwU-only test'
  result['source_identity']=sender.distinct_source(station)
  sender.d.request(0x0a,b'\x05'+struct.pack('<I',a.frequency));sender.d.request(0x0a,bytes([31,1,cc,1]));time.sleep(1)
  result['power']=sender.power(4);result['sender_before_ptt']=sender.state();save();assert int(result['sender_before_ptt']['core']['rx_hz'])==a.frequency
  if a.direct:
   result['workflow']='normal serial UwU request using read-only target settings';result['send_settings']=[a.frequency,cc,1,station,a.talkgroup]
  else:
   print('Receiver identified; sender parked on bench frequency. Keying target.',flush=True)
   started=time.monotonic()
   try:
    link.s.rts=True;time.sleep(1);result['target_ptt_modem']=d.readw(0x11000400,3);save();time.sleep(max(0,8-(time.monotonic()-started)))
   finally:link.s.rts=False
   end=time.monotonic()+18
   while not sender.heard(station) and time.monotonic()<end:time.sleep(.25)
   result['sender_after_ptt']=sender.state();save();assert sender.heard(station),'sender did not hear target';values=sender.prepare_heard('uwu',station,a.frequency,cc,1);result['learned_settings']=list(values)
  result['before_send']=snapshot(d);save();sender.screenshot(a.out/'ready-to-send.png')
  print('Starting audio observations.',flush=True)
  for index in a.audio_devices:
   log=(a.out/f'audio-{index}.log').open('w');logs.append(log)
   command=['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','avfoundation','-i',':'+str(index),'-t','24','-ac','1','-ar','8000','-c:a','pcm_s16le','-y',str(a.out/f'digirig-input-{index}.wav')]
   captures.append(subprocess.Popen(command,stdout=log,stderr=log))
  if captures:
   end=time.monotonic()+10
   while time.monotonic()<end and not all((a.out/f'digirig-input-{i}.wav').exists() for i in a.audio_devices):time.sleep(.2)
   assert all((a.out/f'digirig-input-{i}.wav').exists() for i in a.audio_devices),'Audio input did not open; check macOS recording permission before transmitting'
  time.sleep(2)
  for proc in captures:assert proc.poll() is None,'audio capture did not start'
  result['send_monotonic']=time.monotonic()
  if a.direct:sender.d.request(0x0e,bytes([0x70])+struct.pack('<BIIBBI',0,station,a.talkgroup,cc,1,a.frequency))
  else:sender.fire_prepared()
  result['sender_timeline']=[sender.state()];save();print('UwU queued; collecting read-only target observations.',flush=True)
  result['receiver_samples']=[]
  if m.get('voice_pcm'):
   # The stock codec is deadline-sensitive. UART service during the call
   # perturbs it; collect PCM in RAM and read DBG2 only after the call ends.
   time.sleep(11);result['sender_timeline'].append(sender.state());result['receiver_samples'].append(snapshot(d));save()
  else:
   for _ in range(5):
    time.sleep(.8);result['receiver_samples'].append(snapshot(d));result['sender_timeline'].append(sender.state());save()
  result['sender_tx']=tx_summary(result['sender_timeline']);result['after']=snapshot(d);result['receiver_final_info']=d.info();save()
  if m.get('voice_pcm'):
   cfg=m['voice_pcm'];meta=d.readw(cfg['metadata'],6);assert meta[0]==0x324d4350 and 0<meta[1]<=meta[2]==cfg['capacity_samples']
   assert cfg['address']+cfg['capacity_samples']*cfg['sample_bytes']<=0x58000,'Capture exceeds physical DM32 RAM'
   print('Reading native receiver PCM:',meta[1],'samples.',flush=True);reader=Dbg(link,chunk=480);encoded=reader.peek(cfg['address'],meta[1]*cfg['sample_bytes']);pcm=decode_pcm(encoded,cfg)
   with wave.open(str(a.out/'receiver-decoded.wav'),'wb') as w:w.setparams((1,2,cfg['rate'],0,'NONE','not compressed'));w.writeframes(pcm)
   result['receiver_pcm']={'metadata':meta,'file':'receiver-decoded.wav','sha256':hashlib.sha256(pcm).hexdigest(),'rate':cfg['rate']};save()
  for proc in captures:
   try:rc=proc.wait(timeout=40)
   except subprocess.TimeoutExpired:proc.kill();rc=proc.wait(timeout=5)
   assert rc==0,'audio capture failed'
 finally:
  if sender:
   try:
    if a.direct:sender.d.request(0x0a,b'\x05'+struct.pack('<I',a.frequency))
    else:sender.auto(False);sender.scan(False)
   finally:sender.close()
  if link:link.close()
  for proc in captures:
   if proc.poll() is None:proc.kill();proc.wait(timeout=5)
  for log in logs:log.close()
 import numpy as np
 result['audio']=[]
 for index in a.audio_devices:
  path=a.out/f'digirig-input-{index}.wav'
  with wave.open(str(path),'rb') as w:
   assert w.getsampwidth()==2 and w.getnchannels()==1;rate=w.getframerate();samples=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(float)
  result['audio'].append({'device_index':index,'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'seconds':len(samples)/rate,'rms':float(np.sqrt(np.mean(samples*samples))),'peak':float(np.max(np.abs(samples)))})
 result['completed']=True;result['passed']=False;result['verdict']='Capture complete; inspect receiver LC/voice observations and recorded audio before declaring reception.';save();print(json.dumps({'output':str(a.out),'sender_tx':result['sender_tx'],'audio':result['audio']},indent=2))
 if m.get('voice_pcm'):subprocess.run([sys.executable,str(R/'tools/analyze_uwu_audio.py'),str(a.out)],check=True)
if __name__=='__main__':main()
