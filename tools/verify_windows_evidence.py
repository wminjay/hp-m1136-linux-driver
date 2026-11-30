"""Verify a read-only Windows lab evidence export before consuming its files."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import uuid

from driver_reimplementation.print_zjs import MAX_STREAM
from tools import verify_print_spooler_gdi as gdi


NAME = re.compile(r'[a-z0-9][a-z0-9_-]{0,47}\.(?:json|log|txt|zjs)|test-signing\.cer|(?:wia|twain)-scan\.bmp|wia-scan\.raw')
MAX_BYTES = 96 * 1024 * 1024
MAX_SCAN_IMAGE = 16 * 1024 * 1024
WIA_RAW_SIZE = 80 + 228 * 75
WIA_RAW_SIZES = {80 + stride * 75 for stride in (12, 76, 228)}
TWAIN_PASS = b'PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed'
TWAIN_IMAGE_PASS = b'PASS Independent M1136 native BMP transfer, source and DSM closed'


def verify(directory, token):
    receipt = directory / 'manifest.json'
    if directory.is_symlink() or receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 65536:
        raise ValueError('Expected a small regular export manifest')
    data = json.loads(receipt.read_bytes())
    if (data['schema'] != 'm1136-windows-evidence-v1' or data['run_id'] != directory.name
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}', directory.name)
            or data['token'] != str(token) or not 1 <= len(data['files']) <= 64):
        raise ValueError('Unexpected export identity')
    files = data['files']
    names = [entry['name'] for entry in files] + data['missing']
    if (len(names) > 64 or len(set(names)) != len(names) or 'manifest.json' in names
            or not all(NAME.fullmatch(name) for name in names)
            or {item.name for item in directory.iterdir()} != {'manifest.json', *(entry['name'] for entry in files)}):
        raise ValueError('Unexpected export file inventory')
    total = 0
    for entry in files:
        path = directory / entry['name']
        expected = entry['bytes']
        if (type(expected) is not int or expected < 0 or total + expected > MAX_BYTES
                or (path.name == 'test-signing.cer' and not 1 <= expected <= 16 * 1024)
                or (path.suffix == '.bmp' and not 54 <= expected <= MAX_SCAN_IMAGE)
                or (path.name == 'wia-scan.raw' and expected not in WIA_RAW_SIZES)
                or path.is_symlink() or not path.is_file() or path.stat().st_size != expected):
            raise ValueError(f'Unexpected file type or size: {path.name}')
        total += expected
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != entry['sha256']:
                raise ValueError(f'Export hash mismatch: {path.name}')
    return data


def verify_signing(directory, receipt, catalog, manifest_bytes, members):
    signing = json.loads(gdi.read_bounded(directory / receipt, 65536))
    certificate = gdi.read_bounded(directory / 'test-signing.cer', 16 * 1024)
    # Windows identifies the public DER certificate by its SHA-1 thumbprint.
    thumbprint = hashlib.sha1(certificate, usedforsecurity=False).hexdigest().upper()
    if (signing['catalog'] != catalog
            or signing['source_manifest_sha256'].lower() != hashlib.sha256(manifest_bytes).hexdigest()
            or not re.fullmatch(r'[0-9a-fA-F]{64}', signing['catalog_sha256'])
            or sorted(signing['verified_members']) != sorted(members)
            or signing['signer_thumbprint'].upper() != thumbprint):
        raise ValueError(f'{receipt} does not match the exported certificate and source manifest')
    return signing


def verify_print_binding(acceptance, signing, names, monitor=None, *, bidi=False):
    expected = dict(queue=acceptance['queue'], driver='M1136 Independent Print', port=acceptance['port'],
                    processor='M1136Imf', datatype='IMF', local=True, shared=False, keep_printed_jobs=True,
                    published_inf=acceptance['published_inf'].lower(), catalog_sha256=signing['catalog_sha256'].lower())
    if monitor is not None:
        expected.update(language_monitor=monitor, bidi_enabled=bidi)
    if not {'print-pnp-add.log', 'print-pnp-delete.log'}.issubset(names):
        raise ValueError('Missing print driver store operation logs')
    for phase in ('binding_before', 'binding_after'):
        binding = acceptance.get(phase)
        if (binding != expected or any(type(binding[key]) is not bool for key in
                                       ('local', 'shared', 'keep_printed_jobs'))
                or (monitor is not None and binding['bidi_enabled'] is not bidi)):
            raise ValueError('Print queue binding does not match the signed local IMF file-port candidate')
    return expected


def verify_print_processor(acceptance, manifest):
    architecture = acceptance.get('processor_architecture')
    package_arch = {'x86': 'x86', 'x64': 'amd64'}.get(architecture)
    if (package_arch is None or acceptance.get('processor_before_install') is not False
            or acceptance.get('processor_after_rollback') is not False
            or acceptance.get('processor_sha256') != manifest['files'][f'{package_arch}/m1136_print_processor.dll']['sha256'].lower()):
        raise ValueError('Print processor evidence does not confirm the signed DLL and restored registration')
    return dict(architecture=architecture, sha256=acceptance['processor_sha256'], rollback_complete=True)

def verify_print_processor_caps(acceptance):
    expected = {name: {'short_needed': 36,
                       'level1_hex': struct.pack('<4I', 1, 1, 0, copies).hex(),
                       'level2_hex': struct.pack('<9I', 2, 1, 0, copies, 0, 0, 0, 0, 0).hex()}
                for name, copies in (('raw', 1), ('imf', 32767))}
    for phase in ('processor_caps_before', 'processor_caps_after'):
        reported = acceptance.get(phase)
        if reported != expected or any(type(entry['short_needed']) is not int for entry in reported.values()):
            raise ValueError('Print queue capability evidence does not confirm RAW and IMF at both levels')
    return expected


def verify_print_monitor(acceptance, manifest, processor):
    monitor = manifest['language_monitor']
    package_arch = {'x86': 'x86', 'x64': 'amd64'}[processor['architecture']]
    files = manifest['files']
    if (monitor != 'M1136 Independent Language Monitor'
            or any(acceptance.get(field) is not False for field in
                   ('monitor_before_install', 'monitor_after_rollback', 'monitor_files_after_rollback'))
            or acceptance.get('monitor_sha256') != files[f'{package_arch}/m1136_print_monitor.dll']['sha256'].lower()
            or acceptance.get('status_sha256') != files[f'{package_arch}/m1136-status.exe']['sha256'].lower()):
        raise ValueError('Print monitor evidence does not confirm the signed files and rollback')
    return dict(name=monitor, architecture=processor['architecture'],
                sha256=acceptance['monitor_sha256'], status_sha256=acceptance['status_sha256'],
                rollback_complete=True)


def verify_print(directory, export, decoder, source_manifest, *, require_binding=False,
                 require_processor=False, require_bidi=False, require_processor_caps=False):
    """Bind the exported file-port result to its signing receipt and known media."""
    required = {'print-capture.zjs', 'print-trace.log', 'print-acceptance.json',
                'print-signing.json', 'test-signing.cer'}
    hashes = {entry['name']: entry['sha256'] for entry in export['files']}
    if missing := required - hashes.keys():
        raise ValueError(f'Missing GDI acceptance evidence: {", ".join(sorted(missing))}')
    manifest_bytes = gdi.read_bounded(source_manifest, 65536)
    manifest = json.loads(manifest_bytes)
    if manifest['driver'] != 'M1136 Independent Print' or manifest['catalog'] != 'pending':
        raise ValueError('Expected the print candidate source manifest')
    signing = verify_signing(directory, 'print-signing.json', 'm1136print.cat', manifest_bytes, manifest['files'])
    acceptance = json.loads(gdi.read_bounded(directory / 'print-acceptance.json', 65536))
    bidi = acceptance.get('bidi_enabled', False)
    if type(bidi) is not bool or (bidi and 'language_monitor' not in manifest):
        raise ValueError('Invalid bidirectional print evidence')
    if require_bidi and not bidi:
        raise ValueError('The requested bidirectional capture is missing')
    status = acceptance['job_status']
    if re.fullmatch(r'[0-9]{1,10}', status):
        flags = int(status)
        completed = flags <= 0xffffffff and flags & 0x1080 and not flags & 0x0306
    else:
        flags = {item.strip().casefold() for item in status.split(',')}
        completed = flags & {'printed', 'completed', 'complete'} and not flags & {'error', 'deleted', 'blocked'}
    if (acceptance['result'] != 'file-capture-ready-for-independent-verification'
            or acceptance['rollback_complete'] is not True
            or not completed
            or acceptance['queue'] != 'M1136 GDI Validation'
            or acceptance['port'] != r'C:\M1136-GDI-Lab\collated.zjs'
            or not re.fullmatch(r'oem[0-9]+\.inf', acceptance['published_inf'], re.I)
            or acceptance['capture_sha256'].lower() != hashes['print-capture.zjs']):
        raise ValueError('Print acceptance receipt does not confirm the file capture and rollback')
    trace = gdi.read_bounded(directory / 'print-trace.log', 1024)
    if type(acceptance['job_id']) is not int or acceptance['job_id'] != gdi.read_trace(trace)[2]:
        raise ValueError('Print acceptance receipt does not match the GDI job ID')
    binding = None
    processor = None
    monitor = None
    processor_fields = {'processor_architecture', 'processor_sha256', 'processor_before_install', 'processor_after_rollback'}
    capabilities = None
    if require_processor_caps or {'processor_caps_before', 'processor_caps_after'}.intersection(acceptance):
        capabilities = verify_print_processor_caps(acceptance)
    if require_processor or capabilities is not None or 'language_monitor' in manifest or processor_fields.intersection(acceptance):
        processor = verify_print_processor(acceptance, manifest)
    if 'language_monitor' in manifest:
        monitor = verify_print_monitor(acceptance, manifest, processor)
    if require_binding or processor is not None or {'binding_before', 'binding_after'}.intersection(acceptance):
        binding = verify_print_binding(acceptance, signing, hashes.keys(),
                                       monitor['name'] if monitor else None, bidi=bidi)
    result = gdi.verify(gdi.read_bounded(directory / 'print-capture.zjs', MAX_STREAM),
                        trace, decoder.resolve(), monitor=bidi)
    if binding is not None:
        result['queue_binding'] = binding
    if processor is not None:
        result['print_processor'] = processor
    if capabilities is not None:
        result['print_processor_capabilities'] = capabilities
    if monitor is not None:
        result['language_monitor'] = monitor
    return result


def verify_scan_bitmap(path, image, source):
    raw = gdi.read_bounded(path, MAX_SCAN_IMAGE)
    if (image['format'] != 'BMP' or len(raw) < 54 or len(raw) != image['bytes']
            or image['sha256'] != hashlib.sha256(raw).hexdigest()):
        raise ValueError(f'{source} image does not match the transfer receipt')
    signature, file_size, _, _, offset = struct.unpack_from('<2sIHHI', raw)
    dib_size, width, signed_height, planes, bits, compression, pixels_size = struct.unpack_from('<IiiHHII', raw, 14)
    height = abs(signed_height)
    if (signature != b'BM' or file_size != len(raw) or dib_size not in (40, 108, 124)
            or not 14 + dib_size <= offset < len(raw) or planes != 1 or bits != 24 or compression != 0
            or not 1 <= width <= 2000 or not 1 <= height <= 2000):
        raise ValueError(f'Unexpected {source} bitmap geometry or pixel format')
    stride = (width * 3 + 3) & ~3
    if len(raw) - offset != stride * height or pixels_size not in (0, stride * height):
        raise ValueError(f'{source} bitmap does not contain the complete pixel array')
    uniform_row = raw[offset:offset + 3] * width
    if all(raw[row:row + width * 3] == uniform_row for row in range(offset, len(raw), stride)):
        raise ValueError(f'{source} bitmap has no spatial pixel variation')
    return dict(width=width, height=height, bits_per_pixel=bits, sha256=image['sha256'],
                pixels_per_meter=struct.unpack_from('<ii', raw, 38))


def verify_wia_image(path, native_probe):
    image = native_probe['image']
    result = verify_scan_bitmap(path, image, 'WIA')
    size = result['width'], result['height']
    profile = native_probe.get('capture_profile')
    if profile is None:
        dpi = (75, 75)
    elif profile == 'one-inch-75x150' and size == (75, 150):
        dpi = (75, 150)
    else:
        raise ValueError('Unexpected WIA capture profile or bitmap geometry')
    if (size != (image['width'], image['height']) or size != (native_probe['width'], native_probe['height'])
            or (native_probe['x_dpi'], native_probe['y_dpi']) != dpi
            or (native_probe['depth'], native_probe['data_type']) != (24, 3)):
        raise ValueError('Unexpected WIA bitmap geometry or pixel format')
    if profile and result['pixels_per_meter'] != tuple((resolution * 10000 + 127) // 254 for resolution in dpi):
        raise ValueError('WIA bitmap density differs from the scan receipt')
    return result


def verify_wia_raw_image(path, probe):
    image = probe['image']
    profile = probe.get('capture_profile')
    depths = {'one-inch-raw-bgr': 24, 'one-inch-raw-bgr-filter-tone': 24,
              'one-inch-raw-bgr-cancel-recovery': 24, 'one-inch-raw-bgr-skip-recovery': 24,
              'one-inch-raw-gray-1': 1, 'one-inch-raw-gray-8': 8}
    if profile not in depths:
        raise ValueError('WIA RAW format negotiation differs from the requested profile')
    depth = depths[profile]
    stride = (75 * depth + 31) // 32 * 4
    used = (75 * depth + 7) // 8
    size = 80 + stride * 75
    datatype = 7 if depth == 24 else 2
    channels = [8, 8, 8] if depth == 24 else [depth]
    raw = gdi.read_bounded(path, WIA_RAW_SIZE)
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != size or image != dict(format='RAW', width=75, height=75, bytes=size, sha256=digest):
        raise ValueError('WIA RAW image does not match the transfer receipt')
    negotiation = probe['raw_negotiation']
    expected = dict(format_order=['BMP', 'RAW'], raw_default_type=6, raw_selected_type=datatype,
                    raw_channel_bits=channels, raw_row_bytes=stride, raw_item_size=0,
                    raw_extension='', bmp_restored=True)
    if (tuple(probe[k] for k in ('x_dpi', 'y_dpi', 'width', 'height', 'depth', 'data_type'))
            != (75, 75, 75, 75, depth, datatype) or type(probe['depth']) is not int
            or negotiation != expected or any(type(bit) is not int for bit in negotiation['raw_channel_bits'])
            or type(negotiation['raw_item_size']) is not int or negotiation['bmp_restored'] is not True):
        raise ValueError('WIA RAW format negotiation differs from the requested profile')
    header = (0x57415257, 0x10000, 80, 75, 75, 75, 75, stride, depth, len(channels), datatype,
              0x00080808 if depth == 24 else depth, 0, 0, 0, 1, 80, stride * 75, 0, 0)
    if struct.unpack_from('<20I', raw) != header:
        raise ValueError('Unexpected WIA RAW header or pixel layout')
    rows = [raw[start:start + stride] for start in range(80, len(raw), stride)]
    if any(any(row[used:]) or (depth == 1 and row[used - 1] & 0x1f) for row in rows):
        raise ValueError('Unexpected WIA RAW row padding')
    if depth == 1:
        uniform_row = b'\xff' * 9 + b'\xe0' if rows[0][0] & 0x80 else bytes(used)
    else:
        uniform_row = rows[0][:len(channels)] * 75
    result = dict(format='RAW', width=75, height=75, bits_per_pixel=depth, data_type=datatype,
                  row_bytes=stride, sha256=digest)
    if profile == 'one-inch-raw-bgr-filter-tone':
        tone = probe.get('filter_tone')
        fields = dict(brightness=0, contrast=-1000, max_encoding_bytes=0,
                      end_of_streams=1, end_of_stream_bytes=WIA_RAW_SIZE)
        if (not isinstance(tone, dict) or tone.keys() != set(fields) | {'contrast_restored', 'encoding_statuses'}
                or any(type(tone[key]) is not int or tone[key] != value for key, value in fields.items())
                or tone['contrast_restored'] is not True
                or type(tone['encoding_statuses']) is not int or tone['encoding_statuses'] <= 0):
            raise ValueError('WIA filter tone properties or buffered transfer counts do not match')
        pixels = b''.join(row[:225] for row in rows)
        levels = (min(pixels), max(pixels))
        if not 126 <= levels[0] <= levels[1] <= 129:
            raise ValueError('WIA RAW samples outside the expected filter tone range')
        result['filter_tone'] = dict(**tone, sample_range=levels)
    elif all(row[:used] == uniform_row for row in rows):
        raise ValueError('WIA RAW image has no spatial pixel variation')
    if profile == 'one-inch-raw-bgr-cancel-recovery':
        recovery = probe.get('cancel_recovery')
        counts = dict(cancel_hresult=1, cancelled_bytes=0, cancelled_end_transfers=1,
                      retry_max_encoding_bytes=0, retry_end_streams=1, retry_end_stream_bytes=WIA_RAW_SIZE,
                      retry_end_transfers=1)
        if (not isinstance(recovery, dict) or recovery.keys() != set(counts) | {'cancel_percent', 'retry_encoding_statuses'}
                or any(type(recovery[key]) is not int or recovery[key] != value for key, value in counts.items())
                or type(recovery['cancel_percent']) is not int or not 0 < recovery['cancel_percent'] < 100
                or type(recovery['retry_encoding_statuses']) is not int or recovery['retry_encoding_statuses'] <= 0):
            raise ValueError('WIA RAW receipt does not confirm a cancelled transfer and a complete retry')
        result['cancel_recovery'] = recovery
    if profile == 'one-inch-raw-bgr-skip-recovery':
        recovery = probe.get('skip_recovery')
        counts = dict(skip_hresult=0, skipped_stream_requests=1, skipped_reported_bytes=0, skipped_encoding_statuses=0,
                      skipped_end_transfers=1, retry_max_encoding_bytes=0, retry_end_streams=1,
                      retry_end_stream_bytes=WIA_RAW_SIZE, retry_end_transfers=1)
        if (not isinstance(recovery, dict) or recovery.keys() != set(counts) | {'retry_encoding_statuses'}
                or any(type(recovery[key]) is not int or recovery[key] != value for key, value in counts.items())
                or type(recovery['retry_encoding_statuses']) is not int or recovery['retry_encoding_statuses'] <= 0):
            raise ValueError('WIA RAW receipt does not confirm a skipped item and a complete retry')
        result['skip_recovery'] = recovery
    elif 'skip_recovery' in probe:
        raise ValueError('WIA skip recovery receipt has the wrong capture profile')
    return result


def wia_baseline_restored(acceptance):
    previous = acceptance['previous_inf']
    if acceptance['restored_inf'].casefold() != previous.casefold():
        return False
    healthy_inf = re.fullmatch(r'[a-z0-9_.-]+\.inf', previous, re.I)
    fields = {'previous_status', 'previous_problem', 'restored_status', 'restored_problem'}
    if not fields.intersection(acceptance):
        # Earlier receipts could only represent a healthy installed driver.
        return bool(healthy_inf)
    if not fields.issubset(acceptance):
        return False
    status = acceptance['previous_status'].casefold()
    problem = acceptance['previous_problem']
    restored = acceptance['restored_problem']
    if (status != acceptance['restored_status'].casefold()
            or type(problem) is not type(restored) or problem != restored):
        return False
    if healthy_inf:
        return status == 'ok' and (problem is None or type(problem) is int and problem == 0)
    return previous == '' and status in {'error', 'unknown', 'degraded'} and type(problem) is int and problem == 28


def verify_wia_usbscan(acceptance):
    binding = verify_usbscan_binding(acceptance.get('usbscan'), 'WIA')
    previous_service = acceptance['previous_service']
    baseline_fields = {'previous_status', 'previous_problem', 'restored_status', 'restored_problem'}
    if (not baseline_fields.issubset(acceptance)
            or binding['instance_id'] != acceptance['instance_id'].upper()
            or binding['published_inf'] != acceptance['published_inf'].lower()
            or acceptance['previous_parent'] != binding['parent_id']
            or acceptance['restored_parent'] != binding['parent_id']
            or not isinstance(previous_service, str)
            or acceptance['restored_service'] != previous_service):
        raise ValueError('WIA USBScan evidence does not match the scan interface and restored binding')
    return binding


def verify_wia_com_abi(directory, export, probe_manifest):
    names = {entry['name'] for entry in export['files']}
    if not {'wia-com-abi.json', 'wia-com.log'} <= names:
        raise ValueError('Missing WIA COM ABI receipt or log')
    manifest_bytes = gdi.read_bounded(probe_manifest, 65536)
    manifest = json.loads(manifest_bytes)
    receipt = json.loads(gdi.read_bounded(directory / 'wia-com-abi.json', 65536))
    arch = receipt['architecture']
    if (manifest['schema'] != 'm1136-wia-com-probe-v1' or arch not in ('x86', 'x64')
            or receipt['manifest_sha256'] != hashlib.sha256(manifest_bytes).hexdigest()
            or receipt['result'] != 'wia-com-abi-verified' or type(receipt['exit_code']) is not int
            or receipt['exit_code'] != 0 or receipt['cleanup_complete'] is not True
            or gdi.read_bounded(directory / 'wia-com.log', 1024).splitlines() !=
                [b'{"result":"passed","profile":"partial-wia-com-abi"}']):
        raise ValueError('WIA COM ABI probe result or cleanup is unconfirmed')
    wia = probe_manifest.parent.parent
    driver_manifest = gdi.read_bounded(wia / 'driver-manifest.json', 65536)
    if manifest['source_manifest_sha256'] != hashlib.sha256(driver_manifest).hexdigest():
        raise ValueError('WIA COM ABI manifest does not match the WIA driver package')
    dll = f'{arch}/m1136_wia2_com_partial.dll'
    expected = manifest['probes'][arch]
    for path, key in ((wia / 'driver' / dll, 'driver_sha256'),
                      (probe_manifest.parent / arch / 'test-wia-com.exe', 'probe_sha256')):
        data = gdi.read_bounded(path, 1024 * 1024)
        if receipt[key] != expected[key] or expected[key] != hashlib.sha256(data).hexdigest():
            raise ValueError('WIA COM ABI binaries differ from the recorded run')
    if expected['driver_sha256'] != json.loads(driver_manifest)['files'][dll]['sha256']:
        raise ValueError('WIA COM ABI driver differs from the staged package')
    return dict(architecture=arch, cleanup_complete=True)


def verify_wia(directory, export, source_manifest, *, require_image=False, require_filter_tone=False,
               require_usbscan=False, require_cancel_recovery=False, require_skip_recovery=False, require_raw_depth=None):
    """Check binding/rollback receipts and both application clients on x64."""
    required = {'wia-acceptance.json', 'wia-signing.json', 'test-signing.cer',
                'wia-pnp-add.log', 'wia-pnp-delete.log'}
    names = {entry['name'] for entry in export['files']}
    if missing := required - names:
        raise ValueError(f'Missing WIA acceptance evidence: {", ".join(sorted(missing))}')
    manifest_bytes = gdi.read_bounded(source_manifest, 65536)
    manifest = json.loads(manifest_bytes)
    if (manifest['result'] != 'unsigned-desktop-WIA-candidate-not-installed'
            or manifest['catalog_present'] is not False or manifest['signed'] is not False):
        raise ValueError('Expected the WIA candidate source manifest')
    verify_signing(directory, 'wia-signing.json', 'm1136wia.cat', manifest_bytes,
                   manifest['files'].keys() - {'COPYING', 'README.md'})
    acceptance = json.loads(gdi.read_bounded(directory / 'wia-acceptance.json', 65536))
    instance = acceptance['instance_id']
    published = acceptance['published_inf']
    if (acceptance['result'] != 'wia-binding-and-flatbed-verified' or acceptance['rollback_complete'] is not True
            or not re.fullmatch(r'USB\\VID_03F0&PID_042A&MI_02\\[^\\]+', instance, re.I)
            or not re.fullmatch(r'oem[0-9]+\.inf', published, re.I)
            or not wia_baseline_restored(acceptance)
            or acceptance['peers_after'] != acceptance['peers_before']):
        raise ValueError('WIA acceptance receipt does not confirm the scanner binding and rollback')
    probes = acceptance['probes']
    bitness = [probe['client_bitness'] for probe in probes]
    if bitness not in ([32], [64, 32]):
        raise ValueError('Unexpected WIA client bitness in the binding receipt')
    architecture = 'x64' if bitness[0] == 64 else 'x86'
    candidate_hash = manifest['files'][f'{architecture}/m1136_wia2_com_partial.dll']['sha256']
    if any(probe['result'] != 'wia-flatbed-enumerated' or probe['instance_id'].casefold() != instance.casefold()
           or probe['published_inf'].casefold() != published.casefold()
           or probe['native_dll_sha256'].lower() != candidate_hash.lower() for probe in probes):
        raise ValueError('WIA application probe does not match the bound driver or source manifest')
    result = dict(client_bitness=bitness, rollback_complete=True)
    rescan = 'rollback_rescan_exit_code' in acceptance
    if rescan != ('wia-pnp-rescan.log' in names) or (rescan and (
            type(acceptance['rollback_rescan_exit_code']) is not int or acceptance['rollback_rescan_exit_code'] != 0
            or not acceptance['previous_inf'])):
        raise ValueError('WIA rollback rescan receipt and log do not confirm the original driver')
    if rescan:
        result['rollback_rescan'] = True
    usbscan_fields = {'usbscan', 'previous_parent', 'restored_parent', 'previous_service', 'restored_service'}
    if require_usbscan or require_raw_depth or rescan or usbscan_fields.intersection(acceptance):
        result['usbscan'] = verify_wia_usbscan(acceptance)
    if 'filter_DLLs' in manifest:
        filter_hash = manifest['files'][f'{architecture}/m1136_image_filter_partial.dll']['sha256'].lower()
        if any(probe.get('native_filter_dll_sha256', '').lower() != filter_hash for probe in probes):
            raise ValueError('WIA application probes do not match the bound image filter')
        result['native_filter_dll_sha256'] = filter_hash
    captures = [probe for probe in probes if 'image' in probe]
    media = names & {'wia-scan.bmp', 'wia-scan.raw'}
    if require_image or require_filter_tone or require_cancel_recovery or require_skip_recovery or require_raw_depth or captures or media:
        if captures != [probes[0]] or len(media) != 1:
            raise ValueError('Expected one native WIA image receipt and its exported image')
        name = next(iter(media))
        verify_image = verify_wia_raw_image if name == 'wia-scan.raw' else verify_wia_image
        result['image'] = verify_image(directory / name, probes[0])
        if require_raw_depth and (name != 'wia-scan.raw' or result['image']['bits_per_pixel'] != require_raw_depth):
            raise ValueError(f'Expected verified WIA RAW depth {require_raw_depth}')
        if 'filter_tone' in result['image'] and 'native_filter_dll_sha256' not in result:
            raise ValueError('WIA filter tone evidence requires the installed image filter')
        if require_filter_tone and 'filter_tone' not in result['image']:
            raise ValueError('Expected verified WIA filter tone evidence')
        if 'cancel_recovery' in result['image'] and not {'native_filter_dll_sha256', 'usbscan'} <= result.keys():
            raise ValueError('WIA cancel recovery requires the signed filter and matching USBScan binding')
        if require_cancel_recovery and 'cancel_recovery' not in result['image']:
            raise ValueError('Expected verified WIA cancel recovery evidence')
        if 'skip_recovery' in result['image'] and not {'native_filter_dll_sha256', 'usbscan'} <= result.keys():
            raise ValueError('WIA skip recovery requires the signed filter and matching USBScan binding')
        if require_skip_recovery and 'skip_recovery' not in result['image']:
            raise ValueError('Expected verified WIA skip recovery evidence')
    return result


def verify_usbscan_binding(evidence, label):
    if not isinstance(evidence, dict) or evidence.keys() != {'before', 'after'}:
        raise ValueError(f'Expected {label} USBScan binding before and after the application probe')
    binding = evidence['before']
    fields = {'instance_id', 'parent_id', 'status', 'problem', 'service', 'published_inf'}
    if (not isinstance(binding, dict) or binding.keys() != fields
            or not isinstance(evidence['after'], dict) or evidence['after'] != binding
            or any(type(binding[key]) is not str for key in fields - {'problem'})
            or type(binding['problem']) is not int or type(evidence['after']['problem']) is not int
            or binding['problem'] != 0 or binding['status'] != 'OK' or binding['service'] != 'usbscan'
            or not re.fullmatch(r'USB\\VID_03F0&PID_042A&MI_02\\[0-9A-Z&_-]+', binding['instance_id'])
            or not re.fullmatch(r'USB\\VID_03F0&PID_042A\\[0-9A-Z&_-]+', binding['parent_id'])
            or not re.fullmatch(r'[a-z0-9_.-]+\.inf', binding['published_inf'])):
        raise ValueError(f'{label} USBScan binding changed or is not a healthy M1136 scan interface')
    return binding


def verify_twain(directory, export, source_manifest, *, require_image=False):
    """Check discovery, closure and source removal receipts against the exact TWAIN media."""
    names = {entry['name'] for entry in export['files']}
    if 'twain-acceptance.json' not in names:
        raise ValueError('Missing TWAIN acceptance receipt')
    acceptance = json.loads(gdi.read_bounded(directory / 'twain-acceptance.json', 65536))
    manifest_bytes = gdi.read_bounded(source_manifest, 65536)
    manifest = json.loads(manifest_bytes)
    if (acceptance['result'] != 'twain-enumeration-and-close-verified'
            or manifest['schema'] != 'm1136-bound-twain-dsm-lab-v1'
            or acceptance['package_manifest_sha256'] != hashlib.sha256(manifest_bytes).hexdigest()):
        raise ValueError('TWAIN acceptance receipt does not match the source manifest')
    probes = acceptance['probes']
    architectures = [probe['architecture'] for probe in probes]
    guest = acceptance['guest_architecture']
    if (guest, architectures) not in (('x86', ['x86']), ('x64', ['x86', 'x64'])):
        raise ValueError('Unexpected TWAIN probe architectures')
    logs = {name for name in names if name in {'twain-x86.log', 'twain-x64.log'}}
    if logs != {f'twain-{arch}.log' for arch in architectures}:
        raise ValueError('TWAIN probe log inventory differs from the receipt')
    files = manifest['files']
    captures = [probe for probe in probes if 'image' in probe]
    if require_image or captures or 'twain-scan.bmp' in names:
        if captures != [probes[-1]] or 'twain-scan.bmp' not in names:
            raise ValueError('Expected one native TWAIN image receipt and its exported bitmap')
    if [probe for probe in probes if 'usbscan' in probe] != captures:
        raise ValueError('USBScan binding evidence must accompany the TWAIN image receipt')
    for arch, probe in zip(architectures, probes):
        dsm = gdi.read_bounded(source_manifest.parent / arch / 'TWAINDSM.dll', 2 * 1024 * 1024)
        if (type(probe['exit_code']) is not int or probe['exit_code'] != 0 or probe['rollback_complete'] is not True
                or probe['probe_sha256'] != files[f'{arch}/m1136-twain-dsm-probe.exe']['sha256']
                or probe['source_sha256'] != files[f'{arch}/m1136_twain_capture_partial.ds']['sha256']
                or probe['dsm_sha256'] != hashlib.sha256(dsm).hexdigest()
                or gdi.read_bounded(directory / f'twain-{arch}.log', 1024).splitlines() !=
                    [TWAIN_IMAGE_PASS if 'image' in probe else TWAIN_PASS]):
            raise ValueError(f'TWAIN {arch} evidence does not confirm the probe and rollback')
    result = dict(guest_architecture=guest, architectures=architectures, rollback_complete=True, cap_xfercount=-1)
    if captures:
        result['usbscan'] = verify_usbscan_binding(captures[0]['usbscan'], 'TWAIN')
        result['image'] = verify_scan_bitmap(directory / 'twain-scan.bmp', captures[0]['image'], 'TWAIN')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--token', type=uuid.UUID, required=True)
    parser.add_argument('--gdi-decoder', type=Path, help='check exported GDI pixels and rollback with this JBIG decoder')
    parser.add_argument('--print-manifest', type=Path, help='original print/driver-manifest.json from the acceptance ISO')
    parser.add_argument('--print-binding', action='store_true', help='require verified Spooler queue and signed driver store binding')
    parser.add_argument('--print-processor', action='store_true', help='require proof of the installed processor DLL and registration cleanup')
    parser.add_argument('--print-processor-caps', action='store_true', help='require both RAW and IMF capability levels from the bound queue')
    parser.add_argument('--print-bidi', action='store_true', help='require enabled bidirectional printing and captured monitor framing')
    parser.add_argument('--wia-manifest', type=Path, help='check WIA binding and rollback with the original WIA driver manifest')
    parser.add_argument('--wia-com-manifest', type=Path, help='check the standalone WIA COM ABI run with the original probe manifest')
    parser.add_argument('--wia-image', action='store_true', help='require a verified WIA image in addition to the binding')
    parser.add_argument('--wia-raw-depth', type=int, choices=(1, 8), help='require the given WIA single-channel RAW depth and USBScan binding')
    parser.add_argument('--wia-filter-tone', action='store_true', help='require a verified filtered WIA RAW tone capture')
    parser.add_argument('--wia-cancel-recovery', action='store_true', help='require a WIA cancellation followed by a verified RAW retry')
    parser.add_argument('--wia-skip-recovery', action='store_true', help='require a skipped WIA item followed by a verified RAW retry')
    parser.add_argument('--wia-usbscan', action='store_true', help='require verified USBScan binding and restoration')
    parser.add_argument('--twain-manifest', type=Path, help='check TWAIN discovery and rollback with the original twain/PACKAGE.json and adjacent DSMs')
    parser.add_argument('--twain-image', action='store_true', help='require a verified TWAIN bitmap')
    args = parser.parse_args()
    if bool(args.gdi_decoder) != bool(args.print_manifest):
        parser.error('--gdi-decoder and --print-manifest must be used together')
    if (args.print_binding or args.print_processor or args.print_bidi or args.print_processor_caps) and not args.print_manifest:
        parser.error('Print verification options require --gdi-decoder and --print-manifest')
    if (args.wia_image or args.wia_filter_tone or args.wia_usbscan or args.wia_cancel_recovery
            or args.wia_skip_recovery or args.wia_raw_depth) and not args.wia_manifest:
        parser.error('WIA verification options require --wia-manifest')
    if args.twain_image and not args.twain_manifest:
        parser.error('--twain-image requires --twain-manifest')
    try:
        result = verify(args.directory, args.token)
        if args.gdi_decoder:
            result['print_file_port'] = verify_print(args.directory, result, args.gdi_decoder, args.print_manifest,
                                                     require_binding=args.print_binding,
                                                     require_processor=args.print_processor,
                                                     require_bidi=args.print_bidi,
                                                     require_processor_caps=args.print_processor_caps)
        if args.wia_manifest:
            result['wia_binding'] = verify_wia(args.directory, result, args.wia_manifest, require_image=args.wia_image,
                                               require_filter_tone=args.wia_filter_tone,
                                               require_usbscan=args.wia_usbscan,
                                               require_cancel_recovery=args.wia_cancel_recovery,
                                               require_skip_recovery=args.wia_skip_recovery,
                                               require_raw_depth=args.wia_raw_depth)
        if args.wia_com_manifest:
            result['wia_com_abi'] = verify_wia_com_abi(args.directory, result, args.wia_com_manifest)
        if args.twain_manifest:
            result['twain_enumeration'] = verify_twain(args.directory, result, args.twain_manifest, require_image=args.twain_image)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as error:
        parser.exit(2, f'{error}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
