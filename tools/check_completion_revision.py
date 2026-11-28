#!/usr/bin/env python3
"""Finite Python revision checks; never executes a vendor/native I/O backend."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from driver_reimplementation import scanner_transport as current
from driver_reimplementation.scanner_wire import Frame,WireHeader,MAGIC
from reimplementation_provenance import digest,previous_sources
OUT=ROOT/'analysis/reimplementation/scan-completion'
BASE=OUT/'baseline/driver_reimplementation'


def methods(path,cls):
    node=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.ClassDef) and n.name==cls)
    return {n.name:n for n in node.body if isinstance(n,ast.FunctionDef)}


class Clock:
    value=0
    def __call__(self): return self.value


class Peer:
    def __init__(self,module,clock,case):
        self.m=module; self.clock=clock; self.case=case; self.handle=object(); self.events=[]; self.offset=0
        self.raw=Frame(WireHeader((MAGIC,0,0,0,0,0,0,0)),b'').to_wire() if case['magic'] else b'X'*32

    def claim(self,timeout):
        self.events.append(('claim',timeout)); self.clock.value+=self.case['delay']
        return self.m.ClaimResult(self.handle,True)

    def write(self,handle,data,timeout):
        assert handle is self.handle
        self.events.append(('write',data,timeout)); self.clock.value+=self.case['delay']
        n=self.case['count']
        return self.m.WriteResult(len(data) if n=='full' else n,settled=self.case['settled'],error=self.case['error'])

    def read(self,handle,size,timeout):
        assert handle is self.handle
        self.events.append(('read',size,timeout)); self.clock.value+=self.case['delay']
        data=self.raw[self.offset:self.offset+min(size,self.case['chunk'])]; self.offset+=len(data)
        return self.m.ReadResult(data,eof=not data,settled=self.case['settled'],error=self.case['error'])

    def close(self,handle,timeout):
        assert handle is self.handle
        self.events.append(('close',timeout)); self.clock.value+=self.case['delay']
        return self.m.CloseResult(self.case['released'])


def snapshot(c):
    return c.lease.value,c.possibly_inflight,c.retained_write,c.now_ms,c.usable


def observation(value):
    if value is None or type(value) in (bool,int,str,bytes): return value
    if isinstance(value,Frame): return value.to_wire()
    return (value.outcome.value,value.confirmed_bytes,value.calls,value.segments_completed,value.at_ms)


def run_case(module,case):
    clock=Clock(); peer=Peer(module,clock,case)
    c=module.BoundedChannel(peer,clock,policy=module.Policy(read_calls=40))
    states=[]
    for action in (lambda:c.claim(25),lambda:c.write_segments((b'abc',b'defgh'),case['deadline']),
                   lambda:c.read_frame(case['deadline']),lambda:c.close(100)):
        try: value=('ok',observation(action()))
        except Exception as exc:
            receipt=getattr(exc,'receipt',None); f=getattr(exc,'completed_frame',None)
            value=(type(exc).__name__,str(exc),getattr(exc,'received',None),getattr(exc,'backend_error',None),
                   observation(receipt),None if f is None else f.to_wire())
        states.append((value,snapshot(c),list(peer.events)))
    return states


def main():
    prior,history,transitions=previous_sources(ROOT)
    for name in ('scanner_transport.py','scanner_bridge.py'):
        assert digest(BASE/name)==prior['driver_reimplementation/'+name]
    old=methods(BASE/'scanner_bridge.py','ScanBridge')
    new=methods(ROOT/'driver_reimplementation/scanner_bridge.py','ScanBridge')
    assert set(new)-set(old)=={'pending_io','request_transfer_cancel','reap_pending'}
    for name,node in old.items():
        changed=copy.deepcopy(new[name])
        if name=='__init__':
            index=next(i for i,a in enumerate(changed.args.kwonlyargs) if a.arg=='recovery')
            assert isinstance(changed.args.kw_defaults[index],ast.Constant) and changed.args.kw_defaults[index].value is False
            del changed.args.kwonlyargs[index]; del changed.args.kw_defaults[index]
            for call in ast.walk(changed):
                if isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='BoundedChannel':
                    call.keywords=[k for k in call.keywords if k.arg!='recovery']
        assert ast.dump(node,include_attributes=False)==ast.dump(changed,include_attributes=False),name
    spec=importlib.util.spec_from_file_location('driver_reimplementation._before_completion',BASE/'scanner_transport.py')
    module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module; spec.loader.exec_module(module)
    for seed in range(300):
        rng=random.Random(seed)
        case={'delay':rng.choice((-1,0,1,3)), 'count':rng.choice(('full',0,1,None,7)),
              'settled':rng.choice((True,True,False)), 'error':rng.choice((None,None,'native')),
              'chunk':rng.randrange(1,33),'magic':rng.choice((True,True,False)),
              'deadline':rng.choice((5,10,30,100)),'released':rng.choice((True,False,None))}
        assert run_case(module,case)==run_case(current,case),(seed,case)
    report={'scope':'finite old/current Python default-channel regression, not vendor/native equivalence',
            'seeded_cases':300,'state_error_and_callback_trace_comparisons':1200,
            'previous_bridge_methods_preserved_except_opt_in_constructor':len(old),
            'recorded_historical_source_transitions':transitions,
            'vendor_executed':False,'hardware_contacted':False}
    (OUT/'revision-check.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
