#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate a complete CUPS gzip document before publishing decoded bytes."""

from contextlib import nullcontext
import os
import stat
import struct
import sys
import tempfile
import zlib


BLOCK = 64 * 1024
TOKEN_SIZE = 32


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


def stage_gzip(source, decoded):
    member = None
    complete = False
    while block := source.read(BLOCK):
        while block:
            if member is None:
                member = zlib.decompressobj(16 + zlib.MAX_WBITS)
            decoded.write(member.decompress(block, BLOCK))
            if member.eof:
                block = member.unused_data
                member = None
                complete = True
            else:
                block = member.unconsumed_tail
    if member is not None or not complete:
        raise ValueError('Incomplete gzip document')


def write_all(chunk):
    remaining = memoryview(chunk)
    while remaining:
        remaining = remaining[os.write(1, remaining):]


def main():
    if len(sys.argv) not in (6, 7):
        print('ERROR: Expected CUPS gzip filter arguments', file=sys.stderr)
        return 1

    try:
        token_path = os.getenv('M1136_RENDER_TOKEN_FILE')
        token = read_token(token_path) if token_path is not None else None
        attest_pdf = (token is not None and os.getenv('CONTENT_TYPE') == 'application/pdf' and
                      os.getenv('CUPS_FILETYPE') == 'document')
        source = open(sys.argv[6], 'rb') if len(sys.argv) == 7 else nullcontext(sys.stdin.buffer)
        with source as compressed, tempfile.TemporaryFile() as decoded:
            stage_gzip(compressed, decoded)
            length = decoded.tell()
            decoded.seek(0)
            if attest_pdf:
                write_all(b'M13G' + token + struct.pack('>Q', length))
            while chunk := decoded.read(BLOCK):
                write_all(chunk)
    except (OSError, ValueError, zlib.error) as exc:
        print(f'ERROR: Cannot decode complete CUPS gzip document: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
