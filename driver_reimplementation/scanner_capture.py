# SPDX-License-Identifier: GPL-2.0-or-later
"""Caller-driven single Gray8 page: protocol bridge -> lossless source -> pixels.

Each step performs at most one command or framed read, or local close. No
defaults/reset, resubmission, implicit cancellation, crop, padding or guessed
height. The caller must coordinate the device and preserve failed evidence.
"""
from dataclasses import dataclass
from .scanner_bridge import ScanBridge,BridgeFault
from .scanner_session import Limits,Phase,Outcome
from .scanner_transport import Policy,Lease
from .scanner_settings import ScanJobSettings,ScanRect
from .scanner_wire import Frame,WireHeader,MAGIC
from .scanner_rows import RowAssembler,RowSpec,RowSummary


def gray150_settings(template,rect):
    """Preserve unknown words; explicitly select 150dpi Gray8 and the given ROI.

    Coordinates remain hundredths of an inch. The initial flatbed profile is
    limited to 8.5 by 11.69 inches; reported generic bounds alone do not prove
    that a longer platen or an ADF exists. No device request is made here.
    """
    if type(template) is not ScanJobSettings or type(rect) is not ScanRect:raise TypeError('Explicit template and rectangle required')
    b=template.reported_rect
    if (template.source_selector_bits!=0 or not b.is_ordered or
        not 0<=rect.top<rect.bottom<=min(b.bottom,1169) or
        not 0<=rect.left<rect.right<=min(b.right,850) or rect.top<b.top or rect.left<b.left):
        raise ValueError('Rectangle/source outside the initial flatbed profile')
    return template.with_words({0x0c:150,0x3c:6,0x40:rect.top,0x44:rect.left,0x48:rect.bottom,0x4c:rect.right,0x60:0})


@dataclass(frozen=True)
class Command:
    frame: Frame
    receipt: object | None


@dataclass(frozen=True)
class CapturedPage:
    width: int
    height: int
    pixels: bytes
    rows: RowSummary
    requested: ScanJobSettings
    reported: ScanJobSettings
    frames: tuple[Frame,...]
    commands: tuple[Command,...]

    def pgm(self):
        return ('P5\n%d %d\n255\n'%(self.width,self.height)).encode()+self.pixels


class CaptureFault(RuntimeError):
    pass


