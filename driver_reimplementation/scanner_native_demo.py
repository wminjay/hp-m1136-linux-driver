"""Python bridge -> ctypes -> native C memory workers. No device or USB I/O."""
import argparse
import json
from .scanner_native_memory import NativeMemoryBackend,NativeStep,load_memory_library,monotonic_ms
from .scanner_bridge import ScanBridge,BridgeFault
from .scanner_bridge_demo import SETTINGS,frame,image
from .scanner_session import Limits
from .scanner_rows import RowAssembler,RowSpec


def summary(bridge,backend):
    s=bridge.state
    return {'phase':s.phase.value,'outcome':s.outcome.value,'scanner_ownership':s.scanner_ownership.value,
            'local_lease':s.local_lease.value,'hard_stopped':s.hard_stopped,'native_stats':backend.stats}


def normal_demo(library):
    backend=NativeMemoryBackend(library); bridge=ScanBridge(SETTINGS,backend,monotonic_ms,recovery=True)
    bridge.begin(); commands=[]
    def ack():
        intent=bridge.intent; commands.append(int(intent.operation))
        bridge.send(intent,frame(int(intent.operation),intent.payload).header)
        backend.feed(frame(int(intent.operation)).to_wire()); bridge.poll()
    def receive(f): backend.feed(f.to_wire()); return bridge.poll()
    for _ in range(3): ack()
    for f in (frame(9,SETTINGS.to_wire()),frame(10),frame(11)): receive(f)
    rows=RowAssembler(RowSpec('gray8',3,4)); rows.push_frame(receive(image(b'abcXdefY')).frame)
    pixels=[]; source=bytearray()
    while (row:=rows.pop_row()) is not None: pixels.append(row.pixels.hex()); source.extend(row.sources[0].data)
    receive(frame(14)); rows.finish(expected_rows=2)
    receive(frame(13)); receive(frame(12)); ack(); bridge.close_local(monotonic_ms()+5000)
    return {**summary(bridge,backend),'commands':commands,'pixel_hex':pixels,'source_hex':source.hex()}


def cancelled_write_demo(library):
    backend=NativeMemoryBackend(library); backend.queue_step('write',NativeStep(hold=True,count=7))
    bridge=ScanBridge(SETTINGS,backend,monotonic_ms,recovery=True,limits=Limits(command_ms=30))
    bridge.begin()
    try: bridge.send(bridge.intent,frame(0).header)
    except BridgeFault: pass
    else: raise AssertionError('Held native write must not complete synchronously')
    ticket=bridge.pending_io; end=monotonic_ms()+5000
    reply=bridge.request_transfer_cancel(ticket,end)
    receipt=bridge.reap_pending(ticket,end)
    assert reply.accepted and receipt.completed and receipt.final.count==7
    bridge.close_local(monotonic_ms()+5000)
    return {**summary(bridge,backend),'final_count':receipt.final.count,'native_status':receipt.final.error}


def late_read_demo(library):
    backend=NativeMemoryBackend(library)
    bridge=ScanBridge(SETTINGS,backend,monotonic_ms,recovery=True,limits=Limits(command_ms=300))
    bridge.begin(); bridge.send(bridge.intent,frame(0).header)
    backend.queue_step('read',NativeStep(data=frame(0).to_wire(),hold=True,honor_cancel=False))
    try: bridge.poll()
    except BridgeFault: pass
    else: raise AssertionError('Held native read must fail its original budget')
    ticket=bridge.pending_io; backend.unblock_for_test(ticket)
    receipt=bridge.reap_pending(ticket,monotonic_ms()+5000)
    assert receipt.completed and receipt.final.data==frame(0).to_wire()
    bridge.close_local(monotonic_ms()+5000)
    return {**summary(bridge,backend),'late_bytes':len(receipt.final.data),'replayed_to_failed_session':False}


def run(library):
    result={'scope':'our C memory provider through ctypes, real threads, NO USB or vendor execution',
            'normal':normal_demo(library),'cancelled_write':cancelled_write_demo(library),'late_read':late_read_demo(library)}
    library.wait_empty(); assert library.registered_owners==0
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--library',required=True)
    args=parser.parse_args(); print(json.dumps(run(load_memory_library(args.library)),indent=2))


if __name__=='__main__': main()
