#!/usr/bin/env python3
"""Finite Python-to-Python revision checks; NOT native/vendor differential tests."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from driver_reimplementation.scanner_session import ScanSession,Limits
from driver_reimplementation.scanner_settings import ScanJobSettings
from driver_reimplementation.scanner_wire import Frame,WireHeader,ImageDataHeader,MAGIC

OUT=ROOT/'analysis/reimplementation/scan-bridge'
BASE=OUT/'baseline/driver_reimplementation'


def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def snapshot(s):
    def failure(f):
        return None if f is None else (f.reason,f.phase.value,f.operation,f.status,f.expected_operation,f.ownership.value)
    i=s.intent
    return (s.phase.value,s.ownership.value,s.outcome.value if s.outcome else None,
            failure(s.failure),failure(s.latest_failure),s.event_stage,s.cleanup_advice,s.counters,
            None if i is None else (i.ticket,int(i.operation),i.payload,i.deadline_ms),
            None if s.reported_settings is None else s.reported_settings.to_wire())


def frame(op,payload=b'',status=0):
    return Frame(WireHeader((MAGIC,op,0,0,status,len(payload),0,0)),payload)


def invoke(s,action,now):
    kind,value=action
    try:
        if kind=='begin': s.begin(now)
        elif kind=='send': s.record_send(s.intent.ticket if s.intent else -1,value,now)
        elif kind=='frame': s.receive(value,now)
        elif kind=='tick': s.tick(now)
        elif kind=='cancel': s.request_cancel(now)
        elif kind=='transport': s.transport_failed(now)
        elif kind=='content': s.content_failed('synthetic',now)
        elif kind=='cleanup': s.request_cleanup(now)
        else: raise AssertionError(kind)
    except Exception as exc:
        return (type(exc).__name__,str(exc)),snapshot(s)
    return None,snapshot(s)


def methods(path,cls):
    tree=ast.parse(path.read_text())
    node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    return {n.name:ast.dump(n,include_attributes=False) for n in node.body if isinstance(n,ast.FunctionDef)}


def main():
    previous=json.loads((ROOT/'analysis/reimplementation/scan-transport/validation.json').read_text())
    for name in ('scanner_session.py','scanner_transport.py'):
        assert digest(BASE/name)==previous['source_hashes']['driver_reimplementation/'+name]
    old=methods(BASE/'scanner_transport.py','BoundedChannel')
    new=methods(ROOT/'driver_reimplementation/scanner_transport.py','BoundedChannel')
    assert set(new)-set(old)=={'sample_time'}
    for name,body in old.items(): assert new[name]==body,name
    tree=ast.parse((ROOT/'driver_reimplementation/scanner_bridge.py').read_text())
    for node in ast.walk(tree):
        if isinstance(node,ast.Attribute):
            direct=isinstance(node.value,ast.Attribute) and node.value.attr in ('_session','_channel')
            session_alias=isinstance(node.value,ast.Name) and node.value.id=='s'
            if direct or session_alias: assert not node.attr.startswith('_'),node.attr
    spec=importlib.util.spec_from_file_location('driver_reimplementation._previous_session',BASE/'scanner_session.py')
    module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module; spec.loader.exec_module(module)
    settings=ScanJobSettings(tuple(range(25)))
    full=[('begin',None)]
    for op in (0,7,2): full += [('send','full'),('frame',frame(op))]
    for f in (frame(9,settings.to_wire()),frame(10),frame(11),
              frame(5,ImageDataHeader((6,0,0,1,3,4)).to_wire()+b'abcX'),frame(14),frame(13),frame(12)):
        full.append(('frame',f))
    full += [('send','full'),('frame',frame(1))]
    assert len(full)==16
    comparisons=0
    for seed in range(1000):
        rng=random.Random(seed)
        values={'command_ms':rng.randrange(1,30),'idle_ms':rng.randrange(1,30),'total_ms':rng.randrange(1,80),
                'frames':rng.randrange(1,30),'payload_bytes':rng.choice((0,100,1000)),
                'drain_frames':rng.randrange(4),'drain_bytes':rng.choice((0,1000))}
        a=module.ScanSession(settings,limits=module.Limits(**values))
        b=ScanSession(settings,limits=Limits(**values))
        now=0
        actions=full[:seed%17]
        for _ in range(30):
            kind=rng.choice(('send','frame','tick','cancel','transport','content','cleanup'))
            if kind=='send': value=rng.choice(('full','not-sent','uncertain-or-partial'))
            elif kind=='frame':
                op=rng.randrange(22)
                payload=settings.to_wire() if op==9 else ImageDataHeader((6,0,0,1,3,4)).to_wire() if op==5 else b''
                if rng.randrange(7)==0: payload=b'bad'
                value=frame(op,payload,status=rng.choice((0,0,0,9)))
            else: value=None
            actions.append((kind,value))
        for index,action in enumerate(actions):
            if index>=seed%17: now+=rng.choice((-1,0,1,10))
            ra=invoke(a,action,now); rb=invoke(b,action,now)
            assert ra==rb,(seed,index,action,ra,rb)
            comparisons+=1
    report={'scope':'finite regression of previous/current Python model, NOT original driver execution equivalence',
            'seeded_traces':1000,'state_and_error_comparisons':comparisons,
            'previous_transport_methods_ast_unchanged':len(old),
            'bridge_uses_only_public_session_channel_members':True,
            'vendor_executed':False,'hardware_contacted':False}
    (OUT/'revision-check.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
