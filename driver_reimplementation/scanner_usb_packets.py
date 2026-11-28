"""Packet-safe bulk IN staging, NO I/O and NO implicit USB defaults.

Logical frame reads may request 32 bytes while a USB packet can contain 512.
Only physical IN capacity is rounded; valid extra bytes are retained, never
truncated or treated as padding. Overflow buffers are diagnostic, not pixels.
"""
from dataclasses import dataclass
from enum import IntEnum

MAX_TRANSFER=65536


class TransferStatus(IntEnum):
    COMPLETED=0
    ERROR=1
    TIMED_OUT=2
    CANCELLED=3
    STALL=4
    NO_DEVICE=5
    OVERFLOW=6


def _integer(value,low,high,name):
    if type(value) is not int or not low<=value<=high: raise ValueError(f'{name} outside {low}..{high}')
    return value


@dataclass(frozen=True,eq=False)
class ReadPlan:
    logical_limit: int
    usb_capacity: int


@dataclass(frozen=True)
class BulkRead:
    status: int
    actual_length: int
    initialized_buffer: bytes
    quiescent: bool
    event_error: int=0


@dataclass(frozen=True)
class PacketReceipt:
    plan: ReadPlan
    source: BulkRead
    data: bytes       # Valid prefix, even on a timeout/cancel; NOT success by itself.
    spill: bytes      # On fault: evidence only, never replayed automatically.
    count_known: bool
    ok: bool
    reason: str | None


class PacketFault(RuntimeError): pass


class PacketReservoir:
    """Single-threaded, single stream. Input packet size is explicit metadata.

    A failure is permanent for delivery. A pending plan may still accept a
    quiescent final result as evidence, but never revives the stream. No reset,
    EOF inference, keepalive, background prefetch, or write padding.
    """
    def __init__(self,packet_size):
        _integer(packet_size,1,1024,'packet size')
        if packet_size & (packet_size-1): raise ValueError('Packet size must be a power of two')
        self._packet_size=packet_size; self._spill=b''; self._pending=None; self._failed=False; self._last=None

    @property
    def packet_size(self): return self._packet_size
    @property
    def pending(self): return self._pending
    @property
    def failed(self): return self._failed
    @property
    def pending_bytes(self): return len(self._spill)
    @property
    def retained_spill(self): return self._spill
    @property
    def last_receipt(self): return self._last

    def _ready(self):
        if self._failed: raise PacketFault('Failed packet stream; no replay or automatic recovery')

    def take(self,max_bytes):
        _integer(max_bytes,1,MAX_TRANSFER,'logical read limit'); self._ready()
        if self._pending is not None: raise PacketFault('Physical read still pending')
        data=self._spill[:max_bytes]; self._spill=self._spill[len(data):]
        return data # Empty is NOT EOF. Use pending_bytes to decide on a new plan.

    def plan(self,max_bytes):
        _integer(max_bytes,1,MAX_TRANSFER,'logical read limit'); self._ready()
        if self._pending is not None or self._spill: raise PacketFault('Consume buffered bytes before another USB read')
        capacity=((max_bytes+self.packet_size-1)//self.packet_size)*self.packet_size
        self._pending=ReadPlan(max_bytes,capacity)
        return self._pending

    def before_write(self):
        """Mandatory future backend preflight, NOT itself a write.

        Refuse known preexisting input rather than misattribute a buffered ACK
        to a command not yet sent. Conservative: may also refuse CANCEL with
        buffered scan events. No automatic drain/discard. This cannot detect
        stale replies still queued in the device/OS and is not job identity.
        """
        self._ready()
        if self._pending is not None or self._spill:
            self._failed=True
            raise PacketFault('Pending/preexisting input before write; preserve it, do not guess ACK attribution')

    def content_failed(self):
        self._failed=True # Retain pending and spill; no data repair or native cancellation.

    def accept(self,plan,report):
        if plan is not self._pending or not isinstance(plan,ReadPlan): raise ValueError('Current identity-bound read plan required')
        if (not isinstance(report,BulkRead) or type(report.quiescent) is not bool or
            type(report.actual_length) is not int or type(report.event_error) is not int or
            type(report.status) not in (int,TransferStatus) or
            type(report.initialized_buffer) is not bytes or len(report.initialized_buffer)!=plan.usb_capacity):
            self._failed=True; raise PacketFault('Malformed physical completion; plan retained')
        if not report.quiescent:
            self._failed=True; raise PacketFault('Callback observed is not enough; event dispatch must have returned')
        trusted=(report.status in (TransferStatus.COMPLETED,TransferStatus.TIMED_OUT,TransferStatus.CANCELLED)
                 and 0<=report.actual_length<=plan.usb_capacity)
        valid=report.initialized_buffer[:report.actual_length] if trusted else b''
        data=valid[:plan.logical_limit]; spill=valid[len(data):]
        ok=(trusted and report.status==TransferStatus.COMPLETED and not report.event_error and not self._failed)
        reason=None if ok else ('untrusted-count-or-status' if not trusted else
                               'event-dispatch-error' if report.event_error else
                               'prior-stream-failure' if self._failed else 'transfer-not-completed-successfully')
        receipt=PacketReceipt(plan,report,data,spill,trusted,ok,reason)
        self._pending=None; self._spill=spill; self._last=receipt
        if not ok: self._failed=True
        return receipt
