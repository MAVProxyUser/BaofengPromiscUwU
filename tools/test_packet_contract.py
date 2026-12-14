#!/usr/bin/env python3
"""Regression checks for the exact captured modem framing, including rejected mutations."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from verify_packet_contract import R,verify

class Contract(unittest.TestCase):
 def setUp(self):self.base=R/'payloads/packet-contract';self.plan=R/'payloads/groan/DM32.01.01.049-03107b6f600e/plan.json'
 def test_table_pin(self):
  m=json.loads((self.base/'manifest.json').read_text());self.assertEqual(hashlib.sha256((R/'overlay/core/radio/groan_records.h').read_bytes()).hexdigest(),m['groan_table_sha256'])
  self.assertEqual(hashlib.sha256((R/'overlay/core/radio/cps_uwu_records.h').read_bytes()).hexdigest(),m['cps_table_sha256'])
 def test_captured_formats(self):
  for mode in ('moan','groan'):self.assertTrue(verify(self.base/(mode+'-049-dmr2.bin'),mode,self.plan)['passed'])
  for mode in ('cps-uwu','cps-uwu-moan','cps-uwu-groan'):
   plan=R/'payloads'/mode/'DM32.01.01.049-03107b6f600e/plan.json'
   self.assertTrue(verify(self.base/(mode+'-049-dmr2.bin'),'groan',plan)['passed'])
 def test_bounded_repair_pass(self):
  from build_retry_records import make_records,dmr2
  from verify_packet_contract import verify_repair_raw
  folder=R/'payloads/cps-uwu/DM32.01.01.049-03107b6f600e'
  old=(folder/'dmr-records.bin').read_bytes()
  raw=dmr2(make_records((folder/'dmr-message.bin').read_bytes(),old[768:780]))
  self.assertTrue(verify_repair_raw(raw,'groan',folder/'plan.json')['passed'])
  for at in (32*36+20,36*36+14,206*36+17):
   bad=bytearray(raw);bad[at]^=1
   with self.assertRaises(AssertionError):verify_repair_raw(bytes(bad),'groan',folder/'plan.json')
 def reject(self,data,mode='moan'):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'records.bin';p.write_bytes(data)
   with self.assertRaises(AssertionError):verify(p,mode,self.plan)
 def test_headerless_warmup_rejected(self):
  b=(self.base/'moan-049-dmr2.bin').read_bytes();self.reject(b[:32*36]+b[33*36:34*36]*64+b[32*36:])
 def test_corrupt_confirmed_block_rejected(self):
  b=bytearray((self.base/'moan-049-dmr2.bin').read_bytes());b[33*36+15]^=1;self.reject(b)
 def test_groan_repetition_rejected(self):
  b=(self.base/'groan-049-dmr2.bin').read_bytes();self.reject(b+b,'groan')

if __name__=='__main__':unittest.main()
