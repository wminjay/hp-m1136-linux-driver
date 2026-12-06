"""Check local defaults, LAN ACL rendering and malformed network profiles."""
import os
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.m1136_network import (
    AIRSANE, AVAHI_SERVICE, FIXED_GRAY_1200, FIXED_GRAY_1200_ENV, PRIVATE_AIRSANE, airsane_access,
    airsane_args, airsane_program, avahi_service_xml, cups_config, main, parse_profile, read_profile, sync_avahi,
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
        self.assertIn('Listen /run/cups-test/cups.sock\nBrowsing Off\nDefaultEncryption Never\n', cups)
        self.assertEqual(cups.count('Listen '), 1)
        self.assertIn('--unix-socket=/run/scan-test/eSCL.sock', airsane_args('/run/scan-test', '/etc/sane-test', None))
        self.assertIn('--mdns-announce=false', airsane_args('/run/scan-test', '/etc/sane-test', None))

    def test_fixed_gray_setting_controls_only_the_airsane_environment(self):
        for setting in (None, b'1\n'):
            with (self.subTest(setting=setting),
                  patch('tools.m1136_network.read_profile', return_value=None),
                  patch('tools.m1136_network.read_admin_config', return_value=setting) as read,
                  patch('tools.m1136_network.airsane_program', return_value=str(PRIVATE_AIRSANE)),
                  patch.dict(os.environ, {FIXED_GRAY_1200_ENV: 'inherited', 'SANE_CONFIG_DIR': '/fixture'}),
                  patch('tools.m1136_network.os.execve') as execute):
                self.assertEqual(main(['airsane', '/run/scan-test']), 0)
                read.assert_called_once_with(FIXED_GRAY_1200, 2, 'AirSane fixed Gray8 setting')
                program, args, environment = execute.call_args.args
                self.assertEqual(program, str(PRIVATE_AIRSANE))
                self.assertIn('--unix-socket=/run/scan-test/eSCL.sock', args)
                self.assertEqual(environment['SANE_CONFIG_DIR'], '/fixture')
                self.assertEqual(environment.get(FIXED_GRAY_1200_ENV), '1' if setting else None)

    def test_malformed_gray_setting_prevents_airsane_start(self):
        with (patch('tools.m1136_network.read_profile', return_value=None),
              patch('tools.m1136_network.read_admin_config', return_value=b'0\n'),
              patch('tools.m1136_network.os.execve') as execute,
              patch('sys.stderr'),
              self.assertRaises(SystemExit) as exit_status):
            main(['airsane', '/run/scan-test'])
        self.assertEqual(exit_status.exception.code, 2)
        execute.assert_not_called()

    def test_lan_limits_both_endpoints_and_keeps_cups_admin_local(self):
        profile = parse_profile(PROFILE)
        cups = cups_config('/run/cups-test', profile)
        public, admin = cups.split('<Location /admin>', 1)
        self.assertIn('Listen 192.168.100.30:1631', public)
        self.assertIn('Listen [::]:1631', public)
        self.assertIn('Browsing Off', public)
        self.assertIn('DefaultEncryption Never', public)
        self.assertNotIn('BrowseDNSSDSubTypes', public)
        self.assertIn('Allow 192.168.100.10/32', public)
        self.assertIn('Allow [fe80::10]/128', public)
        self.assertNotIn('192.168.100', admin)
        self.assertNotIn('fe80::', admin)
        self.assertIn('Require user @SYSTEM', admin)
        args = airsane_args('/run/scan-test', '/etc/sane-test', profile)
        self.assertIn('--mdns-announce=true', args)
        self.assertIn('--interface=eth0', args)
        self.assertIn('--announce-base-url=http://printpi.local:18090', args)
        self.assertEqual(airsane_access(profile).splitlines(), [
            'allow 127.0.0.1', 'allow ::1', 'allow 192.168.100.30/32',
            'allow 192.168.100.10/32', 'allow fe80::10/128', 'deny 0.0.0.0/0', 'deny ::/0',
        ])

    def test_avahi_airprint_sync_tracks_profile_and_remove_flag(self):
        profile = parse_profile(PROFILE)
        uuid_value = '96338264-f74b-300c-47ba-eeee54e6dc22'
        with TemporaryDirectory() as root:
            base = Path(root)
            state = base / 'cups-state'
            (state / 'config').mkdir(parents=True)
            (state / 'config/printers.conf').write_text(
                f'<Printer M1136Independent>\nPrinterId 1\nUUID urn:uuid:{uuid_value}\n</Printer>\n',
                encoding='utf-8',
            )
            avahi = base / 'avahi'
            avahi.mkdir()
            sync_avahi(state, profile, avahi)
            rendered = (avahi / AVAHI_SERVICE).read_text(encoding='ascii')
            self.assertIn('<port>1631</port>', rendered)
            self.assertIn('adminurl=http://printpi.local:1631/printers/M1136Independent', rendered)
            self.assertIn(f'UUID={uuid_value}', rendered)
            self.assertNotIn('<txt-record>TLS=', rendered)
            self.assertNotIn('<txt-record>printer-type=', rendered)
            sync_avahi(state, None, avahi)
            self.assertFalse((avahi / AVAHI_SERVICE).exists())
            sync_avahi(state, profile, avahi)
            self.assertTrue((avahi / AVAHI_SERVICE).exists())
            sync_avahi(state, profile, avahi, remove=True)
            self.assertFalse((avahi / AVAHI_SERVICE).exists())
            with self.assertRaises(ValueError):
                avahi_service_xml(profile, 'not-a-uuid')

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
