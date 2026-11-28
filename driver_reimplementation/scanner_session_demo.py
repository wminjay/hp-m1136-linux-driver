"""Synthetic peer observations; no transport, device or vendor binary."""
import hashlib
import json
from .scanner_settings import ScanJobSettings
from .scanner_wire import MAGIC,Frame,WireHeader,FrameDecoder,ImageDataHeader
from .scanner_rows import RowSpec,RowAssembler
from .scanner_session import ScanSession,SessionError,SendResult

SETTINGS=ScanJobSettings(tuple(range(25)))  # Deliberately synthetic, not device defaults.


def reply(op,payload=b''):
    return Frame(WireHeader((MAGIC,op,0,0,0,len(payload),0,0)),payload)


def image(data):
    return reply(5,ImageDataHeader((6,0,0,1,3,4)).to_wire()+data)


class SyntheticPeer:
    def __init__(self):
        self.session=ScanSession(SETTINGS)
        self.decoder=FrameDecoder()
        self.rows=RowAssembler(RowSpec('gray8',3,4))
        self.intents=[]
        self.pixels=[]
        self.raw_rows=bytearray()
        self.drained=bytearray()
        self.session.begin(0)

    def observe(self,frame):
        wire=frame.to_wire()  # Incoming synthetic observations, never requests sent to hardware.
        for start in range(0,len(wire),7):
            for decoded in self.decoder.feed(wire[start:start+7]):
                delivery=self.session.receive(decoded,0)
                if delivery.kind=='image':
                    self.rows.push_frame(delivery.frame)
                    while (row:=self.rows.pop_row()) is not None:
                        self.pixels.append(row.pixels)
                        self.raw_rows.extend(row.sources[0].data)
                elif delivery.kind=='drained' and decoded.header.operation==5:
                    self.drained.extend(decoded.image().data)

    def acknowledge_intent(self,op):
        intent=self.session.intent
        if intent is None or intent.operation!=op:
            raise RuntimeError('Unexpected model intent')
        self.intents.append(int(op))
        self.session.record_send(intent.ticket,SendResult.FULL,0)  # Injected fact, NO actual write.
        self.observe(reply(op))

    def start(self):
        for op in (0,7,2): self.acknowledge_intent(op)
        for f in (reply(9,SETTINGS.to_wire()),reply(10),reply(11)): self.observe(f)


def normal_demo():
    p=SyntheticPeer(); p.start()
    p.observe(image(b'abcXdefY')); p.observe(reply(14))
    rows=p.rows.finish(expected_rows=2)
    p.observe(reply(13)); p.observe(reply(12)); p.acknowledge_intent(1)
    p.decoder.finish()
    assert p.pixels==[b'abc',b'def'] and p.raw_rows==b'abcXdefY'
    return {'intents_not_transmitted':p.intents,'outcome':p.session.outcome.value,
            'ownership':p.session.ownership.value,'synthetic_rows_validated':rows.rows,
            'source_sha256':hashlib.sha256(p.raw_rows).hexdigest(),'pixel_hex':[x.hex() for x in p.pixels]}


def cancel_demo():
    p=SyntheticPeer(); p.start(); p.observe(image(b'abc'))
    p.session.request_cancel(0)
    intent=p.session.intent; p.intents.append(int(intent.operation))
    p.session.record_send(intent.ticket,SendResult.FULL,0)
    p.observe(image(b'X')); p.observe(reply(3)); p.acknowledge_intent(1)
    p.decoder.finish()
    pending=p.rows.pending_source[6]
    assert pending==b'abc' and p.drained==b'X' and not p.pixels
    return {'intents_not_transmitted':p.intents,'outcome':p.session.outcome.value,
            'ownership':p.session.ownership.value,'partial_source_hex':pending.hex(),
            'drained_image_hex':p.drained.hex(),'image_complete':False}


def uncertain_demo():
    s=ScanSession(SETTINGS); intent=s.begin(0)
    try:
        s.record_send(intent.ticket,SendResult.UNCERTAIN,0)
    except SessionError:
        pass
    else:
        raise RuntimeError('Uncertain write was not rejected')
    assert s.intent is None
    return {'outcome':s.outcome.value,'ownership':s.ownership.value,
            'cleanup_advice':s.cleanup_advice,'automatic_retry':False}


def main():
    print(json.dumps({'scope':'offline synthetic observations; ZERO actual sends, USB/network or vendor execution',
                      'normal':normal_demo(),'cancel':cancel_demo(),'uncertain_lock':uncertain_demo()},indent=2))


if __name__=='__main__':
    main()