class SinglePageCapture:
    """No I/O until begin; explicit step calls drive the selected transaction.

    Supports Gray8/150dpi initially. Real device/Windows coverage remains a
    separate requirement. A completed result requires EndPage, EndSheet,
    EndJob, acknowledged protocol RELEASE and a known local channel close.
    """
    def __init__(self,settings,backend,clock,*,expected_rows=None,expected_width=None,limits=Limits(),policy=Policy()):
        if (type(settings) is not ScanJobSettings or settings.resolution_dpi!=150 or
            settings.layout_code!=6 or settings.color_flag!=0 or settings.source_selector_bits!=0):
            raise ValueError('Explicit 150dpi Gray8 flatbed settings required')
        rect=settings.requested_rect
        if not 0<=rect.top<rect.bottom<=1169 or not 0<=rect.left<rect.right<=850:
            raise ValueError('ROI outside initial flatbed profile')
        if expected_rows is not None and (type(expected_rows) is not int or not 1<=expected_rows<=10000):
            raise ValueError('Positive explicit expected row count or None required')
        if expected_width is not None and (type(expected_width) is not int or not 1<=expected_width<=65536):
            raise ValueError('Positive explicit expected pixel width or None required')
        self.settings=settings;self.clock=clock;self.expected_rows=expected_rows;self.expected_width=expected_width
        self.bridge=ScanBridge(settings,backend,clock,limits=limits,policy=policy)
        self.frames=[];self.commands=[];self.reported=None;self.assembler=None;self.summary=None
        self.pixel_rows=[];self.failure=None;self._wire_bytes=0;self._pixel_bytes=0;self._begun=False

    @property
    def state(self):return self.bridge.state

    def command_frame(self):
        """Expose the next immutable command for a durable intent record."""
        if not self._begun or self.failure is not None or not self.state.send_pending:
            raise RuntimeError('No unsent command')
        intent=self.bridge.intent
        return Frame(WireHeader((MAGIC,int(intent.operation),0,0,0,len(intent.payload),0,0)),intent.payload)

    def begin(self):
        if self._begun:raise RuntimeError('Capture is single-use')
        self._begun=True
        try:return self.bridge.begin()
        except BaseException as exc:self.failure=exc;raise

    def _frame(self,frame):
        self.frames.append(frame);self._wire_bytes+=32+len(frame.payload)
        if self._wire_bytes>16*1024*1024 or len(self.frames)>8192:raise CaptureFault('Capture evidence budget exceeded')

    def _content(self,frame):
        op=frame.header.operation
        if op==9:
            self.reported=frame.settings()
            if (self.reported.resolution_dpi,self.reported.layout_code,self.reported.color_flag,self.reported.requested_rect)!=(
                self.settings.resolution_dpi,self.settings.layout_code,self.settings.color_flag,self.settings.requested_rect):
                raise CaptureFault('Device reported different selected scan settings')
        elif op==5:
            block=frame.image()
            if self.expected_width is not None and block.header.width_pixels!=self.expected_width:
                raise CaptureFault('Reported pixel width differs from explicit expected width')
            if self.assembler is None:
                self.assembler=RowAssembler(RowSpec('gray8',block.header.width_pixels,block.header.observed_plane_stride()),max_rows=10000)
            self.assembler.push_frame(frame)
            while (row:=self.assembler.pop_row()) is not None:
                self.pixel_rows.append(row.pixels)
                self._pixel_bytes+=len(row.pixels)
                if self._pixel_bytes>4*1024*1024:raise CaptureFault('Initial Gray8 pixel budget exceeded')
        elif op==14:
            if self.assembler is None:raise CaptureFault('EndPage without image rows')
            self.summary=self.assembler.finish(expected_rows=self.expected_rows)
            if self.summary.rows==0:raise CaptureFault('Empty page')

    def step(self):
        if not self._begun or self.failure is not None:raise RuntimeError('Capture not running')
        state=self.bridge.state
        try:
            if state.phase==Phase.DONE:
                if state.local_lease!=Lease.NONE:
                    self.bridge.close_local(self.clock()+5000);return 'local-close'
                return 'finished'
            if state.send_pending:
                intent=self.bridge.intent
                frame=self.command_frame()
                self.commands.append(Command(frame,None))
                receipt=self.bridge.send(intent,frame.header)
                self.commands[-1]=Command(frame,receipt);return 'command'
            delivery=self.bridge.poll();self._frame(delivery.frame)
            try:
                if delivery.kind in ('image','event'):self._content(delivery.frame)
            except Exception as exc:
                # A content rejection never becomes a successful partial page.
                # Preserve rows/frames and let the existing bridge record its
                # protocol ownership and explicit cleanup advice.
                try:self.bridge.content_failed(type(exc).__name__+': '+str(exc)[:200])
                except BridgeFault:pass
                raise CaptureFault(str(exc)) from exc
            return delivery.kind
        except BaseException as exc:
            self.failure=exc
            if isinstance(exc,BridgeFault) and exc.frame is not None:
                self._frame(exc.frame)
            raise

    def result(self):
        state=self.bridge.state
        if (self.failure is not None or state.phase!=Phase.DONE or state.outcome!=Outcome.PROTOCOL_COMPLETE or
            state.local_lease!=Lease.NONE or self.summary is None or self.reported is None):
            raise RuntimeError('Complete protocol, pixels, release and local close required')
        pixels=b''.join(self.pixel_rows);width=self.assembler.spec.width
        if len(pixels)!=width*self.summary.rows:raise CaptureFault('Pixel accounting mismatch')
        return CapturedPage(width,self.summary.rows,pixels,self.summary,self.settings,self.reported,tuple(self.frames),tuple(self.commands))
