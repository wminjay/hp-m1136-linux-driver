"""Explicitly synthetic backend. Tokens are not addresses or loaded DLLs."""
from dataclasses import dataclass
from .loader import VectorScratch


@dataclass(frozen=True)
class SimulatedHandle:
    name: str


@dataclass(frozen=True)
class SimulatedSymbol:
    library: str
    export: str | int


class InMemoryBackend:
    def __init__(self, available=(), missing_symbols=()):
        self.available = set(available)
        self.missing_symbols = set(missing_symbols)
        self.events = []
        self.vector_returns = {}

    def load_library(self, name):
        self.events.append(('load', name))
        return SimulatedHandle(name) if name in self.available else None

    def resolve_symbol(self, handle, export):
        if handle is not None and not isinstance(handle, SimulatedHandle):
            raise TypeError('Simulator requires a simulated handle')
        name = None if handle is None else handle.name
        self.events.append(('resolve', name, export))
        if name is None or (name, export) in self.missing_symbols:
            return None
        return SimulatedSymbol(name, export)

    def invoke_vector(self, symbol, scratch: VectorScratch):
        if not isinstance(symbol, SimulatedSymbol):
            raise TypeError('Simulator requires a simulated symbol')
        self.events.append(('invoke', symbol.export, scratch))
        return self.vector_returns.get(symbol.export, 0)
