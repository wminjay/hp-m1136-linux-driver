"""Interrupt-window regressions. Synthetic exec workers only; no devices."""
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from driver_reimplementation import scanner_process_provider as module
from test_scanner_process_provider import launch,cleanup


class ProcessBoundaryTests(unittest.TestCase):
    def tearDown(self):
        for p in module.retained_processes(): cleanup(p)
        self.assertEqual(module.retained_processes(),())

    def child(self,code):
        result=subprocess.run([sys.executable,'-c',code],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_read_return_lost_never_attempts_another_read(self):
        self.child('''
import os,time
from unittest.mock import patch
from test_scanner_process_provider import launch
from driver_reimplementation.scanner_process_provider import ProcessFault,now,retained_processes
p,process=launch(); p.ready(); real=os.read
try:
 def lost(fd,n): real(fd,n); raise KeyboardInterrupt()
 with patch('os.read',side_effect=lost):
  try: p.fetch(16,nflush=0)
  except KeyboardInterrupt: pass
  else: raise AssertionError('missing injected interruption')
 with patch('os.read',wraps=real) as read:
  try: p.collect_late(deadline_ms=now()+100)
  except ProcessFault: pass
  else: raise AssertionError('lost read resumed')
  assert read.call_count==0, 'another read after unknown destructive read'
 assert p.facts['read_outcome_unknown'] and p.diagnostic_prefix==b''
finally:
 p.request_stop()
 for _ in range(100):
  if p.observe_exit(): break
  time.sleep(.005)
 else: raise AssertionError('owned child not reaped')
assert p in retained_processes()
try: p.dispose()
except ProcessFault: pass
else: raise AssertionError('unknown receive retired')
print('unknown read retained until driver process exit; worker reaped')
''')

    def test_close_marker_interrupted_never_reports_closed(self):
        self.child('''
import os,signal,time
from test_scanner_process_provider import launch
from driver_reimplementation.scanner_process_provider import ProcessFault,retained_processes
p,process=launch(); p.ready()
class InterruptedSet(set):
 def add(self,name): super().add(name); raise KeyboardInterrupt()
p._close_attempted=InterruptedSet()
try: p.request_stop()
except KeyboardInterrupt: pass
else: raise AssertionError('missing marker interruption')
assert not process.stdin.closed
# Fixture-only termination of our child; production proxy never sends signals.
os.kill(process.pid,signal.SIGKILL)
for _ in range(100):
 if p.observe_exit(): break
 time.sleep(.005)
else: raise AssertionError('owned child not reaped')
p._close_attempted=set(p._close_attempted)
try: p.dispose()
except ProcessFault: pass
else: raise AssertionError('unexecuted close incorrectly reported successful')
assert p.facts['close_outcome_unknown'] and not p.facts['closed']
assert not process.stdin.closed and p in retained_processes()
print('marker interruption retained; no fabricated closed state')
''')

    def deadline_case(self,reading):
        p,_=launch(); p.ready(); clock=[module.now()]; real=module.select.select
        def late(r,w,x,timeout):
            result=real(r,w,x,timeout)
            if (reading and r and timeout>0) or (not reading and w): clock[0]+=301
            return result
        name='read' if reading else 'write'
        with patch.object(module,'now',side_effect=lambda:clock[0]),patch.object(module.select,'select',side_effect=late),patch.object(os,name,wraps=getattr(os,name)) as io:
            with self.assertRaises(module.ProcessFault): p.fetch(16,nflush=0)
            self.assertEqual(io.call_count,0,'native I/O after readiness wait exhausted deadline')
        self.assertTrue(p.facts['failed'])

    def test_no_write_after_readiness_returns_late(self): self.deadline_case(False)
    def test_no_read_after_readiness_returns_late(self): self.deadline_case(True)

    def test_second_pipe_setup_failure_retains_discoverable_owner(self):
        real=os.set_blocking; calls=[]
        def fail(fd,blocking):
            calls.append(fd)
            if len(calls)==2: raise OSError('synthetic second pipe setup failure')
            return real(fd,blocking)
        with patch('os.set_blocking',side_effect=fail),self.assertRaises(OSError): launch()
        owners=module.retained_processes(); self.assertEqual(len(owners),1)
        self.assertTrue(owners[0].facts['failed']); self.assertFalse(owners[0].facts['child_reaped'])

    def test_first_pipe_setup_lost_return_retains_owner(self):
        real=os.set_blocking
        def lost(fd,blocking): real(fd,blocking); raise KeyboardInterrupt()
        with patch('os.set_blocking',side_effect=lost),self.assertRaises(KeyboardInterrupt): launch()
        self.assertEqual(len(module.retained_processes()),1)

    def test_known_eagain_does_not_poison_receive(self):
        p,_=launch(); p.ready(); real=os.read; calls=[]
        def transient(fd,n):
            calls.append(n)
            if len(calls)==1: raise BlockingIOError()
            return real(fd,n)
        with patch('os.read',side_effect=transient): self.assertEqual(p.fetch(16,nflush=0).offsets,(0,128,192))
        self.assertFalse(p.facts.get('read_outcome_unknown',False))

    def test_interrupt_during_reply_buffer_append_is_quarantined(self):
        self.child('''
import os,time
from unittest.mock import patch
from test_scanner_process_provider import launch
from driver_reimplementation.scanner_process_provider import ProcessFault,now
p,process=launch(); p.ready()
class BrokenBuffer(bytearray):
 def extend(self,data): super().extend(data); raise KeyboardInterrupt()
p._rx=BrokenBuffer()
try:
 try: p.fetch(16,nflush=0)
 except KeyboardInterrupt: pass
 else: raise AssertionError('no append interruption')
 with patch('os.read',wraps=os.read) as read:
  try: p.collect_late(deadline_ms=now()+100)
  except (ProcessFault,KeyboardInterrupt): pass
  assert read.call_count==0, 'read continued after interrupted append'
 assert p.facts['read_outcome_unknown'] and len(p.diagnostic_prefix)==24
finally:
 p.request_stop()
 for _ in range(100):
  if p.observe_exit(): break
  time.sleep(.005)
 else: raise AssertionError('owned child not reaped')
print('copied prefix preserved, uncertain receive not resumed')
''')


if __name__=='__main__': unittest.main()
