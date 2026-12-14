#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Kevin Finisterre
"""Build the current PromiscUwU overlay without using stale upstream release hashes."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from prepare_upstream import ROOT, prepare, read_lock

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cross',default='csky-elf-')
    p.add_argument('--source',type=Path,default=ROOT/'build/upstream-fixed')
    p.add_argument('--upstream-local')
    p.add_argument('--freertos-local')
    p.add_argument('--out',type=Path,default=ROOT/'build/release')
    p.add_argument('--jobs',type=int,default=8)
    p.add_argument('--stack-check',action='store_true')
    p.add_argument('--verify-rebuild',action='store_true')
    a=p.parse_args()
    lock,lock_hash=read_lock()
    subprocess.run([sys.executable,str(ROOT/'tools/test_packet_contract.py')],check=True)
    source=prepare(a.source,a.upstream_local,a.freertos_local)
    version='open25-classic-promiscuwu-moan-'+lock_hash[:12]
    command=json.loads(subprocess.check_output([sys.executable,str(source/'tools/build_classic.py'),
        '--cross',a.cross,'--jobs',str(a.jobs),'--print-command'],cwd=source,text=True))
    command=[('RFOUNDRY_VERSION='+version if x.startswith('RFOUNDRY_VERSION=') else
              'RFOUNDRY_GIT_TIME='+str(lock['release']['epoch']) if x.startswith('RFOUNDRY_GIT_TIME=') else x)
             for x in command]+[f'CONFIG_{name}=n' for name in ('FM','P25','NXDN','P25_MIC_AGC','HRC7000_NATIVE_RX')]+['RELEASE=']
    a.out.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,SOURCE_DATE_EPOCH=str(lock['release']['epoch']))
    def run(extra,name):
        log=a.out/name
        with log.open('w') as f:
            subprocess.run(command+extra,cwd=source,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
        if 'warning:' in log.read_text():raise RuntimeError('Compiler warning: '+str(log))
    run([],'build.log')
    app=source/'build/classic-test/rfoundry_dm32.bin'
    initial=sha(app)
    if a.stack_check:run(['stack-check'],'stack.log')
    if a.verify_rebuild:
        run(['-B'],'rebuild.log')
        if sha(app)!=initial:raise RuntimeError('Forced rebuild changed the image')
    sys.path.insert(0,str(source/'tools'))
    spec=importlib.util.spec_from_file_location('promisc_package',source/'tools/build_classic.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    dest=a.out/'baofeng-promiscuwu-moan-application.bin'
    shutil.copy2(app,dest)
    elf=a.out/'baofeng-promiscuwu.elf'
    shutil.copy2(source/'build/classic-test/rfoundry_dm32.elf',elf)
    from payload_passwords import passwords
    unlock=passwords(elf)
    (a.out/'payload-passwords.json').write_text(json.dumps(unlock,indent=2)+'\n')
    package=mod.package_application(dest,a.out/'baofeng-promiscuwu-moan-application.zip',
        version=version,newlib_notice=ROOT/'notices/newlib-COPYING.NEWLIB.txt')
    receipt={'version':version,'source_manifest_sha256':lock_hash,'upstream_commit':lock['upstream']['commit'],
             'freertos_commit':lock['freertos']['commit'],'compiler':subprocess.check_output([a.cross+'gcc','-dumpfullversion'],text=True).strip(),
             'command':[x.replace(str(ROOT),'${REPO}') for x in command],
             'command_path_base':'${REPO} is the unpacked repository root',
             'application_sha256':initial,'application_bytes':dest.stat().st_size,
             'stack_check':a.stack_check,'identical_forced_rebuild':a.verify_rebuild,'payload_passwords':unlock,'package':package}
    (a.out/'manifest.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2))

if __name__=='__main__':main()
