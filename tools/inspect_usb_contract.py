#!/usr/bin/env python3
"""Version-pinned static excerpts, NOT runtime libusb or hardware validation."""
import hashlib
import json
import tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE='analysis/reference-source/libusb-1.0.26/libusb/'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def inspect():
    archive=ROOT/'downloads/libusb-1.0.26.orig.tar.bz2'
    debian=ROOT/'downloads/libusb-1.0_1.0.26-1.debian.tar.xz'
    assert sha(archive)=='12ce7a61fc9854d1d2a1ffe095f7b5fac19ddba095c259e6067a46500381b5a5'
    assert sha(debian)=='fdf5de721b46c9f411f833f531176f93de9e2b15101d55a4bff36ea6af0e0226'
    dsc=ROOT/'downloads/libusb-1.0_1.0.26-1.dsc'; metadata=dsc.read_text()
    assert sha(archive) in metadata and sha(debian) in metadata
    rules=[
        ('packet-overflow','io.c',' * \\page libusb_packetoverflow','/**\n * @defgroup libusb_asyncio',
         ['actual_length may or may not be','multiple of the endpoint\'s packet size']),
        ('submit','io.c','int API_EXPORTED libusb_submit_transfer(','/** \\ingroup libusb_asyncio\n * Asynchronously cancel',
         ['return LIBUSB_ERROR_BUSY','usbi_backend.submit_transfer','remove_from_flying_list','some backends the submit_transfer method is synchronous']),
        ('cancel','io.c','/** \\ingroup libusb_asyncio\n * Asynchronously cancel','/** \\ingroup libusb_asyncio\n * Set a transfers bulk stream id',
         ['does not indicate cancellation','ClearFeature(ENDPOINT_HALT)','LIBUSB_ERROR_NOT_FOUND','USBI_TRANSFER_CANCELLING']),
        ('callback-tail','io.c','int usbi_handle_transfer_completion(','/* Similar to usbi_handle_transfer_completion()',
         ['transfer->actual_length = itransfer->transferred','transfer->callback(transfer)','if (flags & LIBUSB_TRANSFER_FREE_TRANSFER)']),
        ('event-dispatch','io.c','int API_EXPORTED libusb_handle_events_timeout_completed(','/** \\ingroup libusb_poll\n * Handle any pending events',
         ['libusb_try_lock_events','completed == NULL || !*completed','handle_events(ctx','libusb_unlock_events']),
        ('sync-not-hard-deadline','sync.c','static void sync_transfer_wait_for_completion(','/** \\ingroup libusb_syncio',
         ['while (!*completed)','libusb_cancel_transfer(transfer)','continue;']),
        ('linux-partial-submit','os/linux_usbfs.c','static int submit_bulk_transfer(','static int submit_iso_transfer(',
         ['if (i == 0)','SUBMIT_FAILED','discard_urbs(itransfer, 0, i)','reporting successful submission but waiting']),
        ('linux-discard','os/linux_usbfs.c','static int discard_urbs(','static int submit_bulk_transfer(',
         ['IOCTL_USBFS_DISCARDURB','LIBUSB_ERROR_NOT_FOUND']),
        ('darwin-cancel-side-effect','os/darwin_usb.c','static int darwin_abort_transfers (','static void darwin_async_io_callback',
         ['AbortPipe','ClearPipeStallBothEnds','return darwin_abort_transfers']),
    ]
    results=[]; paths={archive,debian,dsc,ROOT/BASE/'libusb.h',ROOT/'analysis/reference-source/libusb-1.0.26/COPYING'}
    for name,file,start,end,needles in rules:
        path=ROOT/BASE/file; text=path.read_text(); a=text.index(start); b=text.index(end,a+len(start)); excerpt=text[a:b]
        for needle in needles: assert needle in excerpt,(name,needle)
        results.append({'name':name,'file':str(path.relative_to(ROOT)), 'first_line':text.count('\n',0,a)+1,
                        'last_line':text.count('\n',0,b)+1,'required_fragments':needles,
                        'excerpt_sha256':hashlib.sha256(excerpt.encode()).hexdigest(),'excerpt':excerpt})
        paths.add(path)
    desc=ROOT/'analysis/focused/usb-scan-preflight-20261103.txt'; text=desc.read_text(); paths.add(desc)
    for endpoint in ('0x05  EP 5 OUT','0x85  EP 5 IN'):
        start=text.index(endpoint); chunk=text[start:start+400]
        assert 'wMaxPacketSize     0x0200  1x 512 bytes' in chunk
    patches=ROOT/'analysis/reference-source/libusb-debian-1.0.26-1/debian/patches'
    assert not patches.exists() # Acquired Debian source supplement has no quilt patches.
    source_root=ROOT/'analysis/reference-source/libusb-1.0.26'
    with tarfile.open(archive) as tar:
        for path in paths:
            if path.is_relative_to(source_root):
                member='libusb-1.0.26/'+str(path.relative_to(source_root))
                assert tar.extractfile(member).read()==path.read_bytes(),member
    with tarfile.open(debian) as tar:
        assert not any(name.startswith('debian/patches/') for name in tar.getnames())
    return {'version':'libusb 1.0.26 upstream + Debian 2:1.0.26-1 metadata',
            'archive_checksum_matches_downloaded_dsc':True,'dsc_pgp_signature_verified':False,
            'debian_quilt_patch_directory_present':False,'libusb_runtime_executed':False,
            'historical_scan_endpoints':{'in':'0x85','out':'0x05','max_packet':512,'freshly_rechecked':False},
            'references':{str(p.relative_to(ROOT)):sha(p) for p in sorted(paths)},'checks':results}

if __name__=='__main__': print(json.dumps(inspect(),indent=2))
