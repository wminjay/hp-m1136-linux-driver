"""Require exact GET/LOCK/SET/RELEASE evidence before restoring services."""
import json,os,struct
from contextlib import ExitStack
from tools.scan_capture_package import read,need
from tools.scan_capture_verify import verify as verify_capture


def verify(output,stdout,stderr,wait,plan,*,expected_ids=(1000,1000)):
    checked=verify_capture(output,stdout,stderr,wait,plan,expected_ids=expected_ids)
    external=json.loads(stdout)
    if checked['classification']=='known-settings-changed-before-lock':
        need(external.get('configuration_only') is True and external.get('configuration_complete') is False and
             external.get('guarded_segment_counts')==[1],'configuration stopped before LOCK')
        return dict(checked,set_acknowledged=False,start_sent=False,protocol_released=False)
    need(wait==130 and external.get('configuration_only') is True and external.get('configuration_complete') is True and
         external.get('scan_may_have_started') is False and external.get('guarded_segment_counts')==[1,4],
         'configuration-only cancelled process')
    with ExitStack() as stack:
        fd=os.open(output,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        def take(name):return read(fd,name,1024*1024,0o600,owner=expected_ids[0],group=expected_ids[1])
        events=[json.loads(line) for line in take('events.jsonl').splitlines()];commands=[];replies=[]
        for event in events:
            if event['event'] in ('command-intent','frame-return'):
                data=take(event['file']);h=struct.unpack('>8I',data[:32]);need(h[0]==0x41535001 and h[4]==0 and h[5]==len(data)-32,'configuration frame')
                (commands if event['event']=='command-intent' else replies).append((h[1],data[32:]))
        need([op for op,payload in commands]==[0,7,1] and replies==[(0,b''),(7,b''),(1,b'')],
             'exact no-START commands and acknowledgements')
        need(commands[0][1]==commands[2][1]==b'' and commands[1][1]==take('requested-settings.bin') and
             len(commands[1][1])==100,'configuration payload')
        need(not any(n.endswith(('.pgm','.partial')) for n in os.listdir(fd)),'no image artifact')
    return dict(checked,classification='known-settings-acknowledged-released-without-start',
                set_acknowledged=True,start_sent=False,protocol_released=True)
