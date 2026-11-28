"""Portable x86-derived loader lifecycle, with an injected backend only.

No DLL is loaded/freed by this module itself. This extends the earlier loader
with the observed unsigned request counters, clearing order and ignored
FreeLibrary return. Eight un-cleared symbol slots are retained as interface
facts, never invoked here. Not a Windows ABI/SEH/concurrency implementation.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from .loader import LibraryLoader,UINT32_MAX,uint32,load_manifest

TABLE_SHA256='c7eaec113d75bc322b157552a0f8e489e6ccf364596347376fc684f7a5691c4b'


@dataclass(frozen=True)
class UnloadSpec:
    handle_slot: str
    primary_mask: int
    secondary_mask: int
    clear_slots: tuple[str,...]
    retained_slots: tuple[str,...]


def unload_manifest():
    data=(Path(__file__).parent/'data/loader_unload_manifest.json').read_bytes()
    if hashlib.sha256(data).hexdigest()!=TABLE_SHA256:raise ValueError('Unreviewed unloading interface table')
    raw=json.loads(data);loaded=load_manifest()
    if raw['schema']!=1 or raw['profile']!='x86-normal-return-unload' or len(raw['libraries'])!=38:
        raise ValueError('Unloading interface schema')
    rows=[]
    for row,old in zip(raw['libraries'],loaded.libraries):
        clears=tuple(row['clear_slots']);retained=tuple(row['retained_slots'])
        if ((row['handle_slot'],row['primary_mask'],row['secondary_mask'])!=(old.handle_slot,old.primary_mask,old.secondary_mask) or
            len(set(clears))!=len(clears) or set(clears)&set(retained) or
            set(clears)|set(retained)!={binding.slot for binding in old.bindings}):
            raise ValueError('Unloading interface and loading interface differ')
        rows.append(UnloadSpec(old.handle_slot,old.primary_mask,old.secondary_mask,clears,retained))
    if sum(len(row.clear_slots) for row in rows)!=1595 or sum(len(row.retained_slots) for row in rows)!=8:
        raise ValueError('Incomplete unloading slot table')
    return tuple(rows)


class LibraryLifecycle(LibraryLoader):
    """Shared load/report state plus the studied void UnloadLibraries behavior.

    Callers must serialize access. Tokens and symbols belong to the injected
    backend. A returned false FreeLibrary result is ignored by this compatibility
    profile; it must not be interpreted as proven OS unload or safe invocation
    of the retained historical symbol tokens.
    """
    def __init__(self,backend):
        if not callable(getattr(backend,'free_library',None)):raise TypeError('Explicit free_library backend required')
        super().__init__(backend);self.unload_specs=unload_manifest()

    def unload_libraries(self,primary_mask,secondary_mask):
        uint32(primary_mask);uint32(secondary_mask)
        for spec in self.unload_specs:
            if not primary_mask&spec.primary_mask or (spec.secondary_mask and not secondary_mask&spec.secondary_mask):continue
            slot=spec.handle_slot
            # The native counter is a request count, including failed loads.
            # A call at zero wraps; the original does not clamp or reject it.
            self.state.request_counts[slot]=(self.state.request_counts[slot]-1)&UINT32_MAX
            handle=self.state.handles[slot]
            if handle is None or self.state.request_counts[slot]!=0:continue
            for name in spec.clear_slots:self.state.symbols[name]=None
            self.backend.free_library(handle)
            # Assignment is after the call; do not invent a return on exception.
            self.state.handles[slot]=None
