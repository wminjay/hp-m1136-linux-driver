#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Render the optional LAN configuration for the independent CUPS and AirSane services."""
import argparse
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, IPv6Network, ip_network
import os
from pathlib import Path
import re
import stat
import sys

CONFIG = Path('/etc/m1136-independent/lan.conf')
AVAHI_DIR = Path('/etc/avahi/services')
AVAHI_SERVICE = 'm1136-independent-airprint.service'
AIRSANE = '/usr/local/bin/airsaned'
PRIVATE_AIRSANE = Path('/usr/lib/m1136-independent/airsaned-lineart')
FIXED_GRAY_1200 = CONFIG.with_name('airsane-fixed-gray-1200')
FIXED_GRAY_1200_ENV = 'M1136_AIRSANE_FIXED_GRAY_1200'
PRINTER_UUID_LINE = re.compile(r'^UUID urn:uuid:([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$', re.MULTILINE)


@dataclass(frozen=True)
class Profile:
    address: IPv4Address
    clients: tuple[IPv4Network | IPv6Network, ...]
    interface: str
    hostname: str
    ipp_port: int
    escl_port: int


def parse_profile(text):
    fields = {}
    expected = set(Profile.__annotations__)
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        name, sep, value = line.partition('=')
        name, value = name.strip(), value.strip()
        if not sep or name not in expected or name in fields or not value:
            raise ValueError('Unknown, duplicate or empty LAN profile field')
        fields[name] = value
    if set(fields) != expected:
        raise ValueError('LAN profile requires address, clients, interface, hostname, ipp_port and escl_port')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,15}', fields['interface']):
        raise ValueError('Invalid interface name')
    if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.local', fields['hostname']):
        raise ValueError('Expected a Bonjour .local host name')
    address = IPv4Address(fields['address'])
    clients = tuple(ip_network(item.strip()) for item in fields['clients'].split(','))
    if not any(client.version == 4 for client in clients):
        raise ValueError('At least one IPv4 client range is required for IPP')
    if address.is_unspecified or address.is_multicast or address.is_loopback:
        raise ValueError('Expected a concrete IPv4 LAN listener')
    ports = []
    for name in ('ipp_port', 'escl_port'):
        value = fields[name]
        if not re.fullmatch(r'[0-9]{1,5}', value) or not 1 <= int(value) <= 65535:
            raise ValueError(f'Invalid {name}')
        ports.append(int(value))
    if ports[0] == ports[1]:
        raise ValueError('IPP and eSCL must use separate ports')
    return Profile(address, clients, fields['interface'], fields['hostname'], *ports)


def read_admin_config(path, limit, label):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_size > limit:
            raise ValueError(f'Expected a small administrator-owned {label}')
        with os.fdopen(os.dup(fd), 'rb') as stream:
            data = stream.read(limit + 1)
        if len(data) != info.st_size:
            raise ValueError(f'{label} changed while reading')
    finally:
        os.close(fd)
    return data


def read_profile(path):
    data = read_admin_config(path, 4096, 'LAN profile')
    return parse_profile(data.decode('ascii')) if data is not None else None


def cups_client_allow(client):
    if client.version == 4:
        return f'  Allow {client}'
    return f'  Allow [{client.network_address}]/{client.prefixlen}'


def cups_config(run, profile):
    endpoints = [f'Listen {run}/cups.sock']
    allowed = ['  Allow localhost']
    if profile:
        endpoints.append(f'Listen {profile.address}:{profile.ipp_port}')
        if any(client.version == 6 for client in profile.clients):
            endpoints.append(f'Listen [::]:{profile.ipp_port}')
        endpoints.append(f'ServerAlias {profile.hostname}')
        allowed.extend(cups_client_allow(client) for client in profile.clients)
    # Keep CUPS's built-in Avahi publisher disabled: Debian CUPS 2.4 advertises
    # TLS=1.2 and printer-type=0x2 even with CreateSelfSignedCerts=No, which
    # prevents macOS/iOS from auto-selecting driverless AirPrint. Driverless
    # AirPrint DNS-SD is synced separately via avahi_service_xml().
    endpoints.append('Browsing Off')
    return '\n'.join([
        *endpoints, 'DefaultEncryption Never', 'DefaultShared No', 'WebInterface No', 'LogLevel info',
        'PreserveJobHistory Yes', 'PreserveJobFiles No', '<Location />',
        '  Order deny,allow', *allowed, '</Location>', '<Location /admin>',
        '  Order deny,allow', '  Allow localhost', '  AuthType Default', '  Require user @SYSTEM',
        '</Location>', '',
    ])


