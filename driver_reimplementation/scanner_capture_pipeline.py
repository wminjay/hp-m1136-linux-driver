"""Offline synthetic-batch → identity gate → selector → private file journal.

No live sources, capture start command, USB handles or service operations.
A local batch acknowledgement is deliberately NOT called a kernel flush.
"""
import threading
from .scanner_usbmon import CaptureFault
from .scanner_capture_boundary import BatchAdapter
from .scanner_capture_store import PrivateJournal


class CapturePipeline:
    def __init__(self,adapter,journal):
        if type(adapter) is not BatchAdapter or type(journal) is not PrivateJournal:
            raise ValueError('Explicit adapter and private journal required')
        if adapter.capture.identity!=journal.identity or adapter.capture.abi!=journal.abi:
            raise ValueError('Source and journal metadata differ')
        self.adapter=adapter; self.journal=journal; self.failed=False; self.finished=False
        self._thread=threading.current_thread(); self._busy=False

    def process(self,batch,*,witness,copy_payload=None):
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Wrong/reentrant pipeline controller')
        if self.failed or self.finished: raise CaptureFault('Pipeline stopped')
        self._busy=True
        try:
            records=self.adapter.accept(batch,witness=witness,copy_payload=copy_payload)
            for record in records: self.journal.append(record)
            self.journal.checkpoint()
            self.adapter.check_current(witness)
            self.adapter.acknowledge_local(batch)
            return len(records)
        except BaseException:
            self.failed=True; raise
        finally: self._busy=False

    def finish(self,*,identity,at_ms,final_stats,witness):
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Wrong/reentrant pipeline controller')
        if self.failed or self.finished or self.adapter.pending is not None: raise CaptureFault('Cannot seal a failed/pending pipeline as finished')
        self._busy=True
        try:
            self.adapter.check_current(witness)
            self.adapter.gate.check(witness,at_ms)
            summary=self.adapter.capture.finish(identity=identity,at_ms=at_ms,final_stats=final_stats)
            result=self.journal.seal(summary); self.finished=True; return result
        except BaseException:
            self.failed=True; raise
        finally: self._busy=False

    def close_files(self):
        """Explicit local fd cleanup only; no source release or evidence deletion."""
        if threading.current_thread() is not self._thread or self._busy: raise CaptureFault('Wrong/reentrant pipeline controller')
        self.journal.close()
