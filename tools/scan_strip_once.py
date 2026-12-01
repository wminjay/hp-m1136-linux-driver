# SPDX-License-Identifier: GPL-2.0-or-later
"""Private child entry for one sealed 1200 dpi strip maintenance transaction.

The child reports its phase results. The caller must independently verify the
fixed qualification and capture archives before using this report for cleanup.
"""
import argparse
from pathlib import Path
import sys

from driver_reimplementation.scanner_capture_files import encoded
from driver_reimplementation.scanner_capture_profile import STRIP_CONFIGURATIONS_1200
from driver_reimplementation.scanner_settings import ScanRect
from tools import scan_capture_package as package
from tools import scan_sane_1200 as service
from tools.scan_capture_once import read_template


SCHEMA = 'm1136-strip-child-v1'
MAX_ENVELOPE_BYTES = 65536
DEVICE_LOCK = Path('/var/lib/m1136-independent/usb.lease')
PROFILES = {candidate.capture: candidate for candidate in STRIP_CONFIGURATIONS_1200.values()}


def _outcome(envelope):
    phases = {row['event']: row for row in envelope['events']}
    if envelope['error'] or ('qualification-intent' in phases and 'lease-settled' not in phases):
        return ('unknown-ownership', 4) if 'qualification-intent' in phases else ('no-operation', 3)
    if 'cancelled-before-open' in phases:
        return 'cancelled-before-open', 130
    if 'lease-settled' in phases:
        if 'capture-verified' in phases:
            category = phases['capture-verified']['classification']
            if category == 'known-scan-normal':
                return 'known-normal', 0
            if category == 'known-settings-changed-before-lock':
                return 'capture-settings-mismatch', 2
            if category == 'known-scan-rejected':
                return 'known-rejected', 2
            if category == 'known-scan-cancelled':
                if envelope['capture']['scan_may_have_started'] is False:
                    return 'cancelled-before-start', 130
                return 'known-cancelled', 130
        if 'cancelled-before-capture' in phases:
            return 'cancelled-before-start', 130
        if phases.get('qualification-verified', {}).get('classification') == 'known-settings-changed-before-lock':
            return 'configuration-settings-mismatch', 2
    return 'unknown-ownership', 4


def main(argv, *, admit):
    """Run only via the sealed caller, which supplies the admission function."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--template', type=Path, required=True)
    parser.add_argument('--template-sha256', required=True)
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--library-sha256', required=True)
    parser.add_argument('--address', type=int, choices=range(1, 128), metavar='USB_ADDRESS', required=True)
    parser.add_argument('--device-lock', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--profile', choices=tuple(PROFILES), required=True)
    args = parser.parse_args(argv)
    candidate = PROFILES[args.profile]
    envelope = dict(schema=SCHEMA, profile=args.profile, address=args.address,
                    template_sha256=args.template_sha256, library_sha256=args.library_sha256,
                    output=str(args.output), events=[], qualification=None, capture=None, error=None)

    def record(event, **facts):
        if event in ('qualification-return', 'capture-return'):
            envelope[event.removesuffix('-return')] = facts.pop('result')
        envelope['events'].append(dict(sequence=len(envelope['events']), event=event, **facts))

    try:
        if not callable(admit) or args.device_lock != DEVICE_LOCK:
            raise ValueError('Sealed admission and provisioned shared USB lease required')
        if not all(path.is_absolute() for path in (args.template, args.library, args.output)):
            raise ValueError('Absolute template, library and output paths required')
        if args.output.parent.resolve(strict=True) != args.output.parent or args.output.exists() or args.output.is_symlink():
            raise ValueError('New output under a canonical parent required')
        if not all(package.sha256_pin(pin) for pin in (args.template_sha256, args.library_sha256)):
            raise ValueError('Reviewed template and library SHA-256 pins required')
        template = read_template(args.template, args.template_sha256)
        service._execute_strip(candidate, args.output, template, ScanRect(*candidate.rect), args.address,
                               args.library, args.library_sha256, args.device_lock, admit=admit, record_phase=record)
    except Exception as error:
        envelope['error'] = dict(type=type(error).__name__, message=str(error)[:256])

    envelope['classification'], code = _outcome(envelope)
    raw = encoded(envelope)
    if len(raw) > MAX_ENVELOPE_BYTES:
        raise ValueError('Sealed strip child envelope exceeds its byte budget')
    sys.stdout.buffer.write(raw)
    sys.stdout.buffer.flush()
    return code
