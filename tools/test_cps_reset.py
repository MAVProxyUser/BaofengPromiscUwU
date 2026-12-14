#!/usr/bin/env python3
"""Guard the OEM CPS exit/PROGRAM reset sequence without opening a radio."""
import unittest
from unittest.mock import patch
from cps_uwu_client import reset_stock,query_stock,FLAG

class Port:
    def __init__(self,replies):self.replies=iter(replies);self.calls=[]
    def write(self,data):self.calls.append(('write',data))
    def read(self,*args):self.calls.append(('read',args));return next(self.replies)
    def exchange(self,*args,**kwargs):self.calls.append(('exchange',args,kwargs));return next(self.replies)

class Reset(unittest.TestCase):
    @patch('cps_uwu_client.time.sleep')
    def test_stale_session_retry(self,sleep):
        p=Port([b'',b'\x06',b'\xff'*8,b'\x06']);r=reset_stock(p)
        self.assertEqual(p.calls[0],('write',bytes.fromhex('ffffffff0c')))
        self.assertEqual(p.calls[1][1],(b'PROGRAM',64,20))
        self.assertEqual(r['attempts_hex'],['','06']);self.assertTrue(r['ack'])
        self.assertTrue(r['exit_sent']);self.assertEqual(p.calls[-1],('write',b'E'))
        self.assertEqual(sleep.call_args.args,(6,))
    @patch('cps_uwu_client.time.sleep')
    def test_query_exits_stale_session(self,sleep):
        p=Port([FLAG]);self.assertEqual(query_stock(p),FLAG)
        self.assertEqual(p.calls[0],('write',bytes.fromhex('ffffffff0c')))
        self.assertEqual(b''.join(x[1] for x in p.calls[1:-1]),b'PSEARCH')
        self.assertEqual(p.calls[-1],('read',(8,5)))
    @patch('cps_uwu_client.time.sleep')
    def test_silence_is_not_reset(self,sleep):
        p=Port([b'',b'\x60',b'']);r=reset_stock(p)
        self.assertFalse(r['ack']);self.assertEqual(r['boot_wait'],0)
        self.assertNotIn((6,),[x.args for x in sleep.call_args_list])
if __name__=='__main__':unittest.main()
