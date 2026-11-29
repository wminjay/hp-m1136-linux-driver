# SPDX-License-Identifier: GPL-2.0-or-later
"""One caller-authorized scan attempt with private files and explicit outcomes.

Injected backend factories make tests device-free. Production callers must
coordinate services/identity first. No retries or resets. A fresh GET must
produce the reviewed SET before any protocol LOCK/SET/START is attempted.
"""
from dataclasses import asdict,is_dataclass
from enum import Enum
import hashlib
import time

from .scanner_capture import CaptureFault,SinglePageCapture,flatbed_settings
from .scanner_capture_files import CaptureFiles,encoded
from .scanner_bridge import BridgeFault
from .scanner_settings import ScanJobSettings,ScanRect
from .scanner_session import Phase,Outcome
from .scanner_transport import BoundedChannel,Policy,Lease,TransportFault
from .scanner_wire import WireHeader,MAGIC


class SettingsChanged(ValueError):
    pass


def json_fact(value):
    if isinstance(value,Enum):return value.value
    if is_dataclass(value):return json_fact(asdict(value))
    if isinstance(value,dict):return {key:json_fact(item) for key,item in value.items()}
    if isinstance(value,(list,tuple)):return [json_fact(item) for item in value]
    if value is None or type(value) in (bool,int,str):return value
    raise TypeError('Non-data result fact')


def monotonic_ms():return time.monotonic_ns()//1_000_000


def plan(template,rect,expected_rows=None,expected_width=None,*,mode='Gray8',dpi=150):
    if type(template) is not bytes:raise TypeError('Immutable reviewed settings required')
    settings=flatbed_settings(ScanJobSettings.from_wire(template),rect,mode,dpi=dpi)
    # Constructing the capture validates explicit pixel expectations without I/O.
    SinglePageCapture(settings,None,lambda:0,expected_rows=expected_rows,expected_width=expected_width)
    schema = 'm1136-one-rgb-scan-v1' if mode == 'RGB8' else 'm1136-one-gray-scan-v1'
    return dict(schema=schema,template_sha256=hashlib.sha256(template).hexdigest(),
                settings_sha256=hashlib.sha256(settings.to_wire()).hexdigest(),resolution_dpi=dpi,mode=mode,source='Flatbed',
                rect=[rect.top,rect.left,rect.bottom,rect.right],expected_rows=expected_rows,expected_width=expected_width,
                physical_roi_verified=False,automatic_retry=False)


