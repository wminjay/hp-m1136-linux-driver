"""Offline-only M1136 power-protocol research. No USB/network/spooler access.

Command bodies are inferred from HP's 2012 Windows language monitor.
INQUIRE transport was validated separately by query_printer.py on firmware
20140317. SET transport, firmware acceptance and persistence remain untested.
Do not pipe these offline previews to a printer.
"""
from __future__ import annotations
import argparse
import re

SLEEP_MINUTES = frozenset({1, 5, 15, 30, 60})
AUTO_OFF_MINUTES = frozenset({0, 30, 60, 120, 240, 480, 1440})


def query_body() -> bytes:
    return (b'@PJL INQUIRE POWERSAVETIME\n'
            b'@PJL INQUIRE INACTIVEOFFTIME\n')


def settings_body(sleep_minutes: int, auto_off_minutes: int) -> bytes:
    """Return an UNFRAMED, UNTESTED command body, never transmit it."""
    if type(sleep_minutes) is not int or sleep_minutes not in SLEEP_MINUTES:
        raise ValueError('sleep_minutes must be one of 1, 5, 15, 30, 60')
    if type(auto_off_minutes) is not int or auto_off_minutes not in AUTO_OFF_MINUTES:
        raise ValueError('auto_off_minutes must be 0 (Never), 30, 60, 120, 240, 480, or 1440')
    return (f'@PJL SET POWERSAVETIME={sleep_minutes}\n'
            f'@PJL SET INACTIVEOFFTIME={auto_off_minutes}\n').encode('ascii')


def parse_query_reply(data: bytes) -> dict[str, int]:
    """Parse INQUIRE reply text; verified against M1136 firmware 20140317.

    Only explicit INQUIRE replies with numeric values are recognized, not
    echoed SET commands. Conflicting duplicate values are rejected.
    """
    result: dict[str, int] = {}
    rx = rb'@PJL[ \t]+INQUIRE[ \t]+(POWERSAVETIME|INACTIVEOFFTIME)[ \t\r\n]+([0-9]+)(?=[\s\x00\x0c\x1b]|$)'
    for match in re.finditer(rx, data):
        key = match[1].decode('ascii')
        value = int(match[2])
        if key in result and result[key] != value:
            raise ValueError(f'Conflicting values for {key}')
        result[key] = value
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('query-preview')
    preview = sub.add_parser('set-preview')
    preview.add_argument('--sleep-minutes', required=True, type=int)
    preview.add_argument('--auto-off', required=True, help='minutes, or never')
    args = parser.parse_args()
    if args.command == 'query-preview':
        body = query_body()
    else:
        try:
            off = 0 if args.auto_off.lower() == 'never' else int(args.auto_off)
            body = settings_body(args.sleep_minutes, off)
        except ValueError as exc:
            parser.error(str(exc))
    print('OFFLINE PREVIEW ONLY — unframed command body; nothing sent:')
    print(repr(body))


if __name__ == '__main__':
    main()
