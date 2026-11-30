# SPDX-License-Identifier: GPL-2.0-or-later
"""Configuration-only profile of the existing scan runner; START is prohibited.

GET is followed by LOCK/SET, then local pre-start cancellation and RELEASE.
The backend guard permits only the exact reviewed wire segments. This is not
an image capture, a settings readback test or a rollback of persistent defaults.
"""
from .scanner_capture import flatbed_settings
from .scanner_capture_profile import CONFIGURATIONS_1200
from .scanner_capture_run import run as capture_run,plan as capture_plan,monotonic_ms
from .scanner_settings import ScanJobSettings
from .scanner_transport import WriteResult
from .scanner_wire import WireHeader,MAGIC


def header(operation,size=0):return WireHeader((MAGIC,operation,0,0,0,size,0,0)).to_wire()


def plan(template,rect,*,profile=None):
    if profile is None:
        return capture_plan(template,rect)
    candidate = CONFIGURATIONS_1200.get(profile) if isinstance(profile, str) else None
    if candidate is None:
        raise ValueError('Unsupported configuration-only profile')
    return capture_plan(template,rect,mode=candidate.mode,dpi=1200,profile=profile)


class ConfigurationBackend:
    """Exact immutable OUT sequence around a caller-owned synchronous backend."""
    def __init__(self,backend,segments):
        segments=tuple(segments)
        if segments!=(header(6),) and not (len(segments)==4 and segments[:2]==(header(0),header(7,100)) and
                type(segments[2]) is bytes and len(segments[2])==100 and segments[3]==header(1)):
            raise ValueError('Only GET or LOCK/SET/RELEASE segments are permitted')
        self.backend=backend;self.segments=segments;self.position=0;self.failed=False
    @property
    def history(self):return getattr(self.backend,'history',())
    @property
    def retained_spill(self):return getattr(self.backend,'retained_spill',b'')
    @property
    def possibly_inflight(self):return getattr(self.backend,'possibly_inflight',False)
    def claim(self,timeout_ms):return self.backend.claim(timeout_ms)
    def read(self,handle,size,timeout_ms):
        if self.failed:raise RuntimeError('Configuration guard stopped')
        return self.backend.read(handle,size,timeout_ms)
    def write(self,handle,data,timeout_ms):
        if self.failed or self.position>=len(self.segments) or data!=self.segments[self.position]:
            self.failed=True;raise ValueError('Unplanned configuration write; nothing submitted')
        try:result=self.backend.write(handle,data,timeout_ms)
        except BaseException:self.failed=True;raise
        if (type(result) is WriteResult and result.settled and not result.error and
                type(result.count) is int and result.count==len(data)):
            self.position+=1
        else:self.failed=True
        return result
    def close(self,handle,timeout_ms):return self.backend.close(handle,timeout_ms)


def run(output,template,rect,backend_factory,*,clock=monotonic_ms,profile=None):
    prepared=plan(template,rect,profile=profile)  # Validate before any file or backend creation.
    dpi=prepared['resolution_dpi']
    mode=prepared['mode']
    settings=flatbed_settings(ScanJobSettings.from_wire(template),rect,mode=mode,dpi=dpi,profile=profile).to_wire()
    sequences=((header(6),),(header(0),header(7,100),settings,header(1)))
    guarded=[]
    def factory():
        if len(guarded)>=2:raise RuntimeError('Configuration context budget')
        b=ConfigurationBackend(backend_factory(),sequences[len(guarded)]);guarded.append(b);return b
    # SET's header and payload must have fully returned before requesting the
    # existing session's cancellation. The SET ACK then offers RELEASE directly.
    def stop():return len(guarded)==2 and guarded[1].position>=3
    result=capture_run(output,template,rect,factory,clock=clock,stop=stop,mode=mode,dpi=dpi,profile=profile,
                       configuration_only=profile in CONFIGURATIONS_1200)
    complete=(result['result']=='scan-cancelled-and-closed' and len(guarded)==2 and
              guarded[1].position==4 and result['protocol_ownership']=='none' and
              result['local_closed'] and not result['native_pending'] and not result['scan_may_have_started'])
    return dict(result,configuration_only=True,configuration_complete=complete,
                permitted_operations=[6,0,7,1],guarded_segment_counts=[g.position for g in guarded])
