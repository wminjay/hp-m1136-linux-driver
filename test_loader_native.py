"""Actual native core vs the earlier independent Python lifecycle controller.

Backend callbacks use synthetic tokens only: no OS or vendor DLL is loaded.
The compiled C table, every state slot and the ordered callback trace are read
across ctypes. Vector scratch is read only after our init callback wrote it.
"""
import ctypes as C
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import unittest

from driver_reimplementation.loader import load_manifest
from driver_reimplementation.loader_unload import LibraryLifecycle,unload_manifest
from tools.generate_loader_native import generate

ROOT=Path(__file__).resolve().parent
MANIFEST=load_manifest();LIBS=MANIFEST.libraries
SLOTS=[b.slot for row in LIBS for b in row.bindings]
HANDLES=[row.handle_slot for row in LIBS]+['m_hLDKrnDll']
LOAD=C.CFUNCTYPE(C.c_void_p,C.c_void_p,C.c_char_p)
RESOLVE=C.CFUNCTYPE(C.c_size_t,C.c_void_p,C.c_void_p,C.c_char_p,C.c_uint16)
FREE=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p)
VECTOR=C.CFUNCTYPE(None,C.c_void_p,C.c_size_t,C.c_void_p)


class State(C.Structure):
    _fields_=[('handles',C.c_void_p*39),('requests',C.c_uint32*38),('symbols',C.c_size_t*1603)]


class API(C.Structure):
    _fields_=[('context',C.c_void_p),('load',LOAD),('resolve',RESOLVE),('free',FREE),('vector',VECTOR)]


class LibrarySpec(C.Structure):
    _fields_=[('name',C.c_char_p),('handle_slot',C.c_char_p),('primary',C.c_uint32),('secondary',C.c_uint32),
        ('reported',C.c_uint32),('binding_start',C.c_uint16),('binding_count',C.c_uint16),
        ('clear_start',C.c_uint16),('clear_count',C.c_uint16)]


class BindingSpec(C.Structure):
    _fields_=[('name',C.c_char_p),('ordinal',C.c_uint16),('slot',C.c_uint16),('source_handle',C.c_uint16)]


class Backend:
    def __init__(self,available,missing=(),free_result=1,native=None):
        self.available=set(available);self.missing=set(missing);self.free_result=free_result;self.native=native
        self.events=[];self.errors=[];self.handles={};self.generation=0;self.next_symbol=0x100000;self.pending_scratch=None
    def load_library(self,name):
        self.events.append(('load',name))
        if name not in self.available:return None
        self.generation+=1;handle=0x10000+self.generation*16;self.handles[handle]=name;return handle
    def resolve_symbol(self,handle,export):
        self.events.append(('resolve',handle,export))
        if handle is None or export in self.missing:return None
        self.next_symbol+=16;return self.next_symbol
    def free_library(self,handle):
        self.events.append(('free',handle))
        if self.native is not None:
            i=[s.name for s in LIBS].index(self.handles[handle]);spec=unload_manifest()[i]
            if self.native.handles[i]!=handle or self.native.requests[i]!=0:
                self.errors.append('handle/counter changed before free returned')
            if any(self.native.symbols[SLOTS.index(name)] for name in spec.clear_slots):
                self.errors.append('symbol was not cleared before free')
        return self.free_result
    def invoke_vector(self,symbol,scratch):
        self.events.append(('vector',symbol))
        if self.pending_scratch is None:
            self.pending_scratch=scratch
            if self.native is not None:C.memset(scratch,0x5a,908)
        else:
            if scratch!=self.pending_scratch:self.errors.append('vector scratch identity differs')
            if self.native is not None:
                if C.string_at(scratch,908)!=b'Z'*908:self.errors.append('vector scratch lifetime/size differs')
            elif scratch.size!=908:self.errors.append('Python scratch size differs')
            self.pending_scratch=None
        return -123 # Deliberately ignored by both controllers.

    def bind(self):
        def guarded(function,fallback):
            def call(*args):
                try:return function(*args)
                except BaseException as exc:self.errors.append(repr(exc));return fallback
            return call
        self.callbacks=(LOAD(guarded(lambda context,name:self.load_library(name.decode('ascii')),None)),
            RESOLVE(guarded(lambda context,handle,name,ordinal:self.resolve_symbol(handle,ordinal or name.decode('ascii')) or 0,0)),
            FREE(guarded(lambda context,handle:self.free_library(handle),0)),
            VECTOR(guarded(lambda context,symbol,scratch:self.invoke_vector(symbol,scratch),None)))
        return API(None,*self.callbacks)


