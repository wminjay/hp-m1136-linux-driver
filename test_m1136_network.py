"""Check local defaults, LAN ACL rendering and malformed network profiles."""
import os
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.m1136_network import (
    AIRSANE, PRIVATE_AIRSANE, airsane_access, airsane_args, airsane_program,
    cups_config, parse_profile, read_profile,
)

PROFILE = """address=192.168.100.30
clients=192.168.100.10/32,fe80::10/128
interface=eth0
hostname=printpi.local
ipp_port=1631
escl_port=18090
"""


class NetworkProfileTest(unittest.TestCase):
    def test_airsane_prefers_the_installed_private_program(self):
        with patch.object(Path, 'lstat', side_effect=FileNotFoundError):
            self.assertEqual(airsane_program(), AIRSANE)
        with patch.object(Path, 'lstat', return_value=SimpleNamespace(st_uid=0, st_mode=0o100555)):
            args = airsane_args('/run/scan-test', '/etc/sane-test', None, airsane_program())
            self.assertEqual(args[0], str(PRIVATE_AIRSANE))
            self.assertIn('--unix-socket=/run/scan-test/eSCL.sock', args)
        for owner, mode in ((1000, 0o100555), (0, 0o100775), (0, 0o120777), (0, 0o100644)):
            with self.subTest(owner=owner, mode=mode), patch.object(
                Path, 'lstat', return_value=SimpleNamespace(st_uid=owner, st_mode=mode)
            ), self.assertRaises(ValueError):
                airsane_program()

    def test_no_profile_exposes_only_unix_sockets(self):
        cups = cups_config('/run/cups-test', None)
        self.assertIn('Listen /run/cups-test/cups.sock\nBrowsing Off\n', cups)
        self.assertEqual(cups.count('Listen '), 1)
        self.assertIn('--unix-socket=/run/scan-test/eSCL.sock', airsane_args('/run/scan-test', '/etc/sane-test', None))
        self.assertIn('--mdns-announce=false', airsane_args('/run/scan-test', '/etc/sane-test', None))

    def test_lan_limits_both_endpoints_and_keeps_cups_admin_local(self):
        profile = parse_profile(PROFILE)
        cups = cups_config('/run/cups-test', profile)
        public, admin = cups.split('<Location /admin>', 1)
        self.assertIn('Listen 192.168.100.30:1631', public)
        self.assertIn('BrowseDNSSDSubTypes _cups,_print,_universal', public)
        self.assertIn('Allow 192.168.100.10/32', public)
        self.assertNotIn('192.168.100', admin)
        self.assertIn('Require user @SYSTEM', admin)
        args = airsane_args('/run/scan-test', '/etc/sane-test', profile)
        self.assertIn('--mdns-announce=true', args)
        self.assertIn('--interface=eth0', args)
        self.assertIn('--announce-base-url=http://printpi.local:18090', args)
        self.assertIn('allow 192.168.100.10/32\nallow fe80::10/128\ndeny 0.0.0.0/0\n', airsane_access(profile))

    def test_ambiguous_or_malformed_profiles_fail(self):
        for candidate in (PROFILE + 'ipp_port=631\n', PROFILE.replace('18090', '1631'),
                          PROFILE.replace('eth0', 'eth0 --hotplug=true'),
                          PROFILE.replace('printpi.local', 'printpi\nBrowsing On'),
                          PROFILE.replace('192.168.100.30', '0.0.0.0'),
                          PROFILE.replace('192.168.100.10/32', '192.168.100.10/24')):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                parse_profile(candidate)

    def test_missing_file_disables_network_but_writable_file_fails(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'lan.conf'
            self.assertIsNone(read_profile(path))
            path.write_text(PROFILE, encoding='ascii')
            path.chmod(0o666)
            with self.assertRaises(ValueError):
                read_profile(path)
            path.chmod(0o644)
            actual_fstat = os.fstat
            def root_metadata(fd):
                info = actual_fstat(fd)
                return SimpleNamespace(st_uid=0, st_mode=info.st_mode, st_size=info.st_size)
            with patch('tools.m1136_network.os.fstat', side_effect=root_metadata):
                self.assertEqual(read_profile(path), parse_profile(PROFILE))
