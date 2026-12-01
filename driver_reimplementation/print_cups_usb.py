# SPDX-License-Identifier: GPL-2.0-or-later
"""CUPS backend for the fixed Linux M1136 PRINT interface."""
import argparse
from contextlib import ExitStack, suppress
import fcntl
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import select
import signal
import stat
import struct
import sys

from . import print_zjs as zjs
from .device_linux import DeviceBackend, DeviceLibrary
from .print_cups_documents import compose_rendered_documents
from .print_cups_job_ticket import read_job_ticket
from .print_job import PROLOGUE
from .usb_lease import UsbBusy, usb_lease


URI = 'm1136usb:/printer'
OK, HOLD, CANCEL = 0, 3, 5  # cups/backend.h
USB_BLOCK = 65536
SIZE_LIMIT = zjs.MAX_STREAM
RENDER_TOKEN_SIZE = 32
RENDER_HEADER_SIZE = RENDER_TOKEN_SIZE + 4
EMPTY_END = (zjs.Chunk(zjs.END_JBIG, (), b''), zjs.Chunk(zjs.END_PAGE, (), b''))
USB_PORT = Path('/sys/bus/usb/devices/1-1.3')
# ZJS ID and aligned JBIG width and height. JB5 and Monarch share code 96.
PAGE_GEOMETRY = frozenset((
    (9, 4800, 6827), (2, 4928, 6400), (3, 4928, 8200),
    (24, 2304, 3300), (24, 2304, 3296), (25, 3328, 4758), (25, 3296, 4761),
    (71, 2176, 3300), (71, 2176, 3296), (72, 3328, 4525), (72, 3296, 4525),
    (96, 4032, 5814), (96, 4000, 5812), (1, 4160, 6100),
    (34, 4320, 6117), (34, 4320, 6120), (89, 4160, 5942), (17, 4480, 6250), (10, 4928, 7600),
    (96, 2048, 4242), (27, 2304, 4938), (81, 2304, 5500),
    (91, 3648, 5208), (91, 3648, 5210), (100, 3968, 5706), (100, 3968, 5708),
))
MEDIA_TYPES = frozenset((0, 258, 282, 262, 283, 2, 265, 513, 514, 515, 512, 267))
LIBUSB_NO_DEVICE, LIBUSB_BUSY = -4, -6


class UsbPrinterMissing(OSError):
    """The device's cached USB fields disappeared or native open found no device."""


def device_address(port=USB_PORT):
    def field(name):
        return (port / name).read_text(encoding='ascii').strip()

    identity = {'busnum': '1', 'devpath': '1.3', 'idVendor': '03f0', 'idProduct': '042a',
                'serial': '000000000QHDAGR6PR1a'}
    try:
        address = field('devnum')
        same_device = all(field(name) == value for name, value in identity.items())
        if not same_device or not re.fullmatch(r'[0-9]{1,3}', address) or not 1 <= int(address) <= 127:
            raise OSError('Unexpected M1136 USB identity')
        if field('devnum') != address:
            raise OSError('M1136 USB address changed')
    except FileNotFoundError as exc:
        raise UsbPrinterMissing('Configured M1136 is unavailable on USB') from exc
    except (OSError, UnicodeError) as exc:
        raise OSError('Configured M1136 is unavailable on USB') from exc
    return int(address)


def check_job(job):
    if not job.startswith(PROLOGUE) or len(job) > SIZE_LIMIT:
        raise ValueError('Expected bounded M1136 CUPS ZJS job')
    chunks = zjs.decode_stream(job[len(PROLOGUE):])
    start = zjs.Chunk(zjs.START_DOC, tuple(zjs.UIntItem(a, b) for a, b in ((1, 0), (0, 0), (2, 1))), b'')
    if len(chunks) < 7 or chunks[0] != start or chunks[-1] != zjs.Chunk(zjs.END_DOC, (), b''):
        raise ValueError('Incomplete M1136 document')
    fixed_fields = {7: 1, 8: 600, 9: 600, 16: 1}
    cursor = 1
    while cursor < len(chunks) - 1:
        head, bih = chunks[cursor:cursor + 2]
        fields = {item.identifier: item.value for item in head.items if item.identifier != 4}
        copies = [item.value for item in head.items if item.identifier == 4]
        paper = fields.get(3)
        source = fields.get(5)
        media = fields.get(6)
        toner_save = fields.get(23)
        width, height = fields.get(12), fields.get(13)
        if (head.kind != zjs.START_PAGE or head.data or (paper, width, height) not in PAGE_GEOMETRY or
                source not in (2, 7) or media not in MEDIA_TYPES or
                toner_save not in (0, 1) or len(copies) != 1 or not 1 <= copies[0] <= 999):
            raise ValueError('Unexpected M1136 CUPS page fields')
        expected = {**fixed_fields, 3: paper, 5: source, 6: media, 12: width, 13: height,
                    17: width, 18: height, 23: toner_save}
        if 22 in fields:
            expected[22] = 1
        if fields != expected or len(head.items) != len(expected) + 1:
            raise ValueError('Unexpected M1136 CUPS page fields')
        if (bih.kind != zjs.JBIG_BIH or bih.items or len(bih.data) != zjs.BIH.size or
                zjs.BIH.unpack(bih.data) != (0, 0, 1, 0, width, height, 128, 0, 0, 3, 92)):
            raise ValueError('Unexpected M1136 JBIG header')
        cursor += 2
        first = cursor
        while chunks[cursor].kind == zjs.JBIG_HID:
            block = chunks[cursor]
            if block.items or len(block.data) > USB_BLOCK or len(block.data) % 16:
                raise ValueError('Unexpected M1136 JBIG block')
            if chunks[cursor + 1].kind == zjs.JBIG_HID and len(block.data) != USB_BLOCK:
                raise ValueError('Short interior M1136 JBIG block')
            cursor += 1
        if cursor == first or chunks[cursor:cursor + 2] != EMPTY_END:
            raise ValueError('Incomplete M1136 page')
        tail = b''.join(chunk.data for chunk in chunks[max(first, cursor - 2):cursor])
        body = tail.rstrip(b'\0')
        if len(tail) - len(body) >= 16 or not body.endswith(b'\xff\x02'):
            raise ValueError('Incomplete M1136 JBIG terminator')
        cursor += 2


