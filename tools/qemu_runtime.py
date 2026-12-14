#!/usr/bin/env python3
"""Read-only control of a real DM32 firmware image in the bundled emulator."""
import contextlib,os,socket,subprocess,time
from pathlib import Path
from gdb_rsp import RspClient,read_mem,read_pc

def word(c,a):return int.from_bytes(read_mem(c,a,4),'little')
def freeport():
 with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def ok(c,cmd):
 result=c.command(cmd)
 if result!='OK':raise RuntimeError(f'{cmd[:24]} -> {result}')
def until(c,pc):
 ok(c,f'Z0,{pc:x},2')
 try:
  stop=c.command('c');actual,_=read_pc(c)
  if actual!=pc:raise RuntimeError(f'expected {pc:#x}, got {actual:#x}: {stop}')
 finally:ok(c,f'z0,{pc:x},2')
@contextlib.contextmanager
def machine(image,logfile,extra_env=None,extra_args=None):
 port=freeport();serial=freeport();env=dict(os.environ,DM32_ADC_CH2='0x3ff',DM32_RAM_FILL='noise:1')
 if extra_env:env.update({k:str(v) for k,v in extra_env.items()})
 cmd=[os.environ['QEMU_BINARY'],'-M','dm32','-cpu','ck803','-L',os.environ['QEMU_BIOS'],'-display','none','-monitor','none','-serial',f'tcp:127.0.0.1:{serial},server,nowait','-S','-gdb',f'tcp:127.0.0.1:{port}','-kernel',str(image.resolve())]
 if extra_args:cmd.extend(map(str,extra_args))
 with logfile.open('w') as log:
  p=subprocess.Popen(cmd,env=env,stdout=log,stderr=log);c=None
  try:
   for _ in range(150):
    try:c=RspClient('127.0.0.1',port,timeout=20);break
    except OSError:
     if p.poll() is not None:raise RuntimeError('QEMU exited')
     time.sleep(.1)
   if c is None:raise RuntimeError('GDB unavailable')
   c.command('?');until(c,0x10854);c.send_packet('c');time.sleep(2);c.sock.sendall(b'\x03');c.read_packet()
   yield c,serial
  finally:
   if c:c.close()
   p.terminate()
   try:p.wait(5)
   except subprocess.TimeoutExpired:p.kill();p.wait()
