#!/usr/bin/env python3
"""Fixed-source PRINT endpoint, sync completion and release caveat evidence."""
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {
    'libusb_get_version', 'libusb_init', 'libusb_exit', 'libusb_get_device_list',
    'libusb_free_device_list', 'libusb_get_bus_number', 'libusb_get_device_address',
    'libusb_get_port_numbers', 'libusb_get_device_descriptor',
    'libusb_get_active_config_descriptor', 'libusb_free_config_descriptor',
    'libusb_open', 'libusb_close', 'libusb_set_auto_detach_kernel_driver',
    'libusb_kernel_driver_active', 'libusb_claim_interface', 'libusb_release_interface',
    'libusb_get_configuration', 'libusb_control_transfer', 'libusb_bulk_transfer',
}


def inspect():
    queries = [
        ('analysis/focused/usb-scan-preflight-20261103.txt',
         ['bInterfaceNumber        0', 'bInterfaceClass         7 Printer',
          'bInterfaceProtocol      2 Bidirectional', 'bEndpointAddress     0x01  EP 1 OUT',
          'wMaxPacketSize     0x0200  1x 512 bytes']),
        ('analysis/reference-source/libusb-1.0.26/libusb/sync.c',
         ['sync_transfer_wait_for_completion(transfer);', '*transferred = transfer->actual_length;',
          'while (!*completed)', 'libusb_cancel_transfer(transfer);', 'case LIBUSB_TRANSFER_TIMED_OUT:']),
        ('analysis/reference-source/libusb-1.0.26/libusb/core.c',
         ['Claiming of interfaces is a purely logical operation;',
          'A SET_INTERFACE control request will be sent', 'dev_handle->claimed_interfaces &=']),
        ('analysis/reference-source/libusb-1.0.26/libusb/os/linux_usbfs.c',
         ['IOCTL_USBFS_RELEASEINTERFACE', 'if (handle->auto_detach_kernel_driver)',
          'static int op_release_interface']),
    ]
    facts = []
    hashes = {}
    for name, needles in queries:
        raw = (ROOT / name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        lines = raw.decode().splitlines()
        for needle in needles:
            found = [{'line': i+1, 'text': line} for i, line in enumerate(lines) if needle in line]
            assert found, (name, needle)
            facts.append({'path': name, 'needle': needle, 'matches': found})
    name = 'driver_reimplementation/native/print_usb_linux.c'
    source = (ROOT / name).read_text()
    symbols = set(re.findall(r'\b(libusb_[a-z_]+)\s*\(', source))
    assert symbols == ALLOWED, symbols ^ ALLOWED
    assert 'libusb_set_auto_detach_kernel_driver(handle, 0)' in source
    assert 'libusb_bulk_transfer(handle, 0x01,' in source
    assert 'libusb_control_transfer(handle, 0x81, LIBUSB_REQUEST_GET_INTERFACE' in source
    assert 'libusb_control_transfer(h, 0x80, LIBUSB_REQUEST_GET_DESCRIPTOR' in source
    return {'reference_hashes': hashes, 'facts': facts, 'allowed_libusb_symbols': sorted(symbols),
            'historical_descriptor_is_current_identity': False,
            'sync_timeout_is_hard_deadline': False,
            'release_ioctl_has_no_device_effects_proved': False,
            'release_caveat': 'Generic API describes SET_INTERFACE; matching 6.12.109 distribution source was reviewed separately. Normal kernel alt0 skips SET_INTERFACE but still flushes URBs; USBFS open/close involve runtime PM. No side-effect-free or runtime attestation claim.',
            'print_endpoint': '0x01 (not SCAN 0x05)', 'scope': 'static evidence only, no libusb execution'}
