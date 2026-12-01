# SPDX-License-Identifier: GPL-2.0-or-later
"""Caller-driven single 8-bit page: protocol bridge -> lossless source -> pixels.

Each step performs at most one command or framed read, or local close. No
defaults/reset, resubmission, implicit cancellation, crop, padding or guessed
height. The caller must coordinate the device and preserve failed evidence.
"""
from dataclasses import dataclass, replace
import hashlib
from .scanner_bridge import ScanBridge,BridgeFault
from .scanner_session import Limits,Phase,Outcome,Operation
from .scanner_transport import Policy,Lease
from .scanner_settings import ScanJobSettings,ScanRect
from .scanner_wire import Frame,WireHeader,MAGIC
from .scanner_rows import Layout,RowAssembler,RowSpec,RowSummary
from . import scanner_capture_profile as full_platen


PROFILES = {'Gray8': (6, 0, Layout.GRAY8), 'RGB8': (10, 1, Layout.BRG8_LINES)}
LAYOUTS = {(code, color): layout for code, color, layout in PROFILES.values()}
RESOLUTIONS = (75, 150, 300, 600)


def flatbed_settings(template, rect, mode='Gray8', *, dpi=150, profile=None):
    """Preserve unknown words while selecting the flatbed mode and ROI.

    Coordinates remain hundredths of an inch. The initial flatbed profile is
    limited to 8.5 by 11.69 inches; reported generic bounds alone do not prove
    that a longer platen or an ADF exists. No device request is made here.
    """
    if type(template) is not ScanJobSettings or type(rect) is not ScanRect:raise TypeError('Explicit template and rectangle required')
    if mode not in PROFILES:
        raise ValueError('Unsupported flatbed scan mode')
    layout_code, color, _ = PROFILES[mode]
    b=template.reported_rect
    if (template.source_selector_bits!=0 or not b.is_ordered or
        not 0<=rect.top<rect.bottom<=min(b.bottom,1169) or
        not 0<=rect.left<rect.right<=min(b.right,850) or rect.top<b.top or rect.left<b.left):
        raise ValueError('Rectangle/source outside the initial flatbed profile')
    edges=(rect.top,rect.left,rect.bottom,rect.right)
    qualified=(full_platen.reviewed_1200(full_platen.CONFIGURATIONS_1200,profile,mode,dpi,edges)
               or full_platen.reviewed_1200(full_platen.ACQUISITIONS_1200,profile,mode,dpi,edges))
    if type(dpi) is not int or (dpi not in RESOLUTIONS and not qualified):
        raise ValueError('Supported flatbed resolutions are 75, 150, 300 and 600 dpi')
    full = not qualified and full_platen.selected(profile,mode,dpi,edges)
    pixel_limit = full_platen.PIXELS if full else _pixel_limit(dpi)
    if qualified:
        pixel_limit = qualified.pixels
    _check_pixel_budget(rect, dpi, pixel_limit)
    settings = template.with_words({0x0c:dpi,0x3c:layout_code,0x40:rect.top,0x44:rect.left,0x48:rect.bottom,
                                    0x4c:rect.right,0x60:color})
    if qualified and not qualified.legacy_template_policy:
        if hashlib.sha256(settings.to_wire()).hexdigest() != qualified.set_sha256:
            raise ValueError('Template does not produce the reviewed 1200 dpi SET')
    return settings


def _pixel_limit(dpi):
    return (9 if dpi >= 300 else 4) * 1024 * 1024


def _check_pixel_budget(rect, dpi, limit):
    width = ((rect.right - rect.left) * dpi + 99) // 100
    height = ((rect.bottom - rect.top) * dpi + 99) // 100
    if width * height > limit:
        raise ValueError('Requested scan area exceeds the pixel budget at this resolution')


def settings150(template, rect, mode='Gray8'):
    return flatbed_settings(template, rect, mode)


