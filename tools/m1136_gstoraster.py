#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-or-later
"""Add a private completion receipt only after the renderer succeeds."""
from contextlib import suppress
import os
from pathlib import Path
import select
import signal
import stat
import subprocess
import sys


ENTRY = '/usr/lib/m1136-independent/cups/filter/gstoraster'
RENDERER = '/usr/lib/cups/filter/gstoraster'
TOKEN = '/run/m1136-independent-cups/render-token'
TOKEN_SIZE = 32
EMPTY = b'M13E'


def read_stdin(size, active):
    while active():
        ready, _, _ = select.select((0,), (), (), 0.1)
        if ready:
            return os.read(0, size)
    return None


def read_prefix(size, active):
    received = bytearray()
    while len(received) < size:
        chunk = read_stdin(size - len(received), active)
        if not chunk:
            break
        received.extend(chunk)
    return bytes(received)


def read_token(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or
                stat.S_IMODE(info.st_mode) != 0o640 or info.st_size != TOKEN_SIZE):
            raise ValueError('Invalid private CUPS render token file')
        token = os.read(fd, TOKEN_SIZE + 1)
        if len(token) != TOKEN_SIZE:
            raise ValueError('Incomplete private CUPS render token')
        return token
    finally:
        os.close(fd)


def forward_pdf(child, prefix, active):
    with child.stdin as dest:
        try:
            chunk = prefix
            while chunk:
                pending = memoryview(chunk)
                while pending:
                    pending = pending[os.write(dest.fileno(), pending):]
                chunk = read_stdin(65536, active)
        except BrokenPipeError:
            return False
    return chunk == b''


def main():
    entry = str(Path(__file__).resolve())
    if not entry.endswith(ENTRY):
        return 1
    token_path = entry.removesuffix(ENTRY) + TOKEN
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

    pdf_pipe = (len(sys.argv) == 6 and os.getenv('CUPS_FILETYPE') == 'document' and
                os.getenv('CONTENT_TYPE') == 'application/pdf')
    if pdf_pipe:
        prefix = read_prefix(len(EMPTY), lambda: not stopped)
        if prefix == EMPTY:
            record = read_prefix(TOKEN_SIZE + 1, lambda: not stopped)
            try:
                if not stopped and record == read_token(token_path):
                    return 0 if os.write(1, prefix + record) == len(EMPTY) + TOKEN_SIZE else 1
            except (OSError, ValueError):
                pass
            print('ERROR: Invalid private empty PDF receipt', file=sys.stderr)
            return 1
    if stopped:
        return 1

    child = subprocess.Popen([RENDERER, *sys.argv[1:]], start_new_session=True,
                             stdin=subprocess.PIPE if pdf_pipe else None, bufsize=0)
    if stopped:
        stop(None, None)
    complete = False
    try:
        complete = not pdf_pipe or forward_pdf(child, prefix, lambda: not stopped and child.poll() is None)
    except OSError as exc:
        print(f'ERROR: Cannot forward private PDF input: {exc}', file=sys.stderr)
        stop(None, None)
    result = child.wait()
    if result or stopped or not complete:
        return 1
    os.execv('/usr/bin/cat', ['cat', '--', token_path])


if __name__ == '__main__':
    raise SystemExit(main())
