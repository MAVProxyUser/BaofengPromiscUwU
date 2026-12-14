#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Kevin Finisterre
"""Flash an application through RadioFoundry's RAM stub, with Digirig PTT low."""
import argparse, importlib, sys
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--source',type=Path,required=True);p.add_argument('--port',required=True)
p.add_argument('--image',type=Path,required=True)
a=p.parse_args();sys.path.insert(0,str(a.source.resolve()/'stub'))
s=importlib.import_module('stubtool')
def open_port(serial,path):
    port=serial.serial_for_url(path,115200,timeout=.1,write_timeout=s.WRITE_LIMIT,do_not_open=True)
    port.rtscts=port.dsrdtr=False;port.rts=port.dtr=False;port.open()
    return s.low_latency(port)
s.open_port=open_port
sys.argv=['stubtool.py',a.port,'--rfoundry-enter','--board','dm32','--write-app',str(a.image.resolve()),'--baud','off','--boot','reset']
raise SystemExit(s.main())