def avahi_service_xml(profile, printer_uuid):
    if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', printer_uuid):
        raise ValueError('Invalid printer UUID for AirPrint announcement')
    return f'''<?xml version="1.0" standalone="no"?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<!-- Driverless AirPrint / IPP Everywhere DNS-SD for independent M1136 CUPS.
     Managed dynamically from lan.conf; omit TLS=1.2 and CUPS printer-type so
     macOS/iOS auto-select AirPrint without requiring a vendor driver. -->
<service-group>
  <name replace-wildcards="yes">HP LaserJet M1136 Independent @ %h</name>
  <service>
    <type>_ipp._tcp</type>
    <subtype>_universal._sub._ipp._tcp</subtype>
    <subtype>_print._sub._ipp._tcp</subtype>
    <port>{profile.ipp_port}</port>
    <txt-record>txtvers=1</txt-record>
    <txt-record>qtotal=1</txt-record>
    <txt-record>rp=printers/M1136Independent</txt-record>
    <txt-record>ty=HP LaserJet M1136 Independent</txt-record>
    <txt-record>product=(HP LaserJet M1136 Independent)</txt-record>
    <txt-record>note=Independent Linux Driver - {profile.hostname}</txt-record>
    <txt-record>adminurl=http://{profile.hostname}:{profile.ipp_port}/printers/M1136Independent</txt-record>
    <txt-record>priority=0</txt-record>
    <txt-record>UUID={printer_uuid}</txt-record>
    <txt-record>pdl=application/pdf,image/urf,image/pwg-raster,image/jpeg,image/png</txt-record>
    <txt-record>URF=V1.4,CP1,W8,PQ3-4,RS600,FN3</txt-record>
    <txt-record>Color=F</txt-record>
    <txt-record>Duplex=F</txt-record>
    <txt-record>Transparent=T</txt-record>
    <txt-record>Binary=T</txt-record>
  </service>
</service-group>
'''


def read_printer_uuid(state_dir):
    conf = Path(state_dir) / 'config/printers.conf'
    text = conf.read_text(encoding='utf-8')
    match = PRINTER_UUID_LINE.search(text)
    if not match:
        raise ValueError('Missing printer UUID in printers.conf')
    return match.group(1)


def sync_avahi(state_dir, profile, avahi_dir=AVAHI_DIR, *, remove=False):
    avahi_dir = Path(avahi_dir)
    target = avahi_dir / AVAHI_SERVICE
    if remove or profile is None:
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        return
    if not avahi_dir.is_dir():
        return
    xml = avahi_service_xml(profile, read_printer_uuid(state_dir)).encode('ascii')
    staging = avahi_dir / f'.{AVAHI_SERVICE}.{os.getpid()}'
    fd = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    try:
        os.fchmod(fd, 0o644)
        written = os.write(fd, xml)
        if written != len(xml):
            raise OSError('Short write on AirPrint Avahi service')
        os.fsync(fd)
    except Exception:
        os.close(fd)
        staging.unlink(missing_ok=True)
        raise
    os.close(fd)
    os.replace(staging, target)


def airsane_program():
    try:
        info = PRIVATE_AIRSANE.lstat()
    except FileNotFoundError:
        return AIRSANE
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or not info.st_mode & 0o001:
        raise ValueError('Expected a root-owned executable for independent AirSane')
    return str(PRIVATE_AIRSANE)


def airsane_args(run, sane_dir, profile, program=AIRSANE):
    args = [
        program, '--local-scanners-only=true', '--web-interface=false', '--reset-option=false',
        '--hotplug=false', '--network-hotplug=false',
        f'--options-file={sane_dir}/options.conf', f'--ignore-list={sane_dir}/ignore.conf',
    ]
    if not profile:
        return args + [f'--unix-socket={run}/eSCL.sock', '--mdns-announce=false']
    return args + [
        f'--interface={profile.interface}', f'--listen-port={profile.escl_port}', '--mdns-announce=true',
        f'--announce-base-url=http://{profile.hostname}:{profile.escl_port}', f'--access-file={run}/access.conf',
    ]


def airsane_access(profile):
    # Cutover polls ScannerStatus at the configured LAN endpoint. Linux uses
    # that same address as the source of the local connection.
    return '\n'.join(['allow 127.0.0.1', 'allow ::1', f'allow {profile.address}/32',
                      *(f'allow {client}' for client in profile.clients), 'deny 0.0.0.0/0', 'deny ::/0', ''])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('service', choices=('cups', 'airsane', 'avahi'))
    parser.add_argument('run', type=Path)
    parser.add_argument('--profile', type=Path, default=CONFIG)
    parser.add_argument('--sane-dir', type=Path, default=Path('/usr/share/m1136-independent/sane'))
    parser.add_argument('--avahi-dir', type=Path, default=AVAHI_DIR)
    parser.add_argument('--remove', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.service == 'avahi':
            profile = None if args.remove else read_profile(args.profile)
            sync_avahi(args.run, profile, args.avahi_dir, remove=args.remove)
            return 0
        profile = read_profile(args.profile)
        if args.service == 'cups':
            sys.stdout.write(cups_config(args.run, profile))
        else:
            fixed_gray = read_admin_config(FIXED_GRAY_1200, 2, 'AirSane fixed Gray8 setting')
            if fixed_gray is not None and fixed_gray != b'1\n':
                raise ValueError('Expected 1 in the AirSane fixed Gray8 setting')
            environment = os.environ.copy()
            environment.pop(FIXED_GRAY_1200_ENV, None)
            if fixed_gray is not None:
                environment[FIXED_GRAY_1200_ENV] = '1'
            command = airsane_args(args.run, args.sane_dir, profile, airsane_program())
            if profile:
                (args.run / 'access.conf').write_text(airsane_access(profile), encoding='ascii')
            os.execve(command[0], command, environment)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