class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='m1136-loader-native-');cls.addClassCleanup(cls.temp.cleanup)
        path=Path(cls.temp.name)/'core.so';source=ROOT/'driver_reimplementation/native'
        r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-fPIC','-shared',
            str(source/'loader_core.c'),'-o',str(path)],capture_output=True,timeout=45)
        if r.returncode:raise AssertionError(r.stderr.decode(errors='replace'))
        cls.lib=C.CDLL(str(path))
        cls.lib.lc_initialize.argtypes=[C.POINTER(State)];cls.lib.lc_initialize.restype=None
        cls.lib.lc_report.argtypes=[C.POINTER(State)];cls.lib.lc_report.restype=C.c_uint32
        for name in ('load','unload'):
            f=getattr(cls.lib,'lc_'+name);f.argtypes=[C.POINTER(State),C.POINTER(API),C.c_uint32,C.c_uint32]
            f.restype=C.c_uint32 if name=='load' else None

    def pair(self,available=None,missing=(),free_result=1):
        available=[s.name for s in LIBS] if available is None else available
        state=State();C.memset(C.byref(state),0xa5,C.sizeof(state));self.lib.lc_initialize(C.byref(state))
        native=Backend(available,missing,free_result,state);api=native.bind()
        oracle=Backend(available,missing,free_result);model=LibraryLifecycle(oracle)
        return state,native,api,oracle,model

    def same(self,pair):
        state,native,api,oracle,model=pair
        self.assertEqual(list(state.handles),[model.state.handles[n] for n in HANDLES])
        self.assertEqual(list(state.requests),[model.state.request_counts[n] for n in HANDLES[:38]])
        self.assertEqual(list(state.symbols),[model.state.symbols[n] or 0 for n in SLOTS])
        self.assertEqual(self.lib.lc_report(C.byref(state)),model.get_loaded_libraries())
        self.assertEqual(native.events,oracle.events)
        self.assertFalse(native.errors+oracle.errors);self.assertIsNone(native.pending_scratch)

    def call(self,pair,operation,primary,secondary):
        state,native,api,oracle,model=pair
        expected=getattr(model,operation+'_libraries')(primary,secondary)
        got=getattr(self.lib,'lc_'+operation)(C.byref(state),C.byref(api),primary,secondary)
        self.assertEqual(got,expected);self.same(pair)

    def test_compiled_tables_preserve_all_bindings_clear_order_and_selectors(self):
        self.assertEqual((ROOT/'driver_reimplementation/native/loader_tables.inc').read_bytes(),generate())
        tables=(LibrarySpec*38).in_dll(self.lib,'lc_libraries');bindings=(BindingSpec*1603).in_dll(self.lib,'lc_bindings')
        clears=(C.c_uint16*1595).in_dll(self.lib,'lc_clear_order');names=(C.c_char_p*1603).in_dll(self.lib,'lc_symbol_names')
        self.assertEqual([n.decode() for n in names],SLOTS)
        for i,(table,row,release) in enumerate(zip(tables,LIBS,unload_manifest())):
            self.assertEqual((table.name.decode(),table.handle_slot.decode(),table.primary,table.secondary,table.reported),
                (row.name,row.handle_slot,row.primary_mask,row.secondary_mask,row.reported_mask))
            got=[]
            for b in bindings[table.binding_start:table.binding_start+table.binding_count]:
                got.append((SLOTS[b.slot],HANDLES[b.source_handle],b.ordinal or b.name.decode()))
            self.assertEqual(got,[(b.slot,b.source_handle,b.export) for b in row.bindings])
            self.assertEqual([SLOTS[n] for n in clears[table.clear_start:table.clear_start+table.clear_count]],list(release.clear_slots))

    def test_all_primary_bits_and_secondary_selection_with_real_native_calls(self):
        for bit in range(32):
            for secondary in (0,1,2,4,8,16,32,64,128,255,256):
                pair=self.pair();self.call(pair,'load',1<<bit,secondary);self.call(pair,'unload',1<<bit,secondary)

    def test_all_libraries_repeat_release_reload_and_eight_retained_slots(self):
        pair=self.pair(free_result=0)
        for op in ('load','load','unload','unload','load','unload'):self.call(pair,op,0xffffffff,0xffffffff)
        self.assertEqual(sum(bool(n) for n in pair[0].symbols),8)

    def test_failed_loads_missing_symbols_and_null_cross_library_sources(self):
        for available,missing in (([],()),(['LTIMGEFX15U.DLL'],()),
            (['LVKRN15U.DLL'],('L_VecInit',)),(['LVKRN15U.DLL'],('L_VecFree',))):
            pair=self.pair(available,missing);self.call(pair,'load',0xffffffff,255);self.call(pair,'unload',0xffffffff,255)

    def test_unsigned_rollover_and_report_only_handle(self):
        pair=self.pair();self.call(pair,'unload',1,0);self.call(pair,'load',1,0)
        pair[0].requests[0]=0;pair[4].state.request_counts[HANDLES[0]]=0
        self.call(pair,'unload',1,0)
        pair[0].handles[38]=0x90000;pair[4].state.handles[HANDLES[38]]=0x90000;self.same(pair)
        self.assertEqual(self.lib.lc_report(C.byref(pair[0]))&0x20000,0x20000)

    def test_deterministic_mixed_sequences_check_every_slot_after_every_call(self):
        rng=random.Random(1136)
        for iteration in range(8):
            pair=self.pair([row.name for row in LIBS if rng.randrange(4)])
            for n in range(100):
                primary=rng.getrandbits(32);secondary=rng.getrandbits(8)
                self.call(pair,'load' if rng.randrange(2) else 'unload',primary,secondary)


if __name__=='__main__':unittest.main()
