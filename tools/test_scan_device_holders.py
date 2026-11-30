"""Model the scanner-only holder census with no device access."""

from contextlib import contextmanager
import os
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import print_first_page_issue as issuer
from tools import scan_capture_once as capture_once


USB = '/sys/bus/usb/devices/1-1.3'
CANONICAL = '/sys/devices/test/usb1/1-1/1-1.3'
INTERFACE = CANONICAL + '/1-1.3:1.'
USBLP = '/sys/bus/usb/drivers/usblp'
SCOPE = {'device': {'address': 6}}


def model_stat(mode, inode, *, rdev=0):
    return SimpleNamespace(st_mode=mode, st_dev=1, st_ino=inode, st_uid=0, st_gid=0,
                           st_rdev=rdev, st_size=0, st_nlink=1, st_mtime_ns=0, st_ctime_ns=0)


class Census:
    def __init__(self):
        self.bindings = {0: USBLP}
        self.interface_classes = [b'07', b'ff', b'ff']
        self.print_names = ['lp7']
        self.print_dev = b'180:7'
        self.print_inode = 200
        self.port_inode = 201
        self.print_class = INTERFACE + '0'
        self.fds = []
        self.on_fd_visit = lambda: None
        self.usb_rdev = os.makedev(189, 5)
        self.usb_ctime = 0

    def read(self, path, maximum):
        path = path.removeprefix(CANONICAL).removeprefix(USB)
        attrs = {'idVendor': b'03f0', 'idProduct': b'042a', 'serial': b'000000000QHDAGR6PR1a',
                 'devpath': b'1.3', 'busnum': b'1', 'devnum': b'6', 'dev': b'189:5',
                 'bConfigurationValue': b'1', 'bNumInterfaces': b'3', 'descriptors': b'pinned'}
        if path.startswith('/1-1.3:1.'):
            index = int(path.split('/')[1][-1])
            if path.endswith('/bInterfaceNumber'):
                return b'%02x' % index
            if path.endswith('/bInterfaceClass'):
                return self.interface_classes[index]
            if path.endswith('/usbmisc/lp7/dev'):
                return self.print_dev
        if path.startswith('/proc/self/net/'):
            return b'header\n'
        return attrs[path.lstrip('/')]

    def lstat(self, path):
        if path == '/dev/bus/usb/001/006':
            result = model_stat(stat.S_IFCHR, 300, rdev=self.usb_rdev)
            result.st_ctime_ns = self.usb_ctime
            return result
        if path.endswith('/driver') and int(path.rsplit('/', 2)[-2][-1]) in self.bindings:
            return model_stat(stat.S_IFLNK, 301)
        raise FileNotFoundError(path)

    def realpath(self, path, *, strict):
        if path.rstrip('/') == USB:
            return CANONICAL
        if path.startswith(USB + ':1.'):
            return INTERFACE + path[-1]
        if path.endswith('/driver'):
            return self.bindings[int(path.rsplit('/', 2)[-2][-1])]
        if path == '/sys/class/usbmisc/lp7':
            return self.print_class + '/usbmisc/lp7'
        raise AssertionError(path)

    def stat(self, path, *, dir_fd=None, follow_symlinks=True):
        if dir_fd == 42:
            self.on_fd_visit()
            return self.fds[int(path)]
        if path.endswith('/usbmisc/lp7'):
            return model_stat(stat.S_IFDIR, self.print_inode)
        if path == CANONICAL:
            return model_stat(stat.S_IFDIR, self.port_inode)
        if path.startswith(INTERFACE):
            return model_stat(stat.S_IFDIR, 100 + int(path[-1]))
        raise AssertionError(path)

    @contextmanager
    def scandir(self, path):
        if path == '/proc' or path == '/proc/7/task':
            names = ['7']
        elif path == 42:
            names = map(str, range(len(self.fds)))
        elif path == INTERFACE + '0/usbmisc':
            names = self.print_names
        else:
            raise AssertionError(path)
        yield iter(SimpleNamespace(name=name) for name in names)

    def census(self, **options):
        new_os = SimpleNamespace(
            path=SimpleNamespace(realpath=self.realpath,
                                 lexists=lambda path: int(path.rsplit('/', 2)[-2][-1]) in self.bindings),
            O_RDONLY=os.O_RDONLY, O_DIRECTORY=os.O_DIRECTORY, O_NOFOLLOW=os.O_NOFOLLOW,
            O_CLOEXEC=os.O_CLOEXEC, makedev=os.makedev, scandir=self.scandir,
            lstat=self.lstat, stat=self.stat, open=lambda path, flags: 42, close=lambda fd: None,
        )
        pinned = 'e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20'
        with patch.object(issuer, 'os', new_os), patch.object(issuer, 'read_file', self.read), \
             patch.object(issuer, 'sha', return_value=bytes.fromhex(pinned)):
            return issuer.device_holders(SCOPE, **options)


