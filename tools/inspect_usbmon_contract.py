#!/usr/bin/env python3
"""Check pinned, downloaded Linux usbmon source bytes. No network or devices."""
import base64
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/'analysis/reference-source/linux-6.1-usbmon'
COMMIT='830b3c68c1fb1e9176028d02ef86f3cf76aa2476a'


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect():
    manifest=REFERENCE/'manifest.json'; m=json.loads(manifest.read_text()); assert m['commit']==COMMIT
    for name,h in m['sha256'].items(): assert digest(ROOT/name)==h,name
    for name in ('mon_bin.c','COPYING','GPL-2.0'):
        info=json.loads((REFERENCE/(name+'.response.json')).read_text())
        data=base64.b64decode(info['content'].replace('\n',''),validate=True)
        assert data==(REFERENCE/name).read_bytes() and len(data)==info['size']
        assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==info['sha']
    source=(REFERENCE/'mon_bin.c').read_text(); doc=(REFERENCE/'usbmon.rst').read_text()
    snippets={
        '64-vs-48-byte-api':('#define PKT_SZ_API0 48','#define PKT_SZ_API1 64'),
        'native-fixed-fields-and-compat-pointers':('struct mon_bin_hdr {','s64 ts_sec;','struct mon_bin_get32 {','u32 hdr32;'),
        'kernel-capture-truncation':('if (length >= rp->b_size/5)','length = rp->b_size/5;'),
        'getx-user-buffer-truncation':('step_len = min(ep->len_cap, nbytes);','mon_buff_area_free(rp, PKT_SIZE + ep->len_cap);'),
        'stats-deltas-reset-before-copy':('ndropped = rp->cnt_lost;','rp->cnt_lost = 0;','put_user(ndropped, &sp->dropped)'),
        'error-event-loss-not-counted':('static void mon_bin_error','/* Not incrementing cnt_lost. Just because. */'),
        'error-event-length-is-zero-initialization':("ep->type = 'E';","ep->flag_data = 'E';"),
        'iso-descriptors-in-captured-length':('ep->len_cap = length + lendesc;','mon_bin_collate_isodesc'),
        'filler-body-not-initialized':('memset(ep, 0, PKT_SIZE);',"ep->type = '@';",'ep->len_cap = size - PKT_SIZE;'),
        'wallclock-not-monotonic-order':('ktime_get_real_ts64(&ts);','ep->ts_sec = ts.tv_sec;','ep->ts_usec = ts.tv_nsec / NSEC_PER_USEC;')}
    found={}
    for label,items in snippets.items():
        evidence=[]
        for needle in items:
            assert needle in source,(label,needle)
            start=source.index(needle); evidence.append({'line':source[:start].count('\n')+1,'text':needle})
        found[label]=evidence
    assert '64 total length' in doc and 'only returns first 48 bytes' in doc
    assert 'lost since the last call' in doc and 'may not correspond to bus transactions precisely' in doc
    references={**m['sha256'],str(manifest.relative_to(ROOT)):digest(manifest)}
    return {'reference_commit':COMMIT,'reference_version':'Linux v6.1; installed Pi kernel NOT verified',
            'checks':found,'reference_hashes':references,'counter_zero_is_not_completeness_proof':True,
            'kernel_code_executed':False,'tag_signature_verified':False}


if __name__=='__main__': print(json.dumps(inspect(),indent=2))
