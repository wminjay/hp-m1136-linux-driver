"""Finite scripted host completion/cancellation; NO native transfer or thread."""
from collections import deque
from .scanner_completion import CallTicket,Completion,CancelReply
from .scanner_transport import ReadResult,WriteResult
from .scanner_transport_simulation import ScriptedBackend


class CompletionBackend(ScriptedBackend):
    def __init__(self,clock,*,completions=(),cancels=(),bindings=(),**kwargs):
        super().__init__(clock,**kwargs)
        self.scripts.update({'reap':deque(completions),'cancel':deque(cancels),'bind':deque(bindings)})
        self.bound=None

    def bind_call(self,ticket):
        if not isinstance(ticket,CallTicket) or ticket.handle is not self.handle:
            raise ValueError('Wrong synthetic call handle')
        self._record(('bind',ticket.kind,ticket.limit))
        self.bound=ticket
        self._result('bind',None)

    def reap_call(self,ticket,timeout_ms):
        if ticket is not self.bound: raise ValueError('Wrong synthetic pending ticket')
        self._record(('reap',ticket.kind,timeout_ms))
        value=self._result('reap',None)
        if value is None or isinstance(value,(ReadResult,WriteResult)):
            return Completion(ticket,value)
        return value  # Can deliberately simulate a malformed/foreign report.

    def cancel_call(self,ticket,timeout_ms):
        if ticket is not self.bound: raise ValueError('Wrong synthetic pending ticket')
        self._record(('host-cancel',ticket.kind,timeout_ms))
        return self._result('cancel',CancelReply(ticket,True))
