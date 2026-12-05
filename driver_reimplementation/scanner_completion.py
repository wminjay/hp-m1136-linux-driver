# SPDX-License-Identifier: GPL-2.0-or-later
"""Host transfer-completion contracts, NOT scanner CANCEL/RELEASE messages.

A provider must register the ticket before starting a read/write, retain every
native buffer/context, and attest completion only after no worker/callback can
access them again. Python records cannot prove that a native provider did so.
This module contains no native backend, event loop, device access or finalizer.
"""
from dataclasses import dataclass


@dataclass(frozen=True,eq=False)
class CallTicket:
    kind: str  # 'read' or 'write'; identity, NOT equality, binds a completion.
    handle: object
    limit: int
    outgoing: bytes | None


@dataclass(frozen=True)
class Completion:
    ticket: CallTicket
    result: object | None  # Final ReadResult/WriteResult; None means still pending.


@dataclass(frozen=True)
class CancelReply:
    ticket: CallTicket
    accepted: bool | None
    error: str | None=None


@dataclass(frozen=True)
class RecoveryReceipt:
    ticket: CallTicket
    completed: bool
    initial: object | None
    final: object | None
    at_ms: int | None
    # Final read bytes/count are cumulative for THIS ONE backend call, not a
    # delta, whole frame or whole multi-segment command. Never blindly append.


class RecoveryError(RuntimeError):
    def __init__(self,reason,*,ticket=None,receipt=None,candidate=None,cause=None):
        super().__init__(reason)
        self.ticket=ticket
        self.receipt=receipt
        self.candidate=candidate  # Rejected provider evidence is not confirmation.
        self.cause=cause
