#!/usr/bin/env python3
"""Offline tests for operator gating, durable answers, order and resume."""
import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import final_radio_burndown as b

class Workflow(unittest.TestCase):
    def test_order(self):
        rows=[{'version':v} for v in ['DM32.01.01.040','DM32.01.01.049','DM32.NRFB.01.050','DM32.00.01.048']]
        self.assertEqual([r['version'] for r in b.newest_first(rows)],['DM32.NRFB.01.050','DM32.01.01.049','DM32.00.01.048','DM32.01.01.040'])
    def test_family_and_start_choices(self):
        rows=[{'version':v} for v in ['DM32.NRFB.01.050','DM32.NRF.02.049','DM32.01.01.049','DM32.00.01.048','DM32.01.01.047','DM32.01.01.040']]
        with tempfile.TemporaryDirectory() as tmp:
            audit=b.Audit(Path(tmp));a=SimpleNamespace(versions=['all'],family=None,start_at=None)
            with patch('builtins.input',side_effect=['','2']):selected=b.choose_rows(a,rows,audit)
            self.assertEqual(selected[0]['version'],'DM32.00.01.048')
            self.assertFalse(any('.NRF' in r['version'] for r in selected))
            a.family='mainline';a.start_at='01.01.047'
            with patch('builtins.input',side_effect=AssertionError('explicit selectors must not prompt')):selected=b.choose_rows(a,rows,audit)
            self.assertEqual([r['version'] for r in selected],['DM32.01.01.047','DM32.01.01.040'])
            with self.assertRaises(ValueError):b.start_rows(b.family_rows(rows,'standard'),'DM32.NRFB.01.050')
    def test_incompatible_skips_flash_and_survives_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);audit=b.Audit(out);row={'version':'DM32.NRFB.01.050','sha256':'stock','file':'stock.bin'}
            (out/'stock.bin').write_bytes(b'fixture')
            args=SimpleNamespace(sender_port='sender',receiver_port='target',stock_dir=out,retry_incompatible=False)
            campaign=b.Burndown(args,[row],audit,'sender');campaign.ensure_sender=lambda:None
            with patch('builtins.input',side_effect=['yes','no','incompatible']),patch.object(b,'verify',return_value=True),patch.object(b,'flash_input',side_effect=AssertionError('excluded image must not be prepared')),patch.object(campaign,'flash',side_effect=AssertionError('excluded image must not be flashed')):
                campaign.run()
            matrix=json.loads((out/'matrix.json').read_text());self.assertEqual(matrix['excluded_firmware'][0]['status'],'incompatible');self.assertEqual(matrix['completed_cases'],[]);self.assertEqual(matrix['observations'],[])
            resumed=b.Burndown(args,[row],b.Audit(out),'sender');resumed.ensure_sender=lambda:None
            with patch('builtins.input',side_effect=['yes']),patch.object(b,'flash_input',side_effect=AssertionError('resume must retain exclusion')):resumed.run()
            with patch('builtins.input',side_effect=['yes']):self.assertTrue(resumed.approve_firmware(row))
            self.assertEqual(json.loads((out/'matrix.json').read_text())['excluded_firmware'],[])
    def test_answers_are_durable_and_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);a=b.Audit(out);answers=iter(['maybe','no','yes'])
            def respond(_):
                # All preceding input is already visible to another process.
                lines=[json.loads(s) for s in a.path.read_text().splitlines()]
                self.assertEqual(json.loads((out/'matrix.json').read_text())['events'],len(lines))
                return next(answers)
            with patch('builtins.input',respond):a.yes('Ready?')
            self.assertEqual([e['answer'] for e in a.events if e['event']=='answer'],['maybe','no','yes'])
            a.event('observation',version='test',case='moan',answer='no',passed=False)
            with a.path.open('ab') as f:f.write(b'{"interrupted"')
            restored=b.Audit(out)
            self.assertEqual(restored.events,a.events)
            self.assertEqual(len(list(out.glob('interrupted-tail-*.bin'))),1)
            with patch('builtins.input',return_value='stop'):
                with self.assertRaises(KeyboardInterrupt):restored.ask('Advance?',('yes','no'))
    def test_uwu_audio_route_is_required_and_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);audit=b.Audit(out);order=[]
            row={'version':'DM32.01.01.049','sha256':'stock'}
            class Device:
                def limit(self):pass
                def auto(self,x):pass
                def distinct_source(self,x):return {'changed':False}
                def scan(self,x):pass
                def state(self):return {'state':{k:0 for k in b.BUSY}}
                def screenshot(self,p):p.write_bytes(b'fixture')
                def heard(self,x):return True
                def prepare_heard(self,*x):return (145525000,1,1,123,1,456)
                def fire_prepared(self):
                    self_event=[e for e in audit.events if e['event']=='audio_listening_route']
                    assert self_event[-1]['route']=='speaker'
                    order.append('send')
                def close(self):pass
            args=SimpleNamespace(frequency=145525000,station=123,cc=1,timeslot=1,receiver_port='target')
            campaign=b.Burndown(args,[row],audit,'sender');campaign.checked_sender=lambda:Device();campaign.reset_sender=lambda ctx:None;campaign.reset_target=lambda ctx:None
            def answer(question):return 'speaker' if 'listening path' in question else 'yes'
            with patch('builtins.input',answer),patch.object(b,'stock_ptt',lambda *x:None),patch.object(b.time,'sleep',lambda x:None):
                self.assertTrue(campaign.one_case(row,'uwu',out))
            self.assertEqual(order,['send'])
            self.assertEqual([e['route'] for e in audit.events if e['event']=='audio_listening_route'],['speaker'])
    def test_no_send_before_confirmation_and_no_program_before_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);audit=b.Audit(out);order=[]
            row={'version':'DM32.01.01.049','sha256':'stock'}
            class Device:
                def limit(self):pass
                def auto(self,x):pass
                def distinct_source(self,x):return {'changed':False}
                def scan(self,x):pass
                def state(self):return {'state':{k:0 for k in b.BUSY}}
                def screenshot(self,p):p.write_bytes(b'screenshot fixture')
                def heard(self,x):return True
                def prepare_heard(self,*x):return (145525000,1,1,123,9,456)
                def fire_prepared(self):order.append('send')
                def close(self):pass
            a=SimpleNamespace(frequency=145525000,station=123,cc=1,timeslot=1,receiver_port='target')
            campaign=b.Burndown(a,[row],audit,'sender');campaign.checked_sender=lambda:Device();campaign.reset_sender=lambda ctx:order.append('reset sender');campaign.reset_target=lambda ctx:order.append('reset target')
            def respond(question):
                order.append('answer:'+question.split('\n')[0])
                if 'remain frozen' in question:return 'no'
                return 'yes'
            def program(port):
                self.assertTrue(any(e['event']=='observation' for e in audit.events));order.append('PROGRAM');return {'ack':False}
            with patch('builtins.input',respond),patch.object(b,'stock_ptt',lambda *x:order.append('PTT')),patch.object(b,'cps_exchange',program),patch.object(b.time,'sleep',lambda x:None):
                self.assertFalse(campaign.one_case(row,'moan',out))
            self.assertLess(next(i for i,x in enumerate(order) if 'Send ONE' in x),order.index('send'))
            self.assertLess(next(i for i,x in enumerate(order) if x.startswith('answer:Does the target')),order.index('PROGRAM'))
            self.assertFalse(json.loads((out/'matrix.json').read_text())['observations'][0]['passed'])
            self.assertFalse(campaign.complete(campaign.context(row,'moan')))
            audit.event('case_complete',passed=False,operator_authorized_continue=True,**campaign.context(row,'moan'))
            self.assertTrue(campaign.complete(campaign.context(row,'moan')))

if __name__=='__main__':unittest.main()
