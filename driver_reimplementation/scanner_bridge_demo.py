"""Finite caller-driven bridge examples. Only the in-memory backend is used."""
import hashlib
import json
from .scanner_bridge import ScanBridge,BridgeFault
from .scanner_settings import ScanJobSettings
from .scanner_wire import Frame,WireHeader,ImageDataHeader,MAGIC
from .scanner_rows import RowAssembler,RowSpec
from .scanner_transport import ReadResult
from .scanner_transport_simulation import ManualClock,ScriptedBackend,Step

SETTINGS=ScanJobSettings(tuple(range(25)))  # Synthetic, NOT hardware defaults.


def frame(op,payload=b''):
    return Frame(WireHeader((MAGIC,op,11,22,0,len(payload),33,44)),payload)


def image(data): return frame(5,ImageDataHeader((6,0,0,1,3,4)).to_wire()+data)


class MemoryRun:
    def __init__(self,read_sizes):
        self.clock=ManualClock()
        self.backend=ScriptedBackend(self.clock,read_sizes=read_sizes)
        self.bridge=ScanBridge(SETTINGS,self.backend,self.clock)
        self.bridge.begin()
        self.commands=[]

    def send(self):
        i=self.bridge.intent
        self.bridge.send(i,frame(int(i.operation),i.payload).header)
        self.commands.append(int(i.operation))

    def receive(self,f):
        self.backend.incoming+=f.to_wire()
        return self.bridge.poll()

    def ack(self):
        op=int(self.bridge.intent.operation)
        self.send(); return self.receive(frame(op))

    def page(self):
        for _ in range(3): self.ack()
        for f in (frame(9,SETTINGS.to_wire()),frame(10),frame(11)): self.receive(f)

    def result(self):
        s=self.bridge.state
        return {'mock_commands':self.commands,'phase':s.phase.value,'outcome':s.outcome.value,
                'scanner_ownership':s.scanner_ownership.value,'local_lease':s.local_lease.value,
                'hard_stopped':s.hard_stopped,'hardware_io_calls':0}


def normal_demo(read_sizes=None):
    run=MemoryRun([0,3,1,7]*200 if read_sizes is None else read_sizes)
    run.page(); rows=RowAssembler(RowSpec('gray8',3,4)); pixels=[]; source=bytearray()
    delivery=run.receive(image(b'abcXdefY'))
    rows.push_frame(delivery.frame)
    while (row:=rows.pop_row()) is not None:
        pixels.append(row.pixels); source.extend(row.sources[0].data)
    run.receive(frame(14))
    summary=rows.finish(expected_rows=2)  # Validate pixels BEFORE reading EndJob.
    run.receive(frame(13)); run.receive(frame(12)); run.ack()
    run.bridge.close_local(100)
    assert pixels==[b'abc',b'def'] and source==b'abcXdefY'
    return {**run.result(),'rows':summary.rows,'pixel_hex':[p.hex() for p in pixels],
            'source_sha256':hashlib.sha256(source).hexdigest()}


def cancel_demo():
    run=MemoryRun([7]*200); run.page()
    rows=RowAssembler(RowSpec('gray8',3,4))
    partial=run.receive(image(b'abc')); rows.push_frame(partial.frame)
    run.bridge.cancel(); run.send()
    drained=run.receive(image(b'X'))
    assert drained.kind=='drained'
    run.receive(frame(3)); run.ack(); run.bridge.close_local(100)
    assert rows.pending_source[6]==b'abc' and drained.frame.image().data==b'X'
    return {**run.result(),'partial_source_hex':rows.pending_source[6].hex(),
            'drained_image_hex':drained.frame.image().data.hex(),'image_complete':False}


def late_release_demo():
    run=MemoryRun([]); run.page()
    for op in (14,13,12): run.receive(frame(op))
    deadline=run.bridge.state.deadline_ms; run.send()
    run.backend.scripts['read'].append(Step(ReadResult(frame(1).to_wire()),deadline-run.clock.value))
    try: run.bridge.poll()
    except BridgeFault as fault:
        assert fault.frame==frame(1)
    else: raise AssertionError('Late release ACK must not succeed')
    run.bridge.close_local(run.clock.value+100)
    return {**run.result(),'late_release_fact_retained':True,'automatic_retry':False}


def main():
    print(json.dumps({'scope':'caller-driven in-memory bridge, no native/device execution',
                      'normal':normal_demo(),'cancel':cancel_demo(),'late_release':late_release_demo()},indent=2))


if __name__=='__main__': main()
