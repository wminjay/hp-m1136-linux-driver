# SPDX-License-Identifier: GPL-2.0-or-later
"""Require exact GET/LOCK/SET/RELEASE evidence before restoring services."""
import json,os,struct
from contextlib import ExitStack
from driver_reimplementation.scanner_capture_profile import CONFIGURATIONS_1200
from tools.scan_capture_package import read,need
from tools.scan_capture_verify import verify as verify_capture
from tools.scan_capture_verify import verify_evidence as verify_capture_evidence


def verify(output,stdout,stderr,wait,plan,*,expected_ids=(1000,1000)):
    checked=verify_capture(output,stdout,stderr,wait,plan,expected_ids=expected_ids,configuration_only=True)
    return _verify_configuration(output,json.loads(stdout),plan,checked,expected_ids)


def verify_evidence(output,result,plan,*,expected_ids,archive_fd=None):
    checked=verify_capture_evidence(output,result,plan,expected_ids=expected_ids,configuration_only=True,
                                    archive_fd=archive_fd)
    return _verify_configuration(output,result,plan,checked,expected_ids,archive_fd=archive_fd)


def _verify_configuration(output,external,plan,checked,expected_ids,*,archive_fd=None):
    changed=checked['classification']=='known-settings-changed-before-lock'
    exact=plan.get('profile') in CONFIGURATIONS_1200
    if changed:
        need(external.get('configuration_only') is True and external.get('configuration_complete') is False and
             external.get('guarded_segment_counts')==[1],'configuration stopped before LOCK')
    else:
        need(checked['classification']=='known-scan-cancelled' and
             external.get('configuration_only') is True and external.get('configuration_complete') is True and
             external.get('scan_may_have_started') is False and external.get('guarded_segment_counts')==[1,4],
             'configuration-only cancelled process')
    with ExitStack() as stack:
        fd=(os.open(output,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
            if archive_fd is None else os.dup(archive_fd));stack.callback(os.close,fd)
        def take(name):return read(fd,name,1024*1024,0o600,owner=expected_ids[0],group=expected_ids[1])
        def header(operation,size=0):
            return struct.pack('>8I',0x41535001,operation,0,0,0,size,0,0)
        if exact:
            need(take('query-command.bin')==header(6) and
                 take('query-reply.bin')==header(6,100)+take('device-settings.bin'),
                 'exact 1200 dpi GET command and reply')
        need(not any(n.endswith(('.pgm','.ppm','.partial')) for n in os.listdir(fd)),'no image artifact')
        if changed:
            return dict(checked,set_acknowledged=False,start_sent=False,protocol_released=False)
        events=[json.loads(line) for line in take('events.jsonl').splitlines()];commands=[];replies=[]
        for event in events:
            if event['event'] in ('command-intent','frame-return'):
                data=take(event['file']);h=struct.unpack('>8I',data[:32]);need(h[0]==0x41535001 and h[4]==0 and h[5]==len(data)-32,'configuration frame')
                (commands if event['event']=='command-intent' else replies).append((h[1],data[32:]))
        need([op for op,payload in commands]==[0,7,1] and replies==[(0,b''),(7,b''),(1,b'')],
             'exact no-START commands and acknowledgements')
        need(commands[0][1]==commands[2][1]==b'' and commands[1][1]==take('requested-settings.bin') and
             len(commands[1][1])==100,'configuration payload')
        if exact:
            out=[take(event['file']) for event in events if event['event']=='command-intent']
            acknowledgements=[take(event['file']) for event in events if event['event']=='frame-return']
            need(out==[header(0),header(7,100)+take('requested-settings.bin'),header(1)] and
                 acknowledgements==[header(0),header(7),header(1)],'exact 1200 dpi configuration wire sequence')
    return dict(checked,classification='known-settings-acknowledged-released-without-start',
                set_acknowledged=True,start_sent=False,protocol_released=True)
