#!/usr/bin/env python3
"""Static, pinned Linux v6.1 netlink/uevent checks. No sockets/devices/network."""
import base64
import hashlib
import json
from pathlib import Path
from inspect_usbmon_contract import inspect as inspect_usbmon

ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/'analysis/reference-source/linux-6.1-capture-boundary'
COMMIT='830b3c68c1fb1e9176028d02ef86f3cf76aa2476a'


def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def inspect():
    old=inspect_usbmon(); path=REF/'manifest.json'; m=json.loads(path.read_text()); assert m['commit']==COMMIT
    for name,h in m['sha256'].items(): assert digest(ROOT/name)==h,name
    for name in ('kobject_uevent.c','af_netlink.c','netlink.h'):
        reply=json.loads((REF/(name+'.response.json')).read_text())
        data=base64.b64decode(reply['content'].replace('\n',''),validate=True)
        assert data==(REF/name).read_bytes() and len(data)==reply['size']
        assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==reply['sha']
    files={n:(REF/n).read_text() for n in ('kobject_uevent.c','af_netlink.c','netlink.h')}
    needles={
        'uevent-format-sequence':('kobject_uevent.c',['sprintf(scratch, "%s@%s", action_string, devpath);','"SEQNUM=%llu", ++uevent_seqnum']),
        'receiver-must-handle-loss':('kobject_uevent.c',['/* ENOBUFS should be handled in userspace */']),
        'namespace-filtering':('kobject_uevent.c',['uevent_net_broadcast_tagged','uevent_net_broadcast_untagged']),
        'port-zero-not-authentication':('kobject_uevent.c',['NETLINK_CB(skbc).portid = 0;','netlink_ns_capable(skb, net->user_ns, CAP_SYS_ADMIN)']),
        'receive-truncation':('af_netlink.c',['msg->msg_flags |= MSG_TRUNC;','copied = len;']),
        'error-suppression-option':('af_netlink.c',['NETLINK_F_RECV_NO_ENOBUFS','sk->sk_err = ENOBUFS;','atomic_inc(&sk->sk_drops);']),
        'credentials-not-merely-port':('af_netlink.c',['scm.creds = *NETLINK_CREDS(skb);','scm_recv(sock, msg, &scm, flags);'])}
    checks={}
    for label,(name,parts) in needles.items():
        source=files[name]; checks[label]=[]
        for needle in parts:
            assert needle in source,(label,needle)
            i=source.index(needle); checks[label].append({'file':name,'line':source[:i].count('\n')+1,'text':needle})
    source=files['af_netlink.c']; begin=source.index('static int netlink_recvmsg('); end=source.index('static void netlink_data_ready',begin)
    body=source[begin:end]
    assert 'SO_RXQ_OVFL' not in body and 'sock_recv_cmsgs' not in body
    checks['no-generic-udp-overflow-cmsg']={'file':'af_netlink.c','start_line':source[:begin].count('\n')+1,
        'finding':'Reviewed recvmsg path emits pktinfo/nsid/SCM as configured, not the generic UDP SO_RXQ_OVFL counter; do not fabricate zero'}
    refs={**old['reference_hashes'],**m['sha256'],str(path.relative_to(ROOT)):digest(path)}
    return {'reference_commit':COMMIT,'checks':checks,'reference_hashes':refs,'kernel_executed':False,
            'installed_kernel_verified':False,'port_zero_is_not_authentication':True,'capture_completeness_proved':False}


if __name__=='__main__': print(json.dumps(inspect(),indent=2))
