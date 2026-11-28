"""Caller-driven native async simulation → channel → session → rows. NO USB."""
import argparse
import json
from .scanner_usb_sim import load_library,Script,now
from .scanner_usb_backend import AsyncSimulationBackend
from .scanner_bridge import ScanBridge,BridgeFault
from .scanner_bridge_demo import SETTINGS,frame,image
from .scanner_rows import RowAssembler,RowSpec


def end(): return now()+5000


class Run:
    def __init__(self,library):
        self.backend=AsyncSimulationBackend(library,packet_size=512)
        self.bridge=ScanBridge(SETTINGS,self.backend,now,recovery=True)
        self.bridge.begin(); self.commands=[]
    def send(self):
        i=self.bridge.intent; self.bridge.send(i,frame(int(i.operation),i.payload).header)
        self.commands.append(int(i.operation))
    def receive(self,f):
        self.backend.queue_step('read',Script(f.to_wire())); return self.bridge.poll()
    def ack(self):
        op=int(self.bridge.intent.operation); self.send(); return self.receive(frame(op))
    def page(self):
        for _ in range(3): self.ack()
        for f in (frame(9,SETTINGS.to_wire()),frame(10),frame(11)): self.receive(f)
    def state(self):
        s=self.bridge.state; physical=[e for e in self.backend.history if e.native is not None]
        return {'commands':self.commands,'phase':s.phase.value,'outcome':s.outcome.value,
                'scanner_ownership':s.scanner_ownership.value,'local_lease':s.local_lease.value,
                'hard_stopped':s.hard_stopped,'physical_calls':len(physical),
                'native_writes':sum(e.ticket.kind=='write' for e in physical),
                'native_reads':sum(e.ticket.kind=='read' for e in physical),
                'host_cancel_attempts':sum(e.native.words[19] for e in physical if e.native.words is not None)}


def normal_demo(library):
    r=Run(library); r.page(); rows=RowAssembler(RowSpec('gray8',3,4)); pixels=[]; source=bytearray()
    rows.push_frame(r.receive(image(b'abcXdefY')).frame)
    while (row:=rows.pop_row()) is not None:
        pixels.append(row.pixels); source.extend(row.sources[0].data)
    r.receive(frame(14)); summary=rows.finish(expected_rows=2)
    r.receive(frame(13)); r.receive(frame(12)); r.ack(); r.bridge.close_local(end())
    assert pixels==[b'abc',b'def'] and source==b'abcXdefY'
    assert r.commands==[0,7,2,1]
    return {**r.state(),'rows':summary.rows,'pixel_hex':[p.hex() for p in pixels],'source_hex':source.hex()}


def protocol_cancel_demo(library):
    r=Run(library); r.page(); partial=r.receive(image(b'abc'))
    rows=RowAssembler(RowSpec('gray8',3,4)); rows.push_frame(partial.frame)
    r.bridge.cancel(); r.send(); drained=r.receive(image(b'X'))
    assert drained.kind=='drained'; r.receive(frame(3)); r.ack(); r.bridge.close_local(end())
    assert r.commands==[0,7,2,3,1]
    return {**r.state(),'partial_source_hex':rows.pending_source[6].hex(),'drained_hex':drained.frame.image().data.hex()}


def host_cancel_demo(library):
    r=Run(library); r.backend.queue_step('write',Script(actual=7,status=3,hold=True))
    try: r.send()
    except BridgeFault: pass
    else: raise AssertionError('Held native write must stop the bridge')
    ticket=r.bridge.pending_io; deadline=end()
    assert r.bridge.request_transfer_cancel(ticket,deadline).accepted
    assert not r.bridge.reap_pending(ticket,deadline).completed
    r.backend.ready_for_test(ticket); receipt=r.bridge.reap_pending(ticket,deadline)
    assert receipt.completed and receipt.final.count==7
    r.bridge.close_local(end())
    return {**r.state(),'final_count':receipt.final.count,'scanner_release_sent':False}


def late_read_demo(library):
    r=Run(library); r.send(); r.backend.queue_step('read',Script(frame(0).to_wire(),hold=True))
    try: r.bridge.poll()
    except BridgeFault: pass
    else: raise AssertionError('Pending read must stop the bridge')
    ticket=r.bridge.pending_io; r.backend.ready_for_test(ticket); receipt=r.bridge.reap_pending(ticket,end())
    assert receipt.final.data==frame(0).to_wire()
    r.bridge.close_local(end())
    return {**r.state(),'late_bytes':len(receipt.final.data),'replayed_to_session':False}


def run(library):
    return {'scope':'native async simulation only; no live USB or hardware validation',
            'normal':normal_demo(library),'protocol_cancel':protocol_cancel_demo(library),
            'host_cancel':host_cancel_demo(library),'late_read':late_read_demo(library)}


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--library',required=True)
    args=parser.parse_args(); print(json.dumps(run(load_library(args.library)),indent=2))


if __name__=='__main__': main()
