#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-or-later
"""Add a private completion receipt only after the renderer succeeds."""
from contextlib import suppress
import os
from pathlib import Path
import signal
import subprocess
import sys


ENTRY = '/usr/lib/m1136-independent/cups/filter/gstoraster'
RENDERER = '/usr/lib/cups/filter/gstoraster'
TOKEN = '/run/m1136-independent-cups/render-token'


def main():
    entry = str(Path(__file__).resolve())
    if not entry.endswith(ENTRY):
        return 1
    stopped = False
    child = None

    def stop(signum, frame):
        nonlocal stopped
        stopped = True
        # gstoraster does not reliably forward TERM to its Ghostscript child.
        # Run it in its own session so both processes receive cancellation.
        if child is not None and child.returncode is None:
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGTERM)

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    child = subprocess.Popen([RENDERER, *sys.argv[1:]], start_new_session=True)
    if stopped:
        stop(None, None)
    result = child.wait()
    if result or stopped:
        return 1
    os.execv('/usr/bin/cat', ['cat', '--', entry.removesuffix(ENTRY) + TOKEN])


if __name__ == '__main__':
    raise SystemExit(main())