def gray150_settings(template, rect):
    return settings150(template, rect)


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
        if self.requested.color_flag != 0:
            raise ValueError('PGM requires Gray8 pixels')
        return self.pnm()

    def pnm(self):
        magic = 'P6' if self.requested.color_flag else 'P5'
        return f'{magic}\n{self.width} {self.height}\n255\n'.encode('ascii') + self.pixels


class CaptureFault(RuntimeError):
    pass


class CaptureAuthorizationFault(CaptureFault):
    pass


class SinglePageCapture:
    """No I/O until begin; explicit step calls drive the selected transaction.

    Supports bounded Gray8 and RGB8 at 75, 150, 300 and 600 dpi. Real device/Windows coverage remains a
    separate requirement. A completed result requires EndPage, EndSheet,
    EndJob, acknowledged protocol RELEASE and a known local channel close.
    """
    def __init__(self,settings,backend,clock,*,expected_rows=None,expected_width=None,limits=Limits(),policy=Policy(),
                 frame_sink=None,row_sink=None,profile=None,authorize_start=None):
        if (type(settings) is not ScanJobSettings or
            (settings.layout_code, settings.color_flag) not in LAYOUTS or settings.source_selector_bits!=0):
            raise ValueError('Explicit Gray8 or RGB8 flatbed settings required')
        rect=settings.requested_rect
        if not 0<=rect.top<rect.bottom<=1169 or not 0<=rect.left<rect.right<=850:
            raise ValueError('ROI outside initial flatbed profile')
        color=bool(settings.color_flag)
        mode='RGB8' if color else 'Gray8'
        edges=(rect.top,rect.left,rect.bottom,rect.right)
        dpi=settings.resolution_dpi
        configuration=full_platen.reviewed_1200(full_platen.CONFIGURATIONS_1200,profile,mode,dpi,edges)
        self.configuration_only=configuration is not None
        self.roi_1200=full_platen.reviewed_1200(full_platen.ACQUISITIONS_1200,profile,mode,dpi,edges)
        reviewed=configuration or self.roi_1200
        if reviewed and not reviewed.legacy_template_policy:
            if hashlib.sha256(settings.to_wire()).hexdigest() != reviewed.set_sha256:
                raise ValueError('Settings differ from the reviewed 1200 dpi SET')
        self._authorize_start=authorize_start
        self._start_authorized=False
        if dpi not in RESOLUTIONS and not (self.configuration_only or self.roi_1200):
            raise ValueError('Explicit supported scan resolution required')
        if self.configuration_only and (expected_rows is not None or expected_width is not None):
            raise ValueError('Configuration-only access does not specify image dimensions')
        self.full_platen=not (self.configuration_only or self.roi_1200) and full_platen.selected(profile,mode,dpi,edges)
        self._pixel_limit=full_platen.PIXELS if self.full_platen else _pixel_limit(settings.resolution_dpi)
        self._wire_limit = (32 if settings.resolution_dpi >= 300 and color else 16) * 1024 * 1024
        self._max_rows=10000
        self._max_frames=full_platen.FRAMES
        if self.roi_1200:
            if expected_rows is not None or expected_width is not None:
                raise ValueError('Measure actual dimensions for the 1200 dpi candidate')
            self._pixel_limit=self.roi_1200.pixels
            self._wire_limit=self.roi_1200.wire_bytes
            self._max_rows=self.roi_1200.max_rows
            self._max_frames=self.roi_1200.max_frames
            if self.roi_1200.first_image_ms:
                limits=replace(limits,first_image_ms=self.roi_1200.first_image_ms)
            if self.roi_1200.archive:
                if frame_sink is None or row_sink is None:
                    raise ValueError('High-resolution strip requires spooled frames and pixels')
                limits=replace(limits,total_ms=self.roi_1200.total_ms)
                policy=Policy(max_payload=full_platen.FRAME_PAYLOAD)
        if self.full_platen:
            if frame_sink is None or row_sink is None:
                raise ValueError('Full platen candidate requires spooled frames and pixels')
            self._wire_limit=full_platen.WIRE_BYTES
            self._max_rows=full_platen.MAX_ROWS
            limits=replace(limits,total_ms=full_platen.TOTAL_MS)
            policy=Policy(max_payload=full_platen.FRAME_PAYLOAD)
        _check_pixel_budget(rect, settings.resolution_dpi,
                            configuration.pixels if configuration else self._pixel_limit)
        if expected_rows is not None and (type(expected_rows) is not int or not 1<=expected_rows<=10000):
            raise ValueError('Positive explicit expected row count or None required')
        if expected_width is not None and (type(expected_width) is not int or not 1<=expected_width<=65536):
            raise ValueError('Positive explicit expected pixel width or None required')
        if self.full_platen and ((expected_width is not None and not full_platen.MIN_WIDTH<=expected_width<=full_platen.MAX_WIDTH)
                                 or (expected_rows is not None and not full_platen.MIN_ROWS<=expected_rows<=full_platen.MAX_ROWS)):
            raise ValueError('Expected dimensions outside full platen candidate bounds')
        if expected_width and expected_rows and expected_width * expected_rows > self._pixel_limit:
            raise ValueError('Expected dimensions exceed the pixel budget')
        self.settings=settings;self.clock=clock;self.expected_rows=expected_rows;self.expected_width=expected_width
        self.layout = LAYOUTS[settings.layout_code, settings.color_flag]
        self.bridge=ScanBridge(settings,backend,clock,limits=limits,policy=policy)
        self.frames=[];self.commands=[];self.reported=None;self.assembler=None;self.summary=None
        self.pixel_rows=[];self.failure=None;self._wire_bytes=0;self._pixel_bytes=0;self._begun=False
        self._frame_sink=frame_sink if frame_sink is not None else self.frames.append
        self._row_sink=row_sink if row_sink is not None else self.pixel_rows.append
        self._spooled=frame_sink is not None or row_sink is not None
        self._frame_count=0
        self._cleaning_up=False

    @property
    def state(self):return self.bridge.state

    def command_frame(self):
        """Expose the next immutable command for a durable intent record."""
        if not self._begun or (self.failure is not None and not self._cleaning_up) or not self.state.send_pending:
            raise RuntimeError('No unsent command')
        intent=self.bridge.intent
        if intent.operation == Operation.START:
            if self.configuration_only:
                raise CaptureFault('1200 dpi configuration profile prohibits START')
            if self.roi_1200 and not self._start_authorized:
                if self._authorize_start is None:
                    raise CaptureAuthorizationFault('1200 dpi START requires an independent configuration receipt')
                try:self._authorize_start()
                except (OSError,ValueError) as exc:
                    raise CaptureAuthorizationFault('1200 dpi configuration receipt changed before START') from exc
                self._start_authorized=True
        return Frame(WireHeader((MAGIC,int(intent.operation),0,0,0,len(intent.payload),0,0)),intent.payload)

    def begin(self):
        if self._begun:raise RuntimeError('Capture is single-use')
        self._begun=True
        try:return self.bridge.begin()
        except BaseException as exc:self.failure=exc;raise

    def request_cleanup(self):
        if not isinstance(self.failure,CaptureFault) or self._cleaning_up:
            raise RuntimeError('Expected one rejected capture')
        self.bridge.request_cleanup()
        self._cleaning_up=True

    def _frame(self,frame):
        self._frame_sink(frame)
        self._frame_count+=1;self._wire_bytes+=32+len(frame.payload)
        if self._wire_bytes>self._wire_limit or self._frame_count>self._max_frames:raise CaptureFault('Capture evidence budget exceeded')

    def _content(self,frame):
        op=frame.header.operation
        if op==9:
            self.reported=frame.settings()
            if (self.reported.resolution_dpi,self.reported.layout_code,self.reported.color_flag,
                self.reported.requested_rect,self.reported.source_selector_bits)!=(
                self.settings.resolution_dpi,self.settings.layout_code,self.settings.color_flag,
                self.settings.requested_rect,self.settings.source_selector_bits):
                raise CaptureFault('Device reported different selected scan settings')
        elif op==5:
            block=frame.image()
            width=block.header.width_pixels
            if self.expected_width is not None and width!=self.expected_width:
                raise CaptureFault('Reported pixel width differs from explicit expected width')
            if self.assembler is None:
                stride=block.header.observed_plane_stride()
                if self.full_platen and (not full_platen.MIN_WIDTH<=width<=full_platen.MAX_WIDTH or stride>full_platen.MAX_STRIDE):
                    raise CaptureFault('Reported image width or stride outside full platen candidate bounds')
                if self.roi_1200 and (not self.roi_1200.min_width<=width<=self.roi_1200.max_width or
                                      stride>self.roi_1200.max_stride):
                    raise CaptureFault('Reported image width or stride outside the 1200 dpi ROI bounds')
                self.assembler=RowAssembler(RowSpec(self.layout,width,stride),max_rows=self._max_rows)
            self.assembler.push_frame(frame)
            while (row:=self.assembler.pop_row()) is not None:
                self._row_sink(row.pixels)
                self._pixel_bytes+=len(row.pixels)
                if self._pixel_bytes>self.assembler.spec.components*self._pixel_limit:
                    raise CaptureFault('8-bit pixel budget exceeded')
        elif op==14:
            if self.assembler is None:raise CaptureFault('EndPage without image rows')
            self.summary=self.assembler.finish(expected_rows=self.expected_rows)
            if self.summary.rows==0:raise CaptureFault('Empty page')
            if self.full_platen and not full_platen.geometry_ok(self.assembler.spec.width,self.summary.rows):
                raise CaptureFault('Reported image dimensions outside full platen candidate bounds')
            if self.roi_1200 and not self.roi_1200.geometry_ok(self.assembler.spec.width,self.summary.rows):
                raise CaptureFault('Reported image dimensions outside the 1200 dpi ROI bounds')

    def step(self):
        if not self._begun or (self.failure is not None and not self._cleaning_up):
            raise RuntimeError('Capture not running')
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
                if not self._cleaning_up and delivery.kind in ('image','event'):self._content(delivery.frame)
            except Exception as exc:
                # A content rejection never becomes a successful partial page.
                # Preserve rows/frames and let the existing bridge record its
                # protocol ownership and explicit cleanup advice.
                try:self.bridge.content_failed(type(exc).__name__+': '+str(exc)[:200])
                except BridgeFault:pass
                raise CaptureFault(str(exc)) from exc
            return delivery.kind
        except BaseException as exc:
            if self.failure is None:self.failure=exc
            if isinstance(exc,BridgeFault) and exc.frame is not None:
                self._frame(exc.frame)
            raise

    def completed_geometry(self):
        """Return actual dimensions only after complete protocol and local close."""
        state=self.bridge.state
        if (self.failure is not None or state.phase!=Phase.DONE or state.outcome!=Outcome.PROTOCOL_COMPLETE or
            state.local_lease!=Lease.NONE or self.summary is None or self.reported is None):
            raise RuntimeError('Complete protocol, pixels, release and local close required')
        width=self.assembler.spec.width;height=self.summary.rows
        if self._pixel_bytes!=width*height*self.assembler.spec.components:raise CaptureFault('Pixel accounting mismatch')
        return width,height

    def result(self):
        if self._spooled:raise RuntimeError('Capture uses external frame or row storage')
        width,height=self.completed_geometry()
        pixels=b''.join(self.pixel_rows)
        if len(pixels)!=self._pixel_bytes:raise CaptureFault('Pixel accounting mismatch')
        return CapturedPage(width,height,pixels,self.summary,self.settings,self.reported,
                            tuple(self.frames),tuple(self.commands))
