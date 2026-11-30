# SPDX-License-Identifier: GPL-2.0-or-later
"""One caller-authorized scan attempt with private files and explicit outcomes.

Injected backend factories make tests device-free. Production callers must
coordinate services/identity first. No retries or resets. A fresh GET must
produce the reviewed SET before any protocol LOCK/SET/START is attempted.
"""
from dataclasses import asdict,is_dataclass
from enum import Enum
import hashlib
from pathlib import Path
import time

from .scanner_capture import CaptureAuthorizationFault,CaptureFault,SinglePageCapture,flatbed_settings
from .scanner_capture_files import CaptureFiles,PixelSpool,encoded
from .scanner_bridge import BridgeFault
from .scanner_settings import ScanJobSettings,ScanRect
from .scanner_session import Phase,Outcome
from .scanner_transport import BoundedChannel,Policy,Lease,TransportFault
from .scanner_wire import WireHeader,MAGIC
from . import scanner_capture_profile as full_platen


OBSERVATION_BATCH_BYTES = 1024 * 1024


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


def plan(template,rect,expected_rows=None,expected_width=None,*,mode='Gray8',dpi=150,profile=None):
    if type(template) is not bytes:raise TypeError('Immutable reviewed settings required')
    settings=flatbed_settings(ScanJobSettings.from_wire(template),rect,mode,dpi=dpi,profile=profile)
    # Constructing the capture validates explicit pixel expectations without I/O.
    SinglePageCapture(settings,None,lambda:0,expected_rows=expected_rows,expected_width=expected_width,
                      profile=profile,frame_sink=lambda _:None,row_sink=lambda _:None)
    schema = 'm1136-one-rgb-scan-v1' if mode == 'RGB8' else 'm1136-one-gray-scan-v1'
    prepared=dict(schema=schema,template_sha256=hashlib.sha256(template).hexdigest(),
                settings_sha256=hashlib.sha256(settings.to_wire()).hexdigest(),resolution_dpi=dpi,mode=mode,source='Flatbed',
                rect=[rect.top,rect.left,rect.bottom,rect.right],expected_rows=expected_rows,expected_width=expected_width,
                physical_roi_verified=False,automatic_retry=False)
    if profile is not None:prepared['profile']=profile
    return prepared