class ScannerHolderPolicy(unittest.TestCase):
    def test_print_and_management_default_still_reject_all_bindings(self):
        target = Census()
        with self.assertRaisesRegex(issuer.IssueFault, 'interface remains bound'):
            target.census()
        target.bindings.clear()
        self.assertEqual(
            target.census(),
            {'processes': 1, 'tasks': 1, 'fd_metadata_visits': 0, 'node_identity': (1, 300, target.usb_rdev, 0)},
        )

    def test_native_scan_allows_only_registered_print_binding(self):
        report = Census().census(scanner=True)
        interfaces, node = report['scan_interface_identity']
        self.assertEqual(interfaces, ((1, 100), (1, 101), (1, 102)))
        self.assertEqual(node[0], os.makedev(180, 7))
        for bindings in ({0: '/other/usblp'}, {1: USBLP}, {2: USBLP}):
            target = Census()
            target.bindings = bindings
            with self.subTest(bindings=bindings), self.assertRaisesRegex(issuer.IssueFault, 'interface remains bound'):
                target.census(scanner=True)
        target = Census()
        target.interface_classes[2] = b'07'
        with self.assertRaisesRegex(issuer.IssueFault, 'interface metadata'):
            target.census(scanner=True)
        target = Census()
        target.bindings.clear()
        self.assertIsNone(target.census(scanner=True)['scan_interface_identity'][1])

    def test_spoofed_or_ambiguous_print_registration_fails(self):
        for field, value in (('print_dev', b'180:8'), ('print_dev', b'181:7'),
                             ('print_class', INTERFACE + '1'), ('print_names', ['lp7', 'lp8'])):
            target = Census()
            setattr(target, field, value)
            with self.subTest(field=field, value=value), self.assertRaisesRegex(issuer.IssueFault, 'fixed usblp'):
                target.census(scanner=True)

    def test_usbfs_and_target_print_character_aliases_are_holders(self):
        for major, minor in ((189, 5), (180, 7)):
            target = Census()
            target.fds = [model_stat(stat.S_IFCHR, 999, rdev=os.makedev(major, minor))]
            with self.subTest(major=major, minor=minor), self.assertRaisesRegex(issuer.IssueFault, 'USB holder remains'):
                target.census(scanner=True)
        target = Census()
        target.fds = [model_stat(stat.S_IFCHR, 999, rdev=os.makedev(180, 8))]
        self.assertEqual(target.census(scanner=True)['fd_metadata_visits'], 1)

    def test_print_node_replacement_during_census_fails(self):
        target = Census()
        target.fds = [model_stat(stat.S_IFREG, 999)]
        target.on_fd_visit = lambda: setattr(target, 'print_inode', 201)
        with self.assertRaisesRegex(issuer.IssueFault, 'changed during holder census'):
            target.census(scanner=True)

    def test_usbfs_ctime_is_local_to_each_no_traffic_census(self):
        target = Census()
        before = target.census(scanner=True)
        target.usb_ctime = 1
        after = target.census(scanner=True)
        self.assertNotEqual(before['node_identity'], after['node_identity'])
        self.assertTrue(issuer.same_scan_connection(before, after))
        target.fds = [model_stat(stat.S_IFREG, 999)]
        target.on_fd_visit = lambda: setattr(target, 'usb_ctime', 2)
        with self.assertRaisesRegex(issuer.IssueFault, 'changed during holder census'):
            target.census(scanner=True)

    def test_operation_still_requires_same_node_port_and_interface(self):
        target = Census()
        before = target.census(scanner=True)
        for field in ('port_inode', 'print_inode'):
            with self.subTest(field=field), patch.object(target,field,222):
                self.assertFalse(issuer.same_scan_connection(before,target.census(scanner=True)))
        for index in range(3):
            with self.subTest(node_field=index):
                changed = list(before['node_identity'])
                changed[index] += 1
                self.assertFalse(issuer.same_scan_connection(before,dict(before,node_identity=tuple(changed))))


class BeforeStartQualification(unittest.TestCase):
    def test_1200_receipt_is_exact_before_traffic_and_port_bound_after_it(self):
        package = capture_once.package
        address = 6
        node = (6, 140, 48387, 1000)
        after_io = (6, 140, 48387, 2000)
        boot = 'b' * 32
        library = 'c' * 64
        capture = {'template_sha256': 'd' * 64, 'settings_sha256': 'e' * 64}
        receipt = package.qualification(boot,address,node,library,capture)
        metadata = model_stat(stat.S_IFREG | 0o400,19)
        metadata.st_size = len(receipt)
        receipt_os = SimpleNamespace(fstat=lambda fd: metadata, pread=lambda *args: receipt)
        port = model_stat(stat.S_IFDIR, 17661)
        with patch.object(capture_once,'require_scanner_identity') as physical, \
             patch.object(capture_once,'os',SimpleNamespace(stat=lambda path: port)), \
             patch.object(package,'os',receipt_os), \
             patch.object(package,'kernel_boot_id',return_value=boot) as live_boot, \
             patch.object(package,'usb_node_identity',return_value=after_io) as usb:
            blocked = capture_once.qualified_start(3,address,library,capture)
            with self.assertRaisesRegex(ValueError,'this boot, USB node and exact settings'):
                blocked()

            usb.return_value = node
            authorize = capture_once.qualified_start(3,address,library,capture)
            authorize()
            usb.return_value = after_io
            authorize()
            physical.assert_called_with(address)

            usb.return_value = (6, 141, 48387, 2000)
            with self.assertRaisesRegex(ValueError,'Qualified USB connection changed'):
                authorize()
            usb.return_value = after_io
            port.st_ino += 1
            with self.assertRaisesRegex(ValueError,'Qualified USB connection changed'):
                authorize()
            port.st_ino -= 1
            live_boot.return_value = 'f' * 32
            with self.assertRaisesRegex(ValueError,'this boot, USB node and exact settings'):
                authorize()
            live_boot.return_value = boot
            receipt = package.qualification(boot,address,after_io,library,capture)
            with self.assertRaisesRegex(ValueError,'this boot, USB node and exact settings'):
                authorize()


if __name__ == '__main__':
    unittest.main()
