"""Device-free coverage of the RGB qualification through sealed-child capture."""
from contextlib import ExitStack, nullcontext
import hashlib
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from driver_reimplementation import scanner_linux
from driver_reimplementation.scanner_capture_profile import RGB_1200
from driver_reimplementation.scanner_capture_run import plan, run
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation.scanner_transport_simulation import ManualClock
from driver_reimplementation.scanner_transport import ReadResult
from driver_reimplementation.scanner_wire import ImageDataHeader
from test_scan_capture_verify import RecordedBackend
from test_scanner_capture import frame, stream
from tools import scan_capture_once as entry, scan_capture_package as package, scan_capture_verify as verifier


TEMPLATE = struct.pack('>25I', 24,6,6,600,1,1,1,1,0,0,8,0,0,0,0,2,0,0,1100,850,0,0,1500,850,1)
RECT = ScanRect(*RGB_1200.rect)
BOOT = 'b' * 32
LIBRARY = 'a' * 64
PACKAGE = 'c' * 64
CAPTURE_PACKAGE = 'd' * 64
MANIFEST = 'e' * 64
NODE = (1, 2, 3, 4)
PORT = (8, 9)


class RGBQualified(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.capture = plan(TEMPLATE, RECT, mode='RGB8', dpi=1200, profile=RGB_1200.capture)
        self.configured = dict(self.capture, profile=RGB_1200.configuration)
        self.receipt = dict(schema='m1136-rgb-1200-configured-v1', boot_id=BOOT, address=4, node_identity=list(NODE),
            library_sha256=LIBRARY, profile=RGB_1200.configuration, mode='RGB8', resolution_dpi=1200,
            rect=list(RGB_1200.rect), template_sha256=self.capture['template_sha256'],
            settings_sha256=RGB_1200.set_sha256, package_sha256=PACKAGE, manifest_sha256=MANIFEST)
        self.raw = package.encoded(self.receipt)
        self.pin = hashlib.sha256(self.raw).hexdigest()
        self.marker = package.rgb_consumption(self.pin, CAPTURE_PACKAGE, PORT)
        self.fds = {10: self.raw, 11: self.marker}
        self.owner = 0
        self.clock = ManualClock()

    def fake_files(self):
        def metadata(fd):
            return SimpleNamespace(st_mode=0o100400, st_uid=self.owner, st_gid=0, st_nlink=1,
                st_size=len(self.fds[fd]), st_dev=1, st_ino=fd, st_mtime_ns=0, st_ctime_ns=0)
        return patch.object(package, 'os', SimpleNamespace(fstat=metadata,
            pread=lambda fd, amount, offset: self.fds[fd][offset:offset+amount]))

    def test_receipt_requires_exact_root_metadata_pin_and_profile(self):
        with self.fake_files():
            require = package.require_rgb_qualification
            self.assertEqual(require(10, self.pin, BOOT, 4, (*NODE[:3], 99), LIBRARY, self.capture), self.receipt)
            for key, value in (
                ('schema', 'm1136-gray-1200-configured-v1'), ('boot_id', '2'*32), ('address', 5),
                ('library_sha256', 'f'*64), ('settings_sha256', '0'*64), ('profile', RGB_1200.capture),
                ('rect', [100, 100, 200, 201]), ('template_sha256', 'f'*64), ('node_identity', [1,2,8,4]),
            ):
                self.fds[10] = package.encoded(dict(self.receipt, **{key: value}))
                with self.subTest(key=key), self.assertRaises(ValueError):
                    require(10, hashlib.sha256(self.fds[10]).hexdigest(), BOOT, 4, NODE, LIBRARY, self.capture)
            self.fds[10] = self.raw
            with self.assertRaisesRegex(ValueError, 'receipt pin'):
                require(10, 'f'*64, BOOT, 4, NODE, LIBRARY, self.capture)
            self.owner = 1000
            with self.assertRaisesRegex(ValueError, 'root-owned'):
                require(10, self.pin, BOOT, 4, NODE, LIBRARY, self.capture)
        scope = dict(capture=self.capture, qualified_by='scan-config-package-20261130-123456-a12345')
        with self.assertRaisesRegex(ValueError, 'pinned receipt'):
            package.rgb_qualification_reference(scope)
        self.assertEqual(package.rgb_qualification_reference(dict(scope, rgb_qualification_sha256=self.pin)),
                         (scope['qualified_by'], self.pin))

    def test_root_proof_replays_exact_no_start_settings_and_physical_port(self):
        proof = dict(classification='known-settings-acknowledged-released-without-start',
            manifest_sha256=MANIFEST, set_acknowledged=True, start_sent=False, protocol_released=True)
        census = dict(scan_port_identity=list(PORT), node_identity=list(NODE), scan_interface_identity=[])
        result = dict(plan=self.configured, manifest_sha256=MANIFEST, configuration_only=True, configuration_complete=True,
            scan_may_have_started=False, guarded_segment_counts=[1,4], protocol_ownership='none',
            native_pending=False, local_closed=True, query_local_closed=True)
        stdout = package.encoded(result)
        events = [
            dict(event='window-begin', package_sha256=PACKAGE, configuration_only=True),
            dict(event='paused-census', **census),
            dict(event='child-wait-return', returncode=130, stdout_bytes=len(stdout), stderr_bytes=0),
            dict(event='known-child-cleanup', **proof),
            dict(event='cleanup-census', **census),
            dict(event='window-finished', verification=proof),
        ]
        def evidence(_, name, maximum, mode, *, owner):
            self.assertEqual((mode,owner), (0o600, 0))
            if name=='events.jsonl':
                return b''.join(package.encoded(dict(row, sequence=index)) for index,row in enumerate(events))
            return stdout if name=='child.stdout' else b''
        with patch.object(package, 'read', side_effect=evidence):
            self.assertEqual(package.rgb_port_from_proof(1,self.receipt,self.capture),PORT)
            events[4]['scan_port_identity'] = [8, 11]
            with self.assertRaisesRegex(ValueError, 'physical port'):
                package.rgb_port_from_proof(1,self.receipt,self.capture)
            events[4]['scan_port_identity'] = list(PORT)
            events[3]['start_sent'] = True
            with self.assertRaisesRegex(ValueError, 'SET/RELEASE/no-START'):
                package.rgb_port_from_proof(1,self.receipt,self.capture)

    def test_consumption_is_exclusive_and_read_only(self):
        directory = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, directory)
        marker = package.consume_rgb_qualification(directory,self.pin,CAPTURE_PACKAGE,PORT)
        self.addCleanup(os.close, marker)
        self.assertEqual(os.pread(marker,2048,0), self.marker)
        with self.assertRaises(OSError):
            os.write(marker,b'changed')
        with self.assertRaises(FileExistsError):
            package.consume_rgb_qualification(directory,self.pin,'7'*64,PORT)
        with self.fake_files():
            package.require_rgb_consumption(11,self.pin,CAPTURE_PACKAGE,PORT)
            for digest,port in (('7'*64,PORT),(CAPTURE_PACKAGE,(8,12))):
                with self.assertRaisesRegex(ValueError, 'consumption and physical port'):
                    package.require_rgb_consumption(11,self.pin,digest,port)

    def perform(self, events, *, change_at_set=False, first_image_delay=None, prior_delay=0):
        library = self.directory / 'library.so'
        library.touch()
        lease = Mock()
        backend = RecordedBackend(self.clock, incoming=b''.join(event.to_wire() for event in events))
        if first_image_delay is not None:
            positions=[]
            position=0
            for event in events[:6]:
                positions.append(position)
                position+=len(event.to_wire())
            read=backend.read
            def timed_read(handle,amount,timeout):
                if backend.offset in positions:
                    self.clock.value+=prior_delay
                if backend.offset==position:
                    if first_image_delay>=timeout:
                        self.clock.value+=timeout
                        backend.events.append(('read',amount,timeout))
                        return ReadResult(b'',error='modeled native timeout')
                    self.clock.value+=first_image_delay
                return read(handle,amount,timeout)
            backend.read=timed_read
        if change_at_set:
            write = backend.write
            def change(handle,data,deadline):
                result = write(handle,data,deadline)
                if len(data)==100:
                    self.fds[10] = package.encoded(dict(self.receipt, boot_id='f'*32))
                return result
            backend.write=change
        query = RecordedBackend(self.clock, incoming=frame(6,TEMPLATE).to_wire())
        real_stat=os.stat
        def stat_file(path,*args,**kwargs):
            if path=='/sys/bus/usb/devices/1-1.3':
                return SimpleNamespace(st_uid=0,st_mode=0o40755,st_dev=PORT[0],st_ino=PORT[1])
            return real_stat(path,*args,**kwargs)
        with ExitStack() as scope:
            for manager in (
                self.fake_files(),
                patch.object(package,'kernel_boot_id',return_value=BOOT),
                patch.object(package,'usb_node_identity',side_effect=(NODE,(*NODE[:3],5))),
                patch.object(entry.os,'stat',side_effect=stat_file),
                patch.object(entry,'require_paused'),
                patch.object(entry,'require_scanner_identity'),
                patch.object(entry,'usb_lease',return_value=nullcontext(lease)),
                patch.object(entry,'run',side_effect=lambda *args,**kwargs:run(*args,clock=self.clock,**kwargs)),
                patch.object(entry.resource,'setrlimit'),
                patch.object(entry.os,'umask'),
                patch.object(scanner_linux,'Library'),
            ):
                scope.enter_context(manager)
            native=scope.enter_context(patch.object(scanner_linux,'LinuxBackend',side_effect=(query,backend)))
            output=self.directory/'capture'
            result=entry.execute_capture(output,TEMPLATE,RECT,4,library,LIBRARY,self.directory/'lease',
                mode='RGB8',dpi=1200,profile=RGB_1200.capture,qualification_fd=10,rgb_consumption_fd=11,
                rgb_qualification_pin=self.pin,rgb_capture_package_pin=CAPTURE_PACKAGE)
        self.assertEqual([invocation.kwargs for invocation in native.call_args_list],
            [dict(byte_budget=128*1024,call_budget=256),
             dict(byte_budget=16*1024*1024,call_budget=2048,first_image_ms=90_000)])
        calls=[call.begin('scan-query'),call.begin('scan')]
        if result['protocol_ownership']=='none':
            calls.append(call.settle())
        self.assertEqual(lease.method_calls,calls)
        self.read_timeouts=[event[2] for event in backend.events if event[0]=='read']
        return output,result,[event[1] for event in backend.events if event[0]=='write']

    def test_sealed_child_rgb_full_ppm_and_confirmed_release(self):
        settings=bytearray(TEMPLATE)
        for offset,word in {0x0c:1200,0x3c:10,0x40:100,0x44:100,0x48:200,0x4c:200,0x60:1}.items():
            struct.pack_into('>I',settings,offset,word)
        events=stream(())
        events[3]=frame(9,bytes(settings))
        red=(bytes(range(250))*4+bytes(range(200)))
        blue=bytes([91])*1200
        green=bytes([151])*1200
        raw=b''.join(color+bytes([1+index])*16 for index,color in enumerate((blue,red,green)))*1200
        header=ImageDataHeader((10,99,77,1,1200,1216)).to_wire()
        events[6:6]=[frame(5,header+raw[i:i+65009]) for i in range(0,len(raw),65009)]
        output,result,writes=self.perform(events,first_image_delay=45_000)
        self.assertEqual([struct.unpack_from('>I',write,4)[0] for write in writes if len(write)==32],[0,7,2,1])
        self.assertEqual(writes[2],bytes(settings))
        checked=verifier.verify(output,package.encoded(result),b'',0,self.capture,
                                expected_ids=(os.geteuid(),os.getegid()))
        self.assertEqual(checked['classification'],'known-scan-normal')
        pixels=b''.join(bytes((sample,151,91)) for sample in red)*1200
        self.assertEqual((output/'image.ppm').read_bytes(),b'P6\n1200 1200\n255\n'+pixels)
        self.assertEqual(self.read_timeouts[:7],[30_000]*7)
        self.assertEqual(self.read_timeouts[7:9],[90_000,45_000])
        self.assertTrue(all(timeout<=30_000 for timeout in self.read_timeouts[9:]))

    def stalled_first_image(self,first_image_delay,prior_delay,expected_timeout):
        events=stream(())[:6]
        settings=bytearray(TEMPLATE)
        for offset,word in {0x0c:1200,0x3c:10,0x40:100,0x44:100,0x48:200,0x4c:200,0x60:1}.items():
            struct.pack_into('>I',settings,offset,word)
        events[3]=frame(9,bytes(settings))
        output,result,writes=self.perform(events,first_image_delay=first_image_delay,prior_delay=prior_delay)
        self.assertEqual(self.read_timeouts[-1],expected_timeout)
        self.assertEqual([struct.unpack_from('>I',write,4)[0] for write in writes if len(write)==32],[0,7,2])
        self.assertFalse((output/'image.ppm').exists())
        self.assertTrue(result['local_closed'] and result['transport_first_image_wait'])
        self.assertEqual(result['transport_deadline_ms'],result['transport_fault_at_ms'])
        self.assertEqual(result['protocol_ownership'],'lock-acknowledged-release-unconfirmed')

    def test_ninety_second_first_image_timeout_preserves_ownership(self):
        self.stalled_first_image(90_000,0,90_000)

    def test_first_image_window_respects_existing_overall_deadline(self):
        self.stalled_first_image(90_000,20_000,60_000)

    def test_changed_receipt_after_set_blocks_start_and_releases(self):
        output,result,writes=self.perform([frame(0),frame(7),frame(1)],change_at_set=True)
        self.assertEqual([struct.unpack_from('>I',write,4)[0] for write in writes if len(write)==32], [0,7,1])
        self.assertFalse(result['scan_may_have_started'])
        self.assertFalse((output/'image.ppm').exists())
        checked=verifier.verify(output,package.encoded(result),b'',130,self.capture,
                                expected_ids=(os.geteuid(),os.getegid()))
        self.assertEqual(checked['classification'],'known-scan-cancelled')


if __name__=='__main__':
    unittest.main()
