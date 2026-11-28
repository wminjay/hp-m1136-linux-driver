# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot IPC rendezvous for the FAKE admission entry, NOT a live launcher.

No process spawning, filesystem registry, libusb, service access, real approval
or executable selection. The caller reserves its attempt BEFORE Popen, passes
only the two returned child pipe ends, calls child_started after Popen returns,
then waits for READY. At that point it can inspect its known child. Only a
subsequent explicit fake decision can release the existing checked transaction.

On ANY caller failure: abort pipes first, then wait for the known child once,
even if logging failed. Closing a GO writer after writing may RELEASE a peer;
abort cannot retract an already delivered packet. No retry/kill/destructor.
Synchronous read/write/wait has no hard deadline. Dedicated owner thread and
cooperative caller/OS; pipe access, PID and hashes are not user authorization.
Only synthetic offline first-page plans and a distinct FAKE wire magic work.
"""
from dataclasses import dataclass
import hashlib
import os
import struct
import threading

from .print_native_plan import parse_plan
from .print_transaction import TransactionFault

MAGIC=b'M1136FAKEGATE1\0\0'
PACKET=struct.Struct('>16sB3xI32s8x')
JOB_SHA='5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623'
MANIFEST_SHA='2dc06d8992cace8d331654711c02cd788f7c1f3e416b88f9b10ee21c07492b4d'

class AdmissionFault(ValueError):pass

def _need(value,reason):
    if not value:raise AdmissionFault(reason)

def _packet(op,pid,pin):return PACKET.pack(MAGIC,op,pid,pin)

def _ready(packet,pid,pin):
    _need(type(packet) is bytes and len(packet)==PACKET.size,'ready-length')
    magic,op,claimed_pid,claimed_pin=PACKET.unpack(packet)
    _need(magic==MAGIC and op==1 and claimed_pid==pid and claimed_pin==pin and
          not any(packet[17:20]+packet[56:64]),'ready-binding')

@dataclass(frozen=True)
class ChannelStatus:
    stage: str
    failed: bool
    stop_requested: bool
    spawn_attempted: bool
    child_pid_reported_by_caller: int | None
    ready_packet_and_eof_observed: bool
    decision: str | None
    decision_write_attempted: bool
    accepted_decision_bytes: int
    decision_writer_close_returned: bool
    allow_may_have_been_delivered: bool
    acquisition_uncertain: bool
    close_uncertain: bool
    pending_known_descriptors: int
    safe_to_retry: bool = False
    production_authorized: bool = False

@dataclass
class _PipeEnd:
    fd: int
    close_attempted: bool = False

class FakeAdmissionChannel:
    """Owns four anonymous pipe ends; exposes only the two child IPC endpoints.

    It never waits for a process and does not attest the caller-supplied PID.
    The surrounding controller retains that responsibility and the child object.
    Methods are one-shot, owner-thread only; failures poison and close known ends.
    A final close error is exposed in status even though abort itself does not
    throw. Signals may request_stop only, never close/reenter pipe operations.
    """
    def __init__(self,capsule):
        try:p=parse_plan(capsule)
        except TransactionFault:raise AdmissionFault('invalid-plan') from None
        t=p['target']
        _need(p['offline_test'] is True and p['job_bytes']==2807 and p['job_sha256']==JOB_SHA and
              p['manifest_sha256']==MANIFEST_SHA and
              (t.bus,t.address,t.ports,t.serial,t.call_ms,t.total_ms)==(1,7,(1,2),'TEST-M1136',100,1000),
              'only-fixed-synthetic-fake-plan')
        self._pin=hashlib.sha256(capsule).digest();self._owner=threading.current_thread()
        self._ends=[];self._read_ready=self._write_ready=self._read_decision=self._write_decision=None
        self._stage='new';self._failed=self._stop=self._busy=False
        self._acquisition_unknown=self._close_unknown=self._spawn_attempted=self._ready_seen=False
        self._pid=None;self._decision=None;self._write_attempted=False;self._sent=0;self._writer_closed=False

    def request_stop(self):self._stop=True

    def _owner_check(self):
        _need(threading.current_thread() is self._owner,'wrong-owner-thread')
        if self._busy:
            self._failed=True
            raise AdmissionFault('reentrant-operation')

    def _close(self,end):
        if end is None or end.close_attempted:return
        end.close_attempted=True
        try:os.close(end.fd)
        except BaseException:
            self._failed=self._close_unknown=True
            raise
        if end is self._write_decision:self._writer_closed=True

    def _cleanup(self):
        # Denial/EOF first; still close every known endpoint after any failure.
        ordered=[self._write_decision]+list(reversed(self._ends))
        for end in ordered:
            try:self._close(end)
            except BaseException:pass

    def _perform(self,expected,next_stage,function):
        self._owner_check();self._busy=True
        try:
            _need(not self._failed and not self._stop and self._stage==expected,'consumed-stopped-or-wrong-phase')
            self._stage=next_stage
            result=function()
            _need(not self._failed and not self._stop,'stopped-or-poisoned-during-operation')
            return result
        except BaseException:
            self._failed=True;self._stage='failed';self._cleanup()
            raise
        finally:self._busy=False

    def prepare(self):
        def work():
            for role in ('ready','decision'):
                self._acquisition_unknown=True
                pair=os.pipe()  # Python >=3.4: non-inheritable; child pass_fds is explicit.
                ends=tuple(_PipeEnd(fd) for fd in pair);self._ends.extend(ends)
                self._acquisition_unknown=False
                for end in ends:_need(end.fd>=3 and not os.get_inheritable(end.fd),'pipe-descriptor-contract')
                if role=='ready':self._read_ready,self._write_ready=ends
                else:self._read_decision,self._write_decision=ends
        self._perform('new','prepared',work)

    def mark_spawn_attempted(self):
        def work():
            self._spawn_attempted=True
            return (self._write_ready.fd,self._read_decision.fd)
        return self._perform('prepared','await-spawn-return',work)

    def child_started(self,pid):
        def work():
            _need(type(pid) is int and 1<=pid<=2**31-1,'observed-child-pid-required')
            self._pid=pid
            # Parent must drop its copies or READY/decision EOF would be ambiguous.
            self._close(self._write_ready);self._close(self._read_decision)
        self._perform('await-spawn-return','child-bound',work)

    def receive_ready(self):
        def work():
            pieces=[];remaining=PACKET.size
            for _ in range(PACKET.size):
                _need(not self._failed and not self._stop,'stopped-during-ready')
                block=os.read(self._read_ready.fd,remaining)
                _need(type(block) is bytes and 0<len(block)<=remaining,'partial-or-invalid-ready')
                pieces.append(block);remaining-=len(block)
                if not remaining:break
            _need(remaining==0 and os.read(self._read_ready.fd,1)==b'','ready-requires-exact-packet-and-eof')
            _ready(b''.join(pieces),self._pid,self._pin);self._ready_seen=True
            self._close(self._read_ready)
            _need(not self._failed and not self._stop,'stopped-after-ready')
        self._perform('child-bound','ready',work)

    def decide(self,allow_fake):
        """Boolean is a TEST decision, not genuine approval or a live enable flag."""
        def work():
            _need(type(allow_fake) is bool,'explicit-fake-decision-required')
            self._decision='allow-fake' if allow_fake else 'deny'
            packet=_packet(2 if allow_fake else 3,self._pid,self._pin)
            for _ in range(PACKET.size):
                _need(not self._failed and not self._stop,'stopped-during-decision')
                self._write_attempted=True
                count=os.write(self._write_decision.fd,packet[self._sent:])
                _need(type(count) is int and 0<count<=PACKET.size-self._sent,'invalid-decision-write')
                self._sent+=count
                if self._sent==PACKET.size:break
            _need(self._sent==PACKET.size,'partial-decision')
            self._close(self._write_decision)
            _need(not self._failed and not self._stop,'stopped-after-decision-write')
        self._perform('ready','decision-consumed',work)

    def abort(self):
        self._owner_check();self._busy=True
        try:self._cleanup();self._stage='closed'
        finally:self._busy=False
        return self.status()

    def status(self):
        self._owner_check()
        return ChannelStatus(self._stage,self._failed,self._stop,self._spawn_attempted,self._pid,self._ready_seen,
                             self._decision,self._write_attempted,self._sent,self._writer_closed,
                             self._decision=='allow-fake' and self._write_attempted,
                             self._acquisition_unknown,self._close_unknown,
                             sum(not e.close_attempted for e in self._ends))