def write_once(state, queue, job_id, job, make_device, stopped, *, device_lock=None):
    """Serialize this device and retire the job identity before the first OUT."""
    if not re.fullmatch(r'[0-9]{1,10}', job_id) or not re.fullmatch(r'[A-Za-z0-9_-]{1,127}', queue):
        raise ValueError('Unexpected CUPS queue or job identity')
    check_job(job)
    with ExitStack() as stack:
        lease = stack.enter_context(usb_lease(device_lock))
        directory = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, directory)
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise OSError('Backend state directory must be private to its service user')
        lock = os.open('device.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory)
        stack.callback(os.close, lock)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise UsbBusy('M1136 print backend is busy in another process') from exc
        marker = f'{queue}.{int(job_id)}.attempt'
        if stopped():
            return CANCEL
        for name, reason in (('device.pending', 'Previous USB transfer needs reconciliation'),
                             (marker, 'USB attempt already recorded for this CUPS job')):
            try:
                os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                continue
            raise OSError(reason)

        backend = make_device()
        preparing = f'.device-pending-{secrets.token_hex(8)}'
        intent = os.open(preparing, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                         0o600, dir_fd=directory)
        try:
            with os.fdopen(intent, 'wb') as record:
                record.write(f'{len(job)} {hashlib.sha256(job).hexdigest()}\n'.encode('ascii'))
                record.flush()
                os.fsync(record.fileno())
            os.rename(preparing, 'device.pending', src_dir_fd=directory, dst_dir_fd=directory)
        except BaseException:
            with suppress(FileNotFoundError):
                os.unlink(preparing, dir_fd=directory)
            raise
        os.fsync(directory)
        lease.begin('print')

        def settle():
            # The device is settled. Keep the per-job metadata available
            # if the process stops before removing the local latch.
            lease.settle()
            os.unlink('device.pending', dir_fd=directory)
            os.fsync(directory)

        if stopped():
            settle()
            return CANCEL
        claim = backend.claim(5000)
        if not claim.acquired or not claim.settled or claim.error or claim.handle is None:
            if (claim.acquired is False and claim.handle is None and claim.settled and
                    not backend.possibly_inflight and getattr(backend, 'failed_claim_released', False) is True):
                settle()
                if stopped():
                    return CANCEL
                native_error = getattr(backend, 'released_open_error', None)
                if native_error == LIBUSB_NO_DEVICE:
                    raise UsbPrinterMissing('Configured M1136 is unavailable on USB')
                if native_error == LIBUSB_BUSY:
                    raise UsbBusy('M1136 USB interface was busy at open')
            raise OSError('Cannot claim M1136 USB PRINT interface')
        attempted = False
        try:
            if not stopped():
                os.link('device.pending', marker, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
                os.fsync(directory)
                for pos in range(0, len(job), USB_BLOCK):
                    if stopped():
                        break
                    attempted = True
                    block = job[pos:pos + USB_BLOCK]
                    result = backend.write(claim.handle, block, 10000)
                    if not result.settled or result.error or result.count != len(block):
                        raise OSError('USB write incomplete or unknown; job held')
        finally:
            if backend.possibly_inflight:
                raise OSError('USB call still unresolved; job held')
            cleanup = backend.close(claim.handle, 5000)
            if not cleanup.released or not cleanup.settled or cleanup.error:
                raise OSError('USB cleanup uncertain; job held')
        canceled = stopped()
        if not (canceled and attempted):
            settle()
        if canceled:
            return HOLD if attempted else CANCEL
        return OK


def verified_render_input(data, token_path, ticket):
    with os.fdopen(os.open(token_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC), 'rb') as token_file:
        info = os.fstat(token_file.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid or stat.S_IMODE(info.st_mode) != 0o640
                or info.st_size != RENDER_TOKEN_SIZE):
            raise OSError('Unexpected private CUPS render token')
        token = token_file.read(RENDER_TOKEN_SIZE + 1)
    if len(token) != RENDER_TOKEN_SIZE:
        raise OSError('Incomplete private CUPS render token')
    documents = []
    offset = total = completed = 0
    while offset < len(data) and completed < ticket.document_count:
        start = offset + RENDER_HEADER_SIZE
        if start > len(data) or not hmac.compare_digest(data[offset:offset + RENDER_TOKEN_SIZE], token):
            raise ValueError('Unexpected or missing private CUPS render header')
        length, = struct.unpack_from('>I', data, offset + RENDER_TOKEN_SIZE)
        end = start + length
        total += length
        if end > len(data) or total > SIZE_LIMIT:
            raise ValueError('Incomplete private CUPS document or total render budget exceeded')
        # An authenticated zero-length frame accounts for an empty PDF selection.
        if length:
            documents.append(data[start:end])
        completed += 1
        offset = end
    if completed != ticket.document_count or offset != len(data):
        raise ValueError('CUPS job did not produce all expected documents')
    if not documents:
        return b''
    if len(documents) == 1:
        return documents[0]
    return compose_rendered_documents(b''.join(documents), document_count=len(documents),
                                      copies=ticket.copies, handling=ticket.handling, validate_document=check_job)


def read_job_input(fd, limit, stopped):
    """Read a complete CUPS stream, or return None on cancellation before EOF."""
    poller = select.poll()
    poller.register(fd, select.POLLIN)
    data = bytearray()
    while not stopped():
        ready = poller.poll(100)
        if stopped():
            break
        if not ready:
            continue
        # Read on hangup too: a closed writer can still leave buffered bytes.
        chunk = os.read(fd, min(USB_BLOCK, limit + 1 - len(data)))
        if stopped():
            break
        if not chunk:
            return bytes(data)
        data.extend(chunk)
        if len(data) > limit:
            raise ValueError('CUPS print stream exceeded its budget')
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--device-lock', type=Path, help='provisioned shared Linux USB lease file')
    parser.add_argument('--cups-socket', type=Path, help='private scheduler Unix socket')
    parser.add_argument('--render-token', type=Path, help='private scheduler render token file')
    parser.add_argument('job', nargs='*')
    args = parser.parse_args()
    if not args.job:
        try:
            device_address()
        except OSError:
            return OK
        print(f'direct {URI} "HP LaserJet M1136" "M1136 Independent USB"')
        return OK
    if len(args.job) not in (5, 6) or os.getenv('DEVICE_URI') != URI:
        return CANCEL
    if (args.cups_socket is None) != (args.render_token is None):
        print('ERROR: Incomplete private CUPS backend configuration', file=sys.stderr)
        return HOLD
    raw = os.getenv('CONTENT_TYPE') == 'application/vnd.cups-raw'
    # CUPS can pass explicit raw and unrecognized automatic-format inputs
    # through unchanged. Their copy counts belong to the supplied ZJS.
    if raw and args.job[3] != '1':
        print('ERROR: Raw ZJS already specifies its copy counts. Submit raw jobs with copies=1.', file=sys.stderr)
        return CANCEL
    canceled = False

    def stop(signum, frame):
        nonlocal canceled
        canceled = True

    def device():
        address = device_address()
        return DeviceBackend(DeviceLibrary(args.library, args.sha256), address, 0, cups_print=True)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        limit = SIZE_LIMIT
        if args.cups_socket and not raw:
            limit += RENDER_HEADER_SIZE * zjs.MAX_CHUNKS
        if len(args.job) == 6:
            with open(args.job[5], 'rb') as source:
                job = read_job_input(source.fileno(), limit, lambda: canceled)
        else:
            job = read_job_input(sys.stdin.fileno(), limit, lambda: canceled)
        if job is None or canceled:
            return CANCEL
        queue = os.getenv('PRINTER', '')
        if args.cups_socket:
            try:
                ticket = read_job_ticket(args.cups_socket, queue, args.job[0], args.job[3])
            except (OSError, ValueError) as exc:
                raise OSError('Cannot verify active private CUPS job attributes') from exc
            if raw:
                if ticket.document_count != 1:
                    raise ValueError('Raw ZJS requires a single-document CUPS job')
            else:
                job = verified_render_input(job, args.render_token, ticket)
                if not job:
                    if canceled:
                        return CANCEL
                    print('INFO: No pages in the verified CUPS selection', file=sys.stderr)
                    return OK
        result = write_once(args.state, queue, args.job[0], job, device, lambda: canceled,
                            device_lock=args.device_lock)
        if result == OK:
            print(f'INFO: Independent USB confirmed {len(job)} bytes', file=sys.stderr)
        return result
    except ValueError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return CANCEL
    except UsbPrinterMissing:
        print('ERROR: This job was held because the M1136 was unavailable on USB. '
              'Check its power and configured USB connection.', file=sys.stderr)
        return HOLD
    except UsbBusy:
        print('ERROR: This job was held because M1136 USB was busy. '
              'Wait for the other USB operation to finish.', file=sys.stderr)
        return HOLD
    except (OSError, RuntimeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return HOLD


if __name__ == '__main__':
    raise SystemExit(main())
