# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline library-selection/binding controller derived from recorded behavior.

Implements the studied LoadLibraries and GetLoadedLibraries state transitions;
not the 1,603 referenced image/SDK functions, UnloadLibraries, or Windows ABI.
The backend is explicitly injected. This module never opens or executes DLLs.
None means a null handle/symbol; other backend tokens are opaque objects.
Single-threaded, normal-return semantics only; not Windows exception handling.
"""
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Protocol

UINT32_MAX = 0xffffffff


def uint32(value: int) -> int:
    if type(value) is not int or not 0 <= value <= UINT32_MAX:
        raise ValueError('Expected an unsigned 32-bit integer')
    return value


@dataclass(frozen=True)
class Binding:
    slot: str
    source_handle: str
    export: str | int


@dataclass(frozen=True)
class LibrarySpec:
    name: str
    handle_slot: str
    primary_mask: int
    secondary_mask: int
    reported_mask: int
    bindings: tuple[Binding, ...]


@dataclass(frozen=True)
class Manifest:
    libraries: tuple[LibrarySpec, ...]
    report_only_handles: tuple[tuple[str, int], ...]


def load_manifest() -> Manifest:
    """Read packaged interface data; no dependency on Ghidra or vendor files."""
    raw = json.loads((Path(__file__).parent/'data/loader_manifest.json').read_text())
    if raw['schema'] != 1:
        raise ValueError('Unsupported manifest schema')
    specs = tuple(LibrarySpec(s['name'], s['handle_slot'], s['primary_mask'],
                             s['secondary_mask'], s['reported_mask'],
                             tuple(Binding(**b) for b in s['bindings']))
                  for s in raw['libraries'])
    if len(specs) != 38 or sum(len(s.bindings) for s in specs) != 1603:
        raise ValueError('Incomplete acquired-package manifest')
    slots = [b.slot for s in specs for b in s.bindings]
    if len(set(slots)) != len(slots):
        raise ValueError('Duplicate symbol destinations')
    handles = {s.handle_slot for s in specs}
    if len(handles) != len(specs):
        raise ValueError('Duplicate library handle slots')
    for s in specs:
        for mask in (s.primary_mask, s.secondary_mask, s.reported_mask):
            uint32(mask)
        for b in s.bindings:
            if b.source_handle not in handles:
                raise ValueError('Unknown symbol-source handle')
            if type(b.export) is int:
                if not 1 <= b.export <= 0xffff:
                    raise ValueError('Invalid ordinal')
            elif not isinstance(b.export, str) or not b.export or '\0' in b.export:
                raise ValueError('Invalid export name')
    return Manifest(specs, tuple(raw['report_only_handles'].items()))


@dataclass(eq=False)
class VectorScratch:
    """Opaque identity for the 908-byte local object; contents are unspecified.

    Not a guessed vector/image layout and not a zero-filled native structure.
    An injected simulator may keep its own state associated with this identity.
    """
    size: int = 908


class LoaderBackend(Protocol):
    def load_library(self, name: str) -> object | None: ...
    def resolve_symbol(self, handle: object | None, export: str | int) -> object | None: ...
    def invoke_vector(self, symbol: object, scratch: VectorScratch) -> object: ...


@dataclass
class LoaderState:
    handles: dict[str, object | None] = field(default_factory=dict)
    request_counts: dict[str, int] = field(default_factory=dict)
    symbols: dict[str, object | None] = field(default_factory=dict)


class LibraryLoader:
    def __init__(self, backend: LoaderBackend):
        self.backend = backend
        self.manifest = load_manifest()
        self.state = LoaderState()
        for spec in self.manifest.libraries:
            self.state.handles[spec.handle_slot] = None
            self.state.request_counts[spec.handle_slot] = 0
            self.state.symbols.update((b.slot, None) for b in spec.bindings)
        self.state.handles.update((slot, None) for slot, _ in self.manifest.report_only_handles)

    def get_loaded_libraries(self) -> int:
        result = 0
        for spec in self.manifest.libraries:
            if self.state.handles[spec.handle_slot] is not None:
                result |= spec.reported_mask
        for slot, bit in self.manifest.report_only_handles:
            if self.state.handles[slot] is not None:
                result |= bit
        return result

    def load_libraries(self, primary_mask: int, secondary_mask: int) -> int:
        uint32(primary_mask)
        uint32(secondary_mask)
        for spec in self.manifest.libraries:
            if not primary_mask & spec.primary_mask:
                continue
            if spec.secondary_mask and not secondary_mask & spec.secondary_mask:
                continue
            slot = spec.handle_slot
            # Request count, not number of successful LoadLibrary operations.
            self.state.request_counts[slot] = (self.state.request_counts[slot] + 1) & UINT32_MAX
            if self.state.handles[slot] is not None:
                continue
            self.state.handles[slot] = self.backend.load_library(spec.name)
            if self.state.handles[slot] is None:
                continue
            for binding in spec.bindings:
                # Two entries deliberately use the image-core handle while
                # resolving the image-effects block; null is passed through.
                handle = self.state.handles[binding.source_handle]
                self.state.symbols[binding.slot] = self.backend.resolve_symbol(handle, binding.export)
        init = self.state.symbols['pL_VecInit']
        free = self.state.symbols['pL_VecFree']
        if self.state.handles['m_hLVKrnDll'] is not None and init is not None and free is not None:
            scratch = VectorScratch()
            # Return values are ignored in the studied routine, even on failure.
            self.backend.invoke_vector(init, scratch)
            self.backend.invoke_vector(free, scratch)
        return self.get_loaded_libraries()