def run(output,template,rect,backend_factory,*,clock=monotonic_ms,expected_rows=None,expected_width=None,stop=lambda:False,
        mode='Gray8',dpi=150,before_lock=lambda:None,profile=None,capture_backend_factory=None,configuration_only=False,
        authorize_start=None):
    if isinstance(profile,str) and profile in full_platen.CONFIGURATIONS_1200 and not configuration_only:
        raise ValueError('The 1200 dpi profile is available only through configuration')
    if isinstance(profile,str) and profile in full_platen.ACQUISITIONS_1200 and authorize_start is None:
        raise ValueError('1200 dpi capture requires an independent configuration receipt')
    prepared=plan(template,rect,expected_rows,expected_width,mode=mode,dpi=dpi,profile=profile)
    settings=flatbed_settings(ScanJobSettings.from_wire(template),rect,mode,dpi=dpi,profile=profile)
    full_platen_candidate=profile in full_platen.MODES
    roi_1200=full_platen.ACQUISITIONS_1200.get(profile)
    first_image_candidate=roi_1200 is not None and bool(roi_1200.first_image_ms)
    archive=roi_1200.archive if roi_1200 else None
    if archive is not None:
        full_platen.require_capture_space(Path(output).parent,archive=archive)
    capture=None;query=None;backend=None;query_backend=None;cancel_requested=False
    frame_cursor=0;native_cursors={};native_discarded={};capture_deadline=None;capture_first_image_wait=False
    result=dict(result='scan-not-completed',plan=prepared,scan_may_have_started=False,protocol_complete=False,
                protocol_ownership='none',local_closed=False,physical_roi_verified=False,safe_to_retry=False,
                settings_comparison='projected-set-v1')
    with CaptureFiles(output,full_color=(dpi>=300 and mode=='RGB8'),
                      full_platen_candidate=full_platen_candidate,archive=archive) as files, PixelSpool(files) as pixels:
        files.put('plan.json',encoded(prepared));files.put('reviewed-template.bin',template);files.put('requested-settings.bin',settings.to_wire())
        files.event('attempt-reserved',template_sha256=prepared['template_sha256'],settings_sha256=prepared['settings_sha256'])
        def advance():
            nonlocal capture_deadline,capture_first_image_wait
            state=capture.state
            capture_deadline=state.deadline_ms
            if first_image_candidate:
                capture_first_image_wait=capture.bridge.first_image_read_ms is not None
            if state.send_pending:
                frame=capture.command_frame();leaf='command-%06d.bin'%len(capture.commands)
                files.put(leaf,frame.to_wire());files.event('command-intent',operation=frame.header.operation,file=leaf)
                if frame.header.operation==2:result['scan_may_have_started']=True
            # Command intents above remain synchronous. Observations are
            # transferred to files and synced in bounded batches.
            try:
                return capture.step()
            finally:
                if not files.failed:
                    with files.defer_observations():
                        native('capture',backend)
                    if files.observation_bytes == 0 or files.observation_bytes >= OBSERVATION_BATCH_BYTES:
                        sync_capture()
        def native(which,instance):
            if instance is None:return
            history=getattr(instance,'history',())
            start=native_cursors.get(which,0)
            first=start-native_discarded.get(which,0)
            for index,evidence in enumerate(history[first:],start):
                leaf=None
                if evidence.data:
                    leaf='%s-native-%06d.bin'%(which,index);files.put(leaf,evidence.data)
                files.event('native-return',context=which,index=index,operation=evidence.operation,
                            result=evidence.result,native=evidence.native,data_file=leaf)
                native_cursors[which]=index+1
        def discard_synced(which,instance):
            discard=getattr(instance,'discard_history',None)
            end=native_cursors.get(which,0)
            count=end-native_discarded.get(which,0)
            if callable(discard) and count:
                discard(count)
                native_discarded[which]=end
        def sync_capture():
            files.flush_observations()
            discard_synced('capture',backend)
        def record_frame(frame):
            nonlocal frame_cursor
            leaf='frame-%06d.bin'%frame_cursor
            with files.defer_observations():
                files.put_chunks(leaf,32+len(frame.payload),(frame.header.to_wire(),frame.payload))
                files.event('frame-return',index=frame_cursor,operation=frame.header.operation,file=leaf)
            frame_cursor+=1
        def close_failed_channel(event,close):
            try:
                if not files.failed:
                    files.event(event)
            finally:
                close(clock()+5000)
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
                discard_synced('query',query_backend)
                try:
                    fresh_settings = flatbed_settings(ScanJobSettings.from_wire(reply.payload), rect, mode, dpi=dpi,profile=profile)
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
                    backend=(backend_factory if capture_backend_factory is None else capture_backend_factory)()
                    capture=SinglePageCapture(settings,backend,clock,expected_rows=expected_rows,expected_width=expected_width,
                                              frame_sink=record_frame,row_sink=pixels.append,profile=profile,
                                              authorize_start=authorize_start)
                    files.event('scan-channel-open-intent');capture.begin();native('capture',backend)
                    discard_synced('capture',backend)
                    for _ in range(20000):
                        state=capture.state
                        if stop() and not cancel_requested and state.phase!=Phase.DONE:
                            cancel_requested=True;files.event('cancel-request-intent')
                            accepted=capture.bridge.cancel();files.event('cancel-request-return',accepted=accepted)
                        try:
                            if advance() in ('local-close','finished'):break
                        except CaptureAuthorizationFault as exc:
                            cancel_requested=True;files.event('cancel-request-intent',reason=str(exc))
                            accepted=capture.bridge.cancel();files.event('cancel-request-return',accepted=accepted)
                            if not accepted:raise
                    else:raise RuntimeError('Capture step budget exceeded')
                    state=capture.state
                    result.update(state=json_fact(state),protocol_ownership=state.scanner_ownership.value,
                                  local_closed=state.local_lease==Lease.NONE,cancel_requested=cancel_requested)
                    if state.outcome==Outcome.CANCELLED and state.local_lease==Lease.NONE and state.scanner_ownership.value=='none':
                        result['result']='scan-cancelled-and-closed'
                    else:
                        width,height=capture.completed_geometry()
                        if pixels.size!=capture.summary.pixel_bytes:
                            raise CaptureFault('Pixel spool length does not match the capture')
                        extension = 'ppm' if mode == 'RGB8' else 'pgm'
                        magic = 'P6' if mode == 'RGB8' else 'P5'
                        image=pixels.save(f'image.{extension}',f'{magic}\n{width} {height}\n255\n'.encode('ascii'))
                        result.update(result='scan-complete-and-closed',protocol_complete=True,width=width,height=height,
                                      rows=json_fact(capture.summary),
                                      reported_settings_sha256=hashlib.sha256(capture.reported.to_wire()).hexdigest())
                        result[f'{extension}_sha256'] = image['sha256']
        except BaseException as exc:
            result.update(error=type(exc).__name__,reason=str(exc)[:256])
            if full_platen_candidate and isinstance(exc,BridgeFault) and exc.session_error is not None:
                result['session_reason']=exc.session_error.failure.reason
            if isinstance(exc,SettingsChanged):result['result']='settings-changed-before-lock'
            fault=exc.transport_fault if isinstance(exc,BridgeFault) else None
            # GET does not take the protocol scan lock. Close its known, settled
            # local channel once; never close through a potentially active call.
            if query is not None and query.lease==Lease.HELD and not query.possibly_inflight:
                try:
                    close_failed_channel('failed-settings-channel-close-intent',query.close)
                except BaseException as close_exc:result['query_close_error']=type(close_exc).__name__
            if capture is not None:
                state=capture.state
                if files.failed and state.phase not in (Phase.NEW,Phase.DONE,Phase.FAILED):
                    # Stop protocol progression without issuing an unlogged
                    # command. Preserve possible device ownership for recovery.
                    try:
                        capture.bridge.content_failed('Local scan evidence storage failed')
                    except BridgeFault:
                        pass
                    state=capture.state
                if not files.failed and isinstance(exc,CaptureFault) and state.cleanup_advice=='explicit-cancel-then-release':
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
                        close_failed_channel('failed-scan-channel-close-intent',capture.bridge.close_local)
                    except BaseException as close_exc:
                        result['capture_close_error']=type(close_exc).__name__
                    state=capture.state
                result.update(state=json_fact(state),protocol_ownership=state.scanner_ownership.value,
                              local_closed=state.local_lease==Lease.NONE)
            if files.failed:raise
            if isinstance(exc,TransportFault) and exc.received:files.put('query-fault-received.bin',exc.received)
            if fault is not None:
                received=fault.received[:16*1024*1024]
                result.update(transport_reason=str(fault)[:256],transport_backend_error=fault.backend_error,
                              transport_evidence_truncated=fault.evidence_truncated or len(received)<len(fault.received))
                if (full_platen_candidate or first_image_candidate) and capture_deadline is not None and fault.at_ms is not None:
                    result.update(transport_deadline_ms=capture_deadline,transport_fault_at_ms=fault.at_ms)
                if first_image_candidate:
                    result['transport_first_image_wait']=capture_first_image_wait
                if received:files.put('capture-fault-received.bin',received)
        native('query',query_backend);discard_synced('query',query_backend)
        if capture is not None:
            with files.defer_observations():
                native('capture',backend)
                for index,command in enumerate(capture.commands):
                    files.event('command-observation',index=index,operation=command.frame.header.operation,
                                receipt=json_fact(command.receipt))
            sync_capture()
        if pixels.size and result['result']!='scan-complete-and-closed':
            pixels.save('pixels.partial')
        result['query_local_closed']=query is None or query.lease==Lease.NONE
        if capture is None:result['local_closed']=result['query_local_closed']
        result['native_pending']=bool(getattr(query_backend,'possibly_inflight',False) or getattr(backend,'possibly_inflight',False) or
                                      (query is not None and query.possibly_inflight) or
                                      (capture is not None and capture.state.possibly_inflight))
        result['native_context_records']=dict(native_cursors)
        receipt=files.finish(result)
    return dict(result,manifest_sha256=receipt['sha256'],output=str(output))
