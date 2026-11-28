"""Finite synthetic channel -> framing -> session -> pixel rows demonstration.

NOT a production scheduler: ordering, deadlines and reply list are explicit.
No hardware template, backend, discovery, service arbitration or device access.
"""
import hashlib
import json
from .scanner_transport import BoundedChannel,TransportFault,WriteResult,intent_segments
from .scanner_transport_simulation import ManualClock,ScriptedBackend
from .scanner_settings import ScanJobSettings
from .scanner_wire import Frame,WireHeader,ImageDataHeader,MAGIC
from .scanner_session import ScanSession,SessionError
from .scanner_rows import RowSpec,RowAssembler

SETTINGS=ScanJobSettings(tuple(range(25)))  # Synthetic and NOT safe device defaults.


def frame(op,payload=b''):
    return Frame(WireHeader((MAGIC,op,11,22,0,len(payload),33,44)),payload)


def normal_demo():
    events=[frame(9,SETTINGS.to_wire()),frame(10),frame(11),
            frame(5,ImageDataHeader((6,0,0,1,3,4)).to_wire()+b'abcXdefY'),
            frame(14),frame(13),frame(12)]
    incoming=b''.join(f.to_wire() for f in [frame(0),frame(7),frame(2),*events,frame(1)])
    clock=ManualClock()
    backend=ScriptedBackend(clock,incoming=incoming,read_sizes=[0,3,7,1,5]*100)
    channel=BoundedChannel(backend,clock); channel.claim(100)
    session=ScanSession(SETTINGS); session.begin(clock.value)
    rows=RowAssembler(RowSpec('gray8',3,4)); pixels=[]; source=bytearray(); issued=[]

    def exchange(expected):
        intent=session.intent
        assert intent is not None and int(intent.operation)==expected
        session.tick(clock.value)  # Validate the shared clock BEFORE any mock write.
        header=frame(expected,intent.payload).header  # Every word explicitly synthetic.
        receipt=channel.write_segments(intent_segments(intent,header),intent.deadline_ms)
        session.record_send(intent.ticket,receipt.outcome,channel.now_ms)
        issued.append(expected)
        session.receive(channel.read_frame(100),channel.now_ms)

    for op in (0,7,2): exchange(op)
    for expected in events:
        session.tick(clock.value)
        observed=channel.read_frame(100)
        assert observed==expected
        delivery=session.receive(observed,channel.now_ms)
        if delivery.kind=='image':
            rows.push_frame(delivery.frame)
            while (row:=rows.pop_row()) is not None:
                pixels.append(row.pixels)
                source.extend(row.sources[0].data)
    summary=rows.finish(expected_rows=2)
    exchange(1)
    assert backend.offset==len(incoming)
    channel.close(100)
    assert pixels==[b'abc',b'def'] and source==b'abcXdefY'
    return {'mock_command_order':issued,'mock_write_segment_lengths':[len(e[1]) for e in backend.events if e[0]=='write'],
            'phase':session.phase.value,'outcome':session.outcome.value,
            'scanner_ownership':session.ownership.value,'local_channel_lease':channel.lease.value,
            'rows':summary.rows,'pixel_hex':[p.hex() for p in pixels],
            'source_sha256':hashlib.sha256(source).hexdigest(),'hardware_io_calls':0}


def failed_write_demo(*,unsettled=False):
    clock=ManualClock()
    backend=ScriptedBackend(clock,writes=[WriteResult(0 if unsettled else 7,settled=not unsettled,error='synthetic-io')])
    channel=BoundedChannel(backend,clock); channel.claim(100)
    session=ScanSession(SETTINGS); intent=session.begin(clock.value)
    try:
        channel.write_segments(intent_segments(intent,frame(0).header),intent.deadline_ms)
    except TransportFault as fault:
        receipt=fault.receipt
        try:
            session.record_send(intent.ticket,receipt.outcome,fault.at_ms)
        except SessionError:
            pass
        else:
            raise AssertionError('Uncertain write must not advance')
    else:
        raise AssertionError('Scripted write fault not raised')
    if unsettled:
        try: channel.close(100)
        except RuntimeError: pass
        else: raise AssertionError('Cannot close under potentially active I/O')
    else:
        channel.close(100)  # LOCAL ONLY; deliberately no scanner RELEASE.
    return {'scanner_ownership':session.ownership.value,'outcome':session.outcome.value,
            'local_channel_lease':channel.lease.value,'possibly_inflight':channel.possibly_inflight,
            'confirmed_bytes':receipt.confirmed_bytes,'write_calls':receipt.calls,
            'automatic_retry':False,'local_close_calls':sum(e[0]=='close' for e in backend.events),
            'retained_write_bytes':len(channel.retained_write or b''),'hardware_io_calls':0}


def main():
    print(json.dumps({'scope':'finite in-memory scripts only; no device or vendor execution',
                      'normal':normal_demo(),'short_lock_write':failed_write_demo(),
                      'unsettled_lock_write':failed_write_demo(unsettled=True)},indent=2))


if __name__=='__main__': main()