def run(output,template,rect,backend_factory,*,clock=monotonic_ms,expected_rows=None,expected_width=None,stop=lambda:False,
        mode='Gray8',dpi=150,before_lock=lambda:None):
    prepared=plan(template,rect,expected_rows,expected_width,mode=mode,dpi=dpi)
    settings=flatbed_settings(ScanJobSettings.from_wire(template),rect,mode,dpi=dpi)
    capture=None;query=None;backend=None;query_backend=None;cancel_requested=False
    frame_cursor=0;command_cursor=0;native_cursors={}
    result=dict(result='scan-not-completed',plan=prepared,scan_may_have_started=False,protocol_complete=False,
                protocol_ownership='none',local_closed=False,physical_roi_verified=False,safe_to_retry=False,
                settings_comparison='projected-set-v1')
    with CaptureFiles(output,full_color=(dpi>=300 and mode=='RGB8')) as files:
        files.put('plan.json',encoded(prepared));files.put('reviewed-template.bin',template);files.put('requested-settings.bin',settings.to_wire())
        files.event('attempt-reserved',template_sha256=prepared['template_sha256'],settings_sha256=prepared['settings_sha256'])
        def advance():
            if capture.state.send_pending:
                frame=capture.command_frame();leaf='command-%06d.bin'%len(capture.commands)
                files.put(leaf,frame.to_wire());files.event('command-intent',operation=frame.header.operation,file=leaf)
                if frame.header.operation==2:result['scan_may_have_started']=True
            # Persist command intents before USB writes. Image histories are
            # already bounded in memory and are written after the final read.
            return capture.step()
        def native(which,instance):
            if instance is None:return
            history=getattr(instance,'history',())
            start=native_cursors.get(which,0)
            for index,evidence in enumerate(history[start:],start):
                leaf=None
                if evidence.data:
                    leaf='%s-native-%06d.bin'%(which,index);files.put(leaf,evidence.data)
                files.event('native-return',context=which,index=index,operation=evidence.operation,
                            result=evidence.result,native=evidence.native,data_file=leaf)
                native_cursors[which]=index+1
        def observations():
            nonlocal frame_cursor,command_cursor
            native('query',query_backend);native('capture',backend)
            if capture is None:return
            while frame_cursor<len(capture.frames):
                frame=capture.frames[frame_cursor];leaf='frame-%06d.bin'%frame_cursor
                files.put(leaf,frame.to_wire());files.event('frame-return',index=frame_cursor,operation=frame.header.operation,file=leaf)
                frame_cursor+=1
            while command_cursor<len(capture.commands):
                command=capture.commands[command_cursor]
                files.event('command-observation',index=command_cursor,operation=command.frame.header.operation,
                            receipt=json_fact(command.receipt));command_cursor+=1
        try:
            if stop():
                result.update(result='cancelled-before-open',local_closed=True)
            else:
                query_backend=backend_factory();query=BoundedChannel(query_backend,clock,policy=Policy(max_payload=100))
                deadline=clock()+30000
                files.event('settings-channel-open-intent');query.claim(deadline);native('query',query_backend)
                request=WireHeader((MAGIC,6,0,0,0,0,0,0)).to_wire()
                files.put('query-command.bin',request);files.event('settings-get-intent')
                query.write_segments((request,),deadline);native('query',query_backend)
                reply=query.read_frame(deadline);native('query',query_backend);files.put('query-reply.bin',reply.to_wire())
                trailing = getattr(query_backend, 'retained_spill', b'')
                if trailing:
                    files.event('unexpected-settings-tail', bytes=len(trailing))
                    raise ValueError('Unexpected bytes after settings reply')
                if reply.header.operation!=6 or reply.header.status!=0 or len(reply.payload)!=100:
                    raise ValueError('Unexpected settings reply')
                files.put('device-settings.bin',reply.payload)
                files.event('settings-channel-close-intent');query.close(clock()+5000);native('query',query_backend)
                try:
                    fresh_settings = flatbed_settings(ScanJobSettings.from_wire(reply.payload), rect, mode, dpi=dpi)
                except ValueError as exc:
                    raise SettingsChanged('Device settings no longer support the reviewed scan') from exc
                if fresh_settings != settings:
                    raise SettingsChanged('Device settings changed bytes preserved in the reviewed SET')
                files.event('settings-match-return')
                if stop():
                    files.event('cancelled-after-settings')
                    result.update(result='cancelled-after-settings',cancel_requested=True)
                else:
                    before_lock()
                    backend=backend_factory()
                    capture=SinglePageCapture(settings,backend,clock,expected_rows=expected_rows,expected_width=expected_width)
                    files.event('scan-channel-open-intent');capture.begin();native('capture',backend)
                    for _ in range(20000):
                        state=capture.state
                        if stop() and not cancel_requested and state.phase!=Phase.DONE:
                            cancel_requested=True;files.event('cancel-request-intent')
                            accepted=capture.bridge.cancel();files.event('cancel-request-return',accepted=accepted)
                        if advance() in ('local-close','finished'):break
                    else:raise RuntimeError('Capture step budget exceeded')
                    state=capture.state
                    result.update(state=json_fact(state),protocol_ownership=state.scanner_ownership.value,
                                  local_closed=state.local_lease==Lease.NONE,cancel_requested=cancel_requested)
                    if state.outcome==Outcome.CANCELLED and state.local_lease==Lease.NONE and state.scanner_ownership.value=='none':
                        result['result']='scan-cancelled-and-closed'
                    else:
                        page=capture.result();image=page.pnm()
                        extension = 'ppm' if mode == 'RGB8' else 'pgm'
                        files.put(f'image.{extension}',image)
                        result.update(result='scan-complete-and-closed',protocol_complete=True,width=page.width,height=page.height,
                                      rows=json_fact(page.rows),
                                      reported_settings_sha256=hashlib.sha256(page.reported.to_wire()).hexdigest())
                        result[f'{extension}_sha256'] = hashlib.sha256(image).hexdigest()
                        del page, image
        except BaseException as exc:
            result.update(error=type(exc).__name__,reason=str(exc)[:256])
            if isinstance(exc,SettingsChanged):result['result']='settings-changed-before-lock'
            fault=exc.transport_fault if isinstance(exc,BridgeFault) else None
            # GET does not take the protocol scan lock. Close its known, settled
            # local channel once; never close through a potentially active call.
            if query is not None and query.lease==Lease.HELD and not query.possibly_inflight:
                try:
                    files.event('failed-settings-channel-close-intent');query.close(clock()+5000)
                except BaseException as close_exc:result['query_close_error']=type(close_exc).__name__
            if capture is not None:
                state=capture.state
                if isinstance(exc,CaptureFault) and state.cleanup_advice=='explicit-cancel-then-release':
                    try:
                        files.event('rejected-image-cleanup-intent')
                        capture.request_cleanup()
                        # The session permits at most 64 drained frames, one
                        # cancel and one release, with its original deadline.
                        for _ in range(70):
                            if advance() in ('local-close','finished'):break
                        else:raise RuntimeError('Capture cleanup step budget exceeded')
                        state=capture.state
                        if state.phase==Phase.DONE and state.scanner_ownership.value=='none' and state.local_lease==Lease.NONE:
                            result['result']='scan-rejected-and-closed'
                    except Exception as cleanup_exc:
                        result['cleanup_error']=str(cleanup_exc)[:256]
                        state=capture.state
                if state.local_lease==Lease.HELD and not state.possibly_inflight:
                    # Host close does not clear the scanner's protocol ownership.
                    try:
                        files.event('failed-scan-channel-close-intent')
                        capture.bridge.close_local(clock()+5000)
                    except BaseException as close_exc:
                        result['capture_close_error']=type(close_exc).__name__
                    state=capture.state
                result.update(state=json_fact(state),protocol_ownership=state.scanner_ownership.value,
                              local_closed=state.local_lease==Lease.NONE)
            if isinstance(exc,TransportFault) and exc.received:files.put('query-fault-received.bin',exc.received)
            if fault is not None:
                received=fault.received[:16*1024*1024]
                result.update(transport_reason=str(fault)[:256],transport_backend_error=fault.backend_error,
                              transport_evidence_truncated=fault.evidence_truncated or len(received)<len(fault.received))
                if received:files.put('capture-fault-received.bin',received)
        if result['result'] == 'scan-complete-and-closed':
            with files.batch_observations():
                observations()
        else:
            observations()
        if capture is not None and capture.pixel_rows and result['result']!='scan-complete-and-closed':
            files.put('pixels.partial',b''.join(capture.pixel_rows))
        result['query_local_closed']=query is None or query.lease==Lease.NONE
        if capture is None:result['local_closed']=result['query_local_closed']
        result['native_pending']=bool(getattr(query_backend,'possibly_inflight',False) or getattr(backend,'possibly_inflight',False) or
                                      (query is not None and query.possibly_inflight) or
                                      (capture is not None and capture.state.possibly_inflight))
        result['native_context_records']=dict(native_cursors)
        receipt=files.finish(result)
    return dict(result,manifest_sha256=receipt['sha256'],output=str(output))
