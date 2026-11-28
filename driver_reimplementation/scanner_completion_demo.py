"""Finite host-completion scripts, no USB, native buffers, workers or resets."""
import json
from .scanner_completion_simulation import CompletionBackend
from .scanner_transport_simulation import ManualClock,Step
from .scanner_transport import WriteResult,ReadResult,Policy
from .scanner_bridge import ScanBridge,BridgeFault
from .scanner_settings import ScanJobSettings
from .scanner_wire import WireHeader,Frame,MAGIC


def lock_frame(): return Frame(WireHeader((MAGIC,0,0,0,0,0,0,0)),b'')


def make(*,policy=Policy(),**scripts):
    clock=ManualClock(); backend=CompletionBackend(clock,**scripts)
    bridge=ScanBridge(ScanJobSettings(tuple(range(25))),backend,clock,policy=policy,recovery=True)
    bridge.begin()
    return bridge,backend,clock


def result(bridge,backend):
    s=bridge.state
    return {'phase':s.phase.value,'outcome':s.outcome.value,'scanner_ownership':s.scanner_ownership.value,
            'local_lease':s.local_lease.value,'possibly_inflight':s.possibly_inflight,
            'hard_stopped':s.hard_stopped,
            'mock_call_counts':{name:sum(e[0]==name for e in backend.events)
                                for name in ('write','read','host-cancel','reap','close')},
            'hardware_io_calls':0}


def cancelled_transfer_demo():
    bridge,backend,clock=make(writes=[WriteResult(0,settled=False,error='timeout')],
                             completions=[None,Step(WriteResult(7,error='cancelled'),3)])
    try: bridge.send(bridge.intent,lock_frame().header)
    except BridgeFault: pass
    else: raise AssertionError('Expected pending transfer')
    token=bridge.pending_io
    bridge.request_transfer_cancel(token,100)
    assert bridge.state.possibly_inflight
    assert not bridge.reap_pending(token,100).completed
    receipt=bridge.reap_pending(token,100)
    assert receipt.completed and receipt.final.count==7
    bridge.close_local(100)
    return {**result(bridge,backend),'final_call_count':receipt.final.count,
            'native_status_label':receipt.final.error,'session_resumed':False}


def never_completed_demo():
    bridge,backend,clock=make(policy=Policy(reap_calls=2),writes=[WriteResult(0,settled=False)])
    try: bridge.send(bridge.intent,lock_frame().header)
    except BridgeFault: pass
    token=bridge.pending_io
    for _ in range(2): assert not bridge.reap_pending(token,100).completed
    try: bridge.reap_pending(token,100)
    except BridgeFault: pass
    else: raise AssertionError('Expected observation budget exhaustion')
    try: bridge.close_local(100)
    except BridgeFault: pass
    else: raise AssertionError('Cannot close while transfer may still be active')
    return {**result(bridge,backend),'retained_ticket_bytes':len(token.outgoing),
            'external_recovery_required':True}


def late_read_demo():
    raw=lock_frame().to_wire()
    bridge,backend,clock=make(reads=[ReadResult(raw,settled=False)],
                             completions=[ReadResult(raw,error='cancelled')])
    bridge.send(bridge.intent,lock_frame().header)
    try: bridge.poll()
    except BridgeFault: pass
    else: raise AssertionError('Expected unsettled read')
    receipt=bridge.reap_pending(bridge.pending_io,100)
    assert receipt.initial.data==receipt.final.data==raw
    bridge.close_local(100)
    return {**result(bridge,backend),'initial_bytes':len(receipt.initial.data),
            'final_cumulative_bytes':len(receipt.final.data),'late_bytes_retained_not_replayed':True}


def main():
    print(json.dumps({'scope':'synthetic host transfer completion only; no native memory safety or device proof',
                      'cancel_then_complete':cancelled_transfer_demo(),
                      'never_complete':never_completed_demo(),'late_read':late_read_demo()},indent=2))


if __name__=='__main__': main()
