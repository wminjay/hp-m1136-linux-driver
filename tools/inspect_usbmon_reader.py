#!/usr/bin/env python3
"""Pinned-source reading contract checks. Never opens devices or sockets."""
import base64
import hashlib
import json
from pathlib import Path
from inspect_capture_boundary import inspect as earlier

ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/'analysis/reference-source/linux-6.1-usbmon-reader'


def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def inspect():
    prior=earlier(); hashes=dict(prior['reference_hashes'])
    # The first generated manifest's erroneous empty self-hash is preserved;
    # the separate reviewed manifest hashes those original finished bytes.
    for name in ('manifest-reviewed.json','manifest-followup.json'):
        p=REF/name; m=json.loads(p.read_text()); assert m['commit']==prior['reference_commit']
        for path,h in m['sha256'].items(): assert digest(ROOT/path)==h,path
        hashes.update(m['sha256']); hashes[str(p.relative_to(ROOT))]=digest(p)
    for name in ('ioctl.h','Linux-syscall-note'):
        r=json.loads((REF/(name+'.response.json')).read_text()); data=(REF/name).read_bytes()
        assert data==base64.b64decode(r['content'].replace('\n',''),validate=True) and len(data)==r['size']
        assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==r['sha']
    path=ROOT/'analysis/reference-source/linux-6.1-usbmon/mon_bin.c'; source=path.read_text()
    groups={
        'getx-consumes-whole-event-not-peek':['step_len = min(ep->len_cap, nbytes);','mon_buff_area_free(rp, PKT_SIZE + ep->len_cap);'],
        'mfetch-flushes-before-fetch':['ret = mon_bin_flush(rp, mfetch.nflush);','if (put_user(ret, &uptr->nflush))','ret = mon_bin_fetch(file, rp, mfetch.offvec, mfetch.nfetch);'],
        'mfetch-final-output-can-fail':['if (put_user(ret, &uptr->nfetch))','if (put_user(cur_out, &vec[nevents]))'],
        'mflush-returns-count-not-zero-success':['for (i = 0; i < nevents; ++i)','if (MON_RING_EMPTY(rp))','return i;'],
        'fetch-does-not-reserve-or-free':['cur_out = rp->b_out;','avail = rp->b_cnt;','return nevents;'],
        'native-versus-compat-arguments':['struct mon_bin_mfetch {','u32 __user *offvec;','struct mon_bin_mfetch32 {','u32 offvec32;'],
        'getx-native-compat-cap-difference':['if (getb.alloc > 0x10000000)','compat_ptr(getb.data32), getb.alloc32);'],
        'mmap-only-future-contiguous-allocation':['if (rp->mmap_active) {','mon_buff_area_alloc_contiguous','mon_buff_area_fill(rp, rp->b_in, fill_size);'],
        'readonly-map-not-exclusive-consumer':['if (vma->vm_flags & VM_WRITE)','vma->vm_flags &= ~VM_MAYWRITE;','mutex_unlock(&rp->fetch_lock);']}
    checks={}
    for label,needles in groups.items():
        checks[label]=[]
        for text in needles:
            assert text in source,(label,text)
            checks[label].append({'file':str(path.relative_to(ROOT)),'line':source[:source.index(text)].count('\n')+1,'text':text})
    begin=source.index('static int mon_bin_fetch('); end=source.index('return nevents;',begin)
    assert 'mon_buff_area_free' not in source[begin:end]
    h=(REF/'ioctl.h').read_text()
    for text in ('_IOC_SIZEBITS\t14','_IOC_DIRBITS\t2','_IOC_WRITE\t1U','_IOC_READ\t2U'):
        assert text in h,text
    checks['explicit-generic-ioctl-profile']={'file':str((REF/'ioctl.h').relative_to(ROOT)),
        'finding':'Architecture may override sizes/directions; caller word size distinct from producer kernel word size. No host inference.'}
    return {'checks':checks,'reference_hashes':hashes,'reference_commit':prior['reference_commit'],
            'arm_header_selection_verified':False,'kernel_or_device_executed':False,
            'read_only_mapping_proves_exclusive_access':False,'capture_complete':False}


if __name__=='__main__': print(json.dumps(inspect(),indent=2))
