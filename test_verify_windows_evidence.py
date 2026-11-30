from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from tools.verify_print_spooler_gdi import unwrap_monitor
from tools.verify_windows_evidence import (TWAIN_IMAGE_PASS, TWAIN_PASS, verify_print_binding, verify_print_monitor,
                                           verify_print_processor, verify_print_processor_caps,
                                           verify_twain, verify_wia_com_abi, verify_wia_image, verify_wia_raw_image, verify_wia_usbscan,
                                           wia_baseline_restored)


class PrintBindingTests(unittest.TestCase):
    def test_queue_capabilities_require_both_datatypes_and_observations(self):
        expected = {
            name: {'short_needed': 36, 'level1_hex': '010000000100000000000000' + count,
                   'level2_hex': '020000000100000000000000' + count + '00' * 20}
            for name, count in (('raw', '01000000'), ('imf', 'ff7f0000'))
        }
        receipt = {'processor_caps_before': deepcopy(expected), 'processor_caps_after': deepcopy(expected)}
        self.assertEqual(verify_print_processor_caps(receipt), expected)
        for phase in receipt:
            with self.subTest(missing=phase), self.assertRaises(ValueError):
                verify_print_processor_caps({key: value for key, value in receipt.items() if key != phase})
        for field, value in (('short_needed', 16), ('short_needed', 36.0),
                             ('level1_hex', expected['raw']['level1_hex']),
                             ('level2_hex', expected['imf']['level2_hex'][:-2] + '01')):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                changed = deepcopy(receipt)
                changed['processor_caps_after']['imf'][field] = value
                verify_print_processor_caps(changed)

    def test_processor_digest_and_registration_match_the_native_package(self):
        manifest = {'files': {'x86/m1136_print_processor.dll': {'sha256': '11' * 32},
                              'amd64/m1136_print_processor.dll': {'sha256': '22' * 32}}}
        for arch, digest in (('x86', '11' * 32), ('x64', '22' * 32)):
            receipt = dict(processor_architecture=arch, processor_sha256=digest,
                           processor_before_install=False, processor_after_rollback=False)
            with self.subTest(arch=arch):
                self.assertEqual(verify_print_processor(receipt, manifest)['sha256'], digest)
                for change in (dict(processor_after_rollback=True), dict(processor_before_install=0),
                               dict(processor_architecture='ARM64'), dict(processor_sha256='33' * 32)):
                    with self.assertRaises(ValueError):
                        verify_print_processor(receipt | change, manifest)

    def test_requires_both_observations_signed_catalog_and_operation_logs(self):
        catalog = 'ab' * 32
        binding = dict(queue='M1136 GDI Validation', driver='M1136 Independent Print',
                       port=r'C:\M1136-GDI-Lab\collated.zjs', processor='M1136Imf', datatype='IMF',
                       local=True, shared=False, keep_printed_jobs=True, published_inf='oem34.inf',
                       catalog_sha256=catalog)
        acceptance = dict(queue=binding['queue'], port=binding['port'], published_inf='OEM34.INF',
                          binding_before=binding, binding_after=binding.copy())
        signing = dict(catalog_sha256=catalog.upper())
        logs = {'print-pnp-add.log', 'print-pnp-delete.log'}
        self.assertEqual(verify_print_binding(acceptance, signing, logs), binding)
        with self.assertRaises(ValueError):
            verify_print_binding(acceptance, signing, {'print-pnp-add.log'})
        for change in (None, dict(binding, catalog_sha256='cd' * 32), dict(binding, processor='winprint'),
                       dict(binding, datatype='RAW'), dict(binding, local=1), dict(binding, shared=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_print_binding(acceptance | dict(binding_after=change), signing, logs)
        monitor = 'M1136 Independent Language Monitor'
        binding = dict(binding, language_monitor=monitor, bidi_enabled=False)
        acceptance.update(binding_before=binding, binding_after=binding.copy())
        self.assertEqual(verify_print_binding(acceptance, signing, logs, monitor), binding)
        for change in (dict(language_monitor='Other Monitor'), dict(bidi_enabled=True), dict(bidi_enabled=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_print_binding(acceptance | dict(binding_after=binding | change), signing, logs, monitor)
        enabled = binding | {'bidi_enabled': True}
        both_enabled = acceptance | dict(binding_before=enabled, binding_after=enabled)
        self.assertEqual(verify_print_binding(both_enabled, signing, logs, monitor, bidi=True), enabled)
        for changed in (acceptance, both_enabled | dict(binding_after=enabled | {'bidi_enabled': 1})):
            with self.assertRaises(ValueError):
                verify_print_binding(changed, signing, logs, monitor, bidi=True)

    def test_requires_complete_monitor_envelope_and_keeps_binary_intact(self):
        uel = b'\x1b%-12345X'
        startup = (uel + b'\n@PJL JOB\n@PJL SET DENSITY=-8\n@PJL SET JAMRECOVERY=ON\n'
                   b'@PJL SET JOBATTR="JobAttr4=20261129083000"\n')
        end = (uel + b'\n@PJL EOJ\n' + uel + uel +
               b'\n@PJL SET LANG=ENGLISH\n@PJL ECHO SYNCEND41A7\n' + uel)
        document = b'\x1bEJZJZ\x00' + end + b'\xff'
        capture = startup + document + end
        self.assertEqual(unwrap_monitor(capture), document)
        for bad in (document, startup + document, capture + b'\n', capture[:-1],
                    startup.replace(b'-8', b'-9') + document + end,
                    startup + document + end.replace(b'SYNCEND41A7', b'SYNCEND041A7')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                unwrap_monitor(bad)

    def test_monitor_and_status_digests_require_native_files_and_rollback(self):
        manifest = dict(language_monitor='M1136 Independent Language Monitor', files={
            f'{arch}/{name}': {'sha256': digest * 32}
            for arch, dll, status in (('x86', '11', '22'), ('amd64', '33', '44'))
            for name, digest in (('m1136_print_monitor.dll', dll), ('m1136-status.exe', status))
        })
        for architecture, dll, status in (('x86', '11', '22'), ('x64', '33', '44')):
            receipt = dict(monitor_sha256=dll * 32, status_sha256=status * 32,
                           monitor_before_install=False, monitor_after_rollback=False,
                           monitor_files_after_rollback=False)
            processor = dict(architecture=architecture)
            with self.subTest(architecture=architecture):
                self.assertEqual(verify_print_monitor(receipt, manifest, processor)['architecture'], architecture)
                for change in (dict(monitor_before_install=0), dict(monitor_after_rollback=True),
                               dict(monitor_files_after_rollback=True), dict(status_sha256='88' * 32),
                               dict(monitor_sha256='99' * 32)):
                    with self.assertRaises(ValueError):
                        verify_print_monitor(receipt | change, manifest, processor)


class WiaComEvidenceTests(unittest.TestCase):
    def test_checks_probe_artifacts_result_and_cleanup(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            wia = root / 'wia'
            dll = 'x64/m1136_wia2_com_partial.dll'
            artifacts = {'driver_sha256': wia / 'driver' / dll,
                         'probe_sha256': wia / 'com-probe/x64/test-wia-com.exe'}
            hashes = {}
            for key, path in artifacts.items():
                path.parent.mkdir(parents=True)
                path.write_bytes(key.encode())
                hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
            driver = json.dumps({'files': {dll: {'sha256': hashes['driver_sha256']}}}).encode()
            (wia / 'driver-manifest.json').write_bytes(driver)
            manifest = json.dumps(dict(schema='m1136-wia-com-probe-v1', probes={'x64': hashes},
                                       source_manifest_sha256=hashlib.sha256(driver).hexdigest())).encode()
            manifest_path = wia / 'com-probe/probe-manifest.json'
            manifest_path.write_bytes(manifest)
            (root / 'wia-com.log').write_bytes(b'{"result":"passed","profile":"partial-wia-com-abi"}\r\n')
            receipt_path = root / 'wia-com-abi.json'
            receipt = dict(result='wia-com-abi-verified', architecture='x64', exit_code=0, cleanup_complete=True,
                           manifest_sha256=hashlib.sha256(manifest).hexdigest(), **hashes)
            export = {'files': [{'name': name} for name in ('wia-com-abi.json', 'wia-com.log')]}
            receipt_path.write_text(json.dumps(receipt))
            self.assertEqual(verify_wia_com_abi(root, export, manifest_path)['architecture'], 'x64')
            for change in (dict(cleanup_complete=False), dict(exit_code=False), dict(probe_sha256='00' * 32)):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    receipt_path.write_text(json.dumps(receipt | change))
                    verify_wia_com_abi(root, export, manifest_path)
            receipt_path.write_text(json.dumps(receipt))
            artifacts['driver_sha256'].write_bytes(b'different driver')
            with self.assertRaisesRegex(ValueError, 'binaries differ'):
                verify_wia_com_abi(root, export, manifest_path)


class WiaBaselineTests(unittest.TestCase):
    def test_verifies_unbound_scan_interface_and_rejects_ambiguous_receipts(self):
        receipt = dict(previous_inf='', restored_inf='', previous_status='Error', restored_status='Error',
                       previous_problem=28, restored_problem=28)
        self.assertTrue(wia_baseline_restored(receipt))
        for changes in (
            {'restored_inf': 'oem77.inf'}, {'restored_status': 'Unknown'}, {'restored_problem': 22},
            {'previous_problem': None, 'restored_problem': None},
            {'previous_problem': '28', 'restored_problem': '28'},
            {'previous_status': 'OK', 'restored_status': 'OK'},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(wia_baseline_restored(receipt | changes))
        del receipt['restored_problem']
        self.assertFalse(wia_baseline_restored(receipt))

    def test_keeps_installed_baseline_receipts_readable(self):
        legacy = dict(previous_inf='oem13.inf', restored_inf='OEM13.INF')
        self.assertTrue(wia_baseline_restored(legacy))
        self.assertTrue(wia_baseline_restored(legacy | dict(previous_status='OK', restored_status='OK',
                                                          previous_problem=0, restored_problem=0)))
        self.assertFalse(wia_baseline_restored(dict(previous_inf='', restored_inf='')))

    def test_usbscan_proof_matches_candidate_and_restored_device(self):
        instance = r'USB\VID_03F0&PID_042A&MI_02\MODEL-A'
        parent = r'USB\VID_03F0&PID_042A\MODEL-A'
        binding = dict(instance_id=instance, parent_id=parent, status='OK', problem=0,
                       service='usbscan', published_inf='oem77.inf')
        receipt = dict(instance_id=instance.lower(), published_inf='OEM77.INF',
                       previous_parent=parent, restored_parent=parent,
                       previous_service='vendorscan', restored_service='vendorscan',
                       previous_status='OK', restored_status='OK', previous_problem=0, restored_problem=0,
                       usbscan=dict(before=binding, after=binding.copy()))
        self.assertEqual(verify_wia_usbscan(receipt), binding)
        self.assertEqual(verify_wia_usbscan(receipt | dict(previous_service='', restored_service='')), binding)
        for changes in (dict(usbscan=None), dict(previous_parent=parent + 'B'),
                        dict(restored_parent=parent + 'B'), dict(restored_service='usbscan'),
                        dict(instance_id=instance + 'B'), dict(published_inf='oem13.inf')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                verify_wia_usbscan(receipt | changes)
        for changes in (dict(service='winusb'), dict(parent_id=parent + 'B'), dict(problem=False)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                verify_wia_usbscan(receipt | dict(usbscan=dict(before=binding, after=binding | changes)))
        del receipt['restored_problem']
        with self.assertRaises(ValueError):
            verify_wia_usbscan(receipt)


class WiaImageTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'wia-scan.bmp'
        self.probe = dict(x_dpi=75, y_dpi=75, depth=24, data_type=3, width=2, height=2)

    def bitmap(self, pixels):
        raw = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
        raw += struct.pack('<IiiHHIIiiII', 40, 2, 2, 1, 24, 0, len(pixels), 2953, 2953, 0, 0) + pixels
        self.path.write_bytes(raw)
        self.probe['image'] = dict(format='BMP', bytes=len(raw), width=2, height=2,
                                   sha256=hashlib.sha256(raw).hexdigest())

    def test_verifies_complete_bitmap_and_ignores_row_padding(self):
        self.bitmap(b'\x00\x00\x00\xff\xff\xff\x00\x00' * 2)
        self.assertEqual(verify_wia_image(self.path, self.probe)['bits_per_pixel'], 24)
        self.probe['width'] = 3
        with self.assertRaisesRegex(ValueError, 'bitmap geometry'):
            verify_wia_image(self.path, self.probe)

    def test_verifies_asymmetric_density_against_header_and_application(self):
        width, height = 75, 150
        scanline = bytes(range(225)) + bytes(3)
        for ydpi, yppm in ((150, 5906), (150, 2953), (75, 5906)):
            with self.subTest(ydpi=ydpi, yppm=yppm):
                pixels = scanline * height
                raw = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
                raw += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(pixels), 2953, yppm, 0, 0) + pixels
                self.path.write_bytes(raw)
                self.probe.update(capture_profile='one-inch-75x150', width=width, height=height, y_dpi=ydpi,
                                  image=dict(format='BMP', width=width, height=height, bytes=len(raw),
                                             sha256=hashlib.sha256(raw).hexdigest()))
                if ydpi == 150 and yppm == 5906:
                    self.assertEqual(verify_wia_image(self.path, self.probe)['pixels_per_meter'], (2953, 5906))
                else:
                    with self.assertRaisesRegex(ValueError, 'WIA bitmap'):
                        verify_wia_image(self.path, self.probe)

    def test_rejects_truncated_bitmap_even_if_receipt_hash_matches(self):
        self.bitmap(b'\x00' * 15)
        with self.assertRaisesRegex(ValueError, 'complete pixel array'):
            verify_wia_image(self.path, self.probe)

    def test_rejects_uniform_pixels_and_wrong_digest(self):
        self.bitmap((b'\x00\x50\xff' * 2 + b'\x00\xff') * 2)
        with self.assertRaisesRegex(ValueError, 'no spatial pixel variation'):
            verify_wia_image(self.path, self.probe)
        self.probe['image']['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'does not match the transfer receipt'):
            verify_wia_image(self.path, self.probe)


class WiaRawTests(unittest.TestCase):
    def test_single_channel_raw_validates_samples_unused_bits_and_declared_depth(self):
        for depth, stride, samples in ((1, 12, b'\x80' + bytes(9)), (8, 76, bytes(range(75)))):
            with self.subTest(depth=depth), TemporaryDirectory() as folder:
                path = Path(folder) / 'wia-scan.raw'
                header = struct.pack('<20I', 0x57415257, 0x10000, 80, 75, 75, 75, 75, stride,
                                     depth, 1, 2, depth, 0, 0, 0, 1, 80, stride * 75, 0, 0)
                page = header + samples.ljust(stride, b'\0') * 75
                probe = dict(capture_profile=f'one-inch-raw-gray-{depth}', x_dpi=75, y_dpi=75,
                             width=75, height=75, depth=depth, data_type=2,
                             raw_negotiation=dict(format_order=['BMP', 'RAW'], raw_default_type=6,
                                                  raw_selected_type=2, raw_channel_bits=[depth], raw_row_bytes=stride,
                                                  raw_item_size=0, raw_extension='', bmp_restored=True))
                for data, rejection in ((page, None), (page[:-1] + b'\1', 'row padding'),
                                        (header + bytes(stride * 75), 'no spatial'),
                                        (page[:32] + b'\x18' + page[33:], 'RAW header')):
                    path.write_bytes(data)
                    probe['image'] = dict(format='RAW', width=75, height=75, bytes=len(data),
                                          sha256=hashlib.sha256(data).hexdigest())
                    if rejection is None:
                        self.assertEqual(verify_wia_raw_image(path, probe)['bits_per_pixel'], depth)
                        with self.assertRaisesRegex(ValueError, 'transfer receipt'):
                            verify_wia_raw_image(path, probe | dict(capture_profile='one-inch-raw-bgr'))
                    else:
                        with self.assertRaisesRegex(ValueError, rejection):
                            verify_wia_raw_image(path, probe)
                if depth == 1:
                    data = page[:89] + b'\x01' + page[90:]
                    path.write_bytes(data)
                    probe['image']['sha256'] = hashlib.sha256(data).hexdigest()
                    with self.assertRaisesRegex(ValueError, 'row padding'):
                        verify_wia_raw_image(path, probe)

    def test_filter_tone_requires_pixels_and_buffered_callbacks(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'wia-scan.raw'
            header = struct.pack('<20I', 0x57415257, 0x10000, 80, 75, 75, 75, 75, 228, 24, 3, 7,
                                 0x80808, 0, 0, 0, 1, 80, 17100, 0, 0)
            page = header + (bytes([127]) * 225 + bytes(3)) * 75
            tone = dict(brightness=0, contrast=-1000, contrast_restored=True, encoding_statuses=75,
                        max_encoding_bytes=0, end_of_streams=1, end_of_stream_bytes=len(page))
            probe = dict(capture_profile='one-inch-raw-bgr-filter-tone', x_dpi=75, y_dpi=75, width=75, height=75,
                         depth=24, data_type=7, raw_negotiation=dict(format_order=['BMP', 'RAW'],
                         raw_default_type=6, raw_selected_type=7, raw_channel_bits=[8, 8, 8],
                         raw_row_bytes=228, raw_item_size=0, raw_extension='', bmp_restored=True))
            for data, changes, error in (
                (page, {}, None), (page[:80] + b'\1' + page[81:], {}, 'tone range'),
                (page, {'max_encoding_bytes': 308}, 'transfer counts'),
                (page, {'end_of_stream_bytes': 0}, 'transfer counts'),
                (page, {'encoding_statuses': 0}, 'transfer counts'),
                (page, {'contrast_restored': False}, 'transfer counts'),
            ):
                with self.subTest(changes=changes, error=error):
                    path.write_bytes(data)
                    probe['filter_tone'] = tone | changes
                    probe['image'] = dict(format='RAW', width=75, height=75, bytes=len(data),
                                          sha256=hashlib.sha256(data).hexdigest())
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            verify_wia_raw_image(path, probe)
                    else:
                        self.assertEqual(verify_wia_raw_image(path, probe)['filter_tone']['sample_range'], (127, 127))

    def test_verifies_stream_and_receipt_independently(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'wia-scan.raw'
            header = struct.pack('<20I', 0x57415257, 0x10000, 80, 75, 75, 75, 75, 228, 24, 3, 7,
                                 0x80808, 0, 0, 0, 1, 80, 17100, 0, 0)
            page = header + (bytes(range(225)) + bytes(3)) * 75
            probe = dict(capture_profile='one-inch-raw-bgr', x_dpi=75, y_dpi=75, width=75, height=75,
                         depth=24, data_type=7, raw_negotiation=dict(format_order=['BMP', 'RAW'],
                         raw_default_type=6, raw_selected_type=7, raw_channel_bits=[8, 8, 8],
                         raw_row_bytes=228, raw_item_size=0, raw_extension='', bmp_restored=True))
            for data, rejection in (
                (page, None), (page[:-1], 'does not match'), (page[:-1] + b'\1', 'row padding'),
                (page[:40] + b'\6' + page[41:], 'RAW header'), (header + bytes(17100), 'no spatial'),
            ):
                with self.subTest(rejection=rejection):
                    path.write_bytes(data)
                    probe['image'] = dict(format='RAW', width=75, height=75, bytes=len(data),
                                          sha256=hashlib.sha256(data).hexdigest())
                    if rejection is None:
                        self.assertEqual(verify_wia_raw_image(path, probe)['row_bytes'], 228)
                    else:
                        with self.assertRaisesRegex(ValueError, rejection):
                            verify_wia_raw_image(path, probe)
            path.write_bytes(page)
            probe['image'].update(bytes=len(page), sha256=hashlib.sha256(page).hexdigest())
            probe['capture_profile'] = 'one-inch-raw-bgr-cancel-recovery'
            recovery = dict(cancel_hresult=1, cancel_percent=1, cancelled_bytes=0, cancelled_end_transfers=1,
                            retry_encoding_statuses=75, retry_max_encoding_bytes=0, retry_end_streams=1,
                            retry_end_stream_bytes=len(page), retry_end_transfers=1)
            probe['cancel_recovery'] = recovery
            self.assertEqual(verify_wia_raw_image(path, probe)['cancel_recovery'], recovery)
            for change in (dict(cancel_hresult=0), dict(cancel_percent=100), dict(cancelled_bytes=1),
                           dict(cancelled_end_transfers=0), dict(retry_end_stream_bytes=80),
                           dict(retry_end_transfers=True), dict(retry_encoding_statuses=0)):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'cancelled transfer'):
                    verify_wia_raw_image(path, probe | dict(cancel_recovery=recovery | change))
            del probe['cancel_recovery']
            probe['capture_profile'] = 'one-inch-raw-bgr-skip-recovery'
            skipped = dict(skip_hresult=0, skipped_stream_requests=1, skipped_reported_bytes=0,
                           skipped_encoding_statuses=0, skipped_end_transfers=1, retry_encoding_statuses=75,
                           retry_max_encoding_bytes=0, retry_end_streams=1, retry_end_stream_bytes=len(page),
                           retry_end_transfers=1)
            with self.assertRaisesRegex(ValueError, 'skipped item'):
                verify_wia_raw_image(path, probe)
            probe['skip_recovery'] = skipped
            self.assertEqual(verify_wia_raw_image(path, probe)['skip_recovery'], skipped)
            with self.assertRaisesRegex(ValueError, 'wrong capture profile'):
                verify_wia_raw_image(path, probe | dict(capture_profile='one-inch-raw-bgr'))
            for change in (dict(skip_hresult=1), dict(skipped_stream_requests=2), dict(skipped_reported_bytes=1),
                           dict(skipped_encoding_statuses=1), dict(skipped_end_transfers=0),
                           dict(retry_end_stream_bytes=80), dict(retry_end_transfers=True),
                           dict(retry_encoding_statuses=0)):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'skipped item'):
                    verify_wia_raw_image(path, probe | dict(skip_recovery=skipped | change))
            probe['raw_negotiation']['bmp_restored'] = False
            with self.assertRaisesRegex(ValueError, 'format negotiation'):
                verify_wia_raw_image(path, probe)


class TwainEvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.directory = root / 'export'
        self.directory.mkdir()
        self.manifest_path = root / 'PACKAGE.json'
        self.acceptance = {'result': 'twain-enumeration-and-close-verified',
                           'guest_architecture': 'x64', 'probes': []}
        files = {}
        self.export = {'files': [{'name': 'twain-acceptance.json'}]}
        for arch in ('x86', 'x64'):
            dsm = f'{arch} DSM test fixture'.encode()
            (root / arch).mkdir()
            (root / arch / 'TWAINDSM.dll').write_bytes(dsm)
            probe_hash = hashlib.sha256(f'{arch} probe'.encode()).hexdigest()
            source_hash = hashlib.sha256(f'{arch} source'.encode()).hexdigest()
            files[f'{arch}/m1136-twain-dsm-probe.exe'] = {'sha256': probe_hash}
            files[f'{arch}/m1136_twain_capture_partial.ds'] = {'sha256': source_hash}
            self.acceptance['probes'].append(dict(architecture=arch, exit_code=0, rollback_complete=True,
                                                  probe_sha256=probe_hash, source_sha256=source_hash,
                                                  dsm_sha256=hashlib.sha256(dsm).hexdigest()))
            log = f'twain-{arch}.log'
            (self.directory / log).write_bytes(TWAIN_PASS + b'\r\n')
            self.export['files'].append({'name': log})
        manifest = json.dumps({'schema': 'm1136-bound-twain-dsm-lab-v1', 'files': files}).encode()
        self.manifest_path.write_bytes(manifest)
        self.acceptance['package_manifest_sha256'] = hashlib.sha256(manifest).hexdigest()

    def verify(self, *, require_image=False):
        (self.directory / 'twain-acceptance.json').write_text(json.dumps(self.acceptance))
        return verify_twain(self.directory, self.export, self.manifest_path, require_image=require_image)

    def test_confirms_both_architectures_on_x64(self):
        self.assertEqual(self.verify(), {'guest_architecture': 'x64', 'architectures': ['x86', 'x64'],
                                         'rollback_complete': True, 'cap_xfercount': -1})

    def test_rejects_missing_x64_probe_or_log(self):
        x64 = self.acceptance['probes'].pop()
        with self.assertRaisesRegex(ValueError, 'Unexpected TWAIN probe architectures'):
            self.verify()
        self.acceptance['probes'].append(x64)
        self.export['files'].pop()
        with self.assertRaisesRegex(ValueError, 'TWAIN probe log inventory'):
            self.verify()

    def test_rejects_mismatched_executable_and_incomplete_removal(self):
        x64 = self.acceptance['probes'][1]
        for field, replacement in (('probe_sha256', '0' * 64), ('source_sha256', '0' * 64),
                                   ('dsm_sha256', '0' * 64), ('rollback_complete', False)):
            with self.subTest(field=field):
                original = x64[field]
                x64[field] = replacement
                with self.assertRaisesRegex(ValueError, 'TWAIN x64 evidence'):
                    self.verify()
                x64[field] = original
        (self.directory / 'twain-x64.log').write_text('FAIL MSG_CLOSEDSM\n')
        with self.assertRaisesRegex(ValueError, 'TWAIN x64 evidence'):
            self.verify()

    def test_only_native_architecture_may_attest_one_captured_bitmap(self):
        with self.assertRaisesRegex(ValueError, 'Expected one native TWAIN image receipt'):
            self.verify(require_image=True)
        pixels = b'\x00\x00\x00\xff\xff\xff\x00\x00' * 2
        raw = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
        raw += struct.pack('<IiiHHIIiiII', 40, 2, 2, 1, 24, 0, len(pixels), 5906, 5906, 0, 0) + pixels
        (self.directory / 'twain-scan.bmp').write_bytes(raw)
        self.export['files'].append({'name': 'twain-scan.bmp'})
        x86, x64 = self.acceptance['probes']
        x86['image'] = dict(format='BMP', bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError, 'Expected one native TWAIN image receipt'):
            self.verify(require_image=True)
        x64['image'] = x86.pop('image')
        (self.directory / 'twain-x64.log').write_bytes(TWAIN_IMAGE_PASS + b'\r\n')
        with self.assertRaisesRegex(ValueError, 'USBScan binding evidence must accompany'):
            self.verify(require_image=True)
        binding = dict(instance_id=r'USB\VID_03F0&PID_042A&MI_02\6&17&0&0002',
                       parent_id=r'USB\VID_03F0&PID_042A\SAMPLE',
                       status='OK', problem=0, service='usbscan', published_inf='oem12.inf')
        x64['usbscan'] = dict(before=binding, after=dict(binding))
        self.assertEqual(self.verify(require_image=True)['image']['width'], 2)
        self.assertEqual(self.verify(require_image=True)['usbscan'], binding)
        for field, changed in (('published_inf', 'oem13.inf'), ('problem', False), ('parent_id', 'USB\\ROOT_HUB')):
            with self.subTest(field=field):
                x64['usbscan']['after'] = dict(binding, **{field: changed})
                with self.assertRaisesRegex(ValueError, 'TWAIN USBScan binding changed'):
                    self.verify(require_image=True)
        x64['usbscan'] = dict(before=dict(binding, service='WinUSB'), after=dict(binding, service='WinUSB'))
        with self.assertRaisesRegex(ValueError, 'TWAIN USBScan binding changed'):
            self.verify(require_image=True)
