"""Independent raw-count/framing checks after the actual owned print child.

Allows restoration only for a known closed query-only attempt, or one fully
confirmed complete fixed job. Partial/unknown print writes never qualify.
"""
from contextlib import ExitStack
import hashlib
import json
import os
import re
import stat
from tools.scan_capture_package import need,read

UEL=b'\x1b%-12345X'
JOB='56fbe2914d36e44000657e32cee349e6f35051fcc24e8c2ef448eaf3bf6d1c67'
COLLATED='be44bb34e385d3ab0efe07640d2a26d388a993e8f6489c9f29d25420bb6fe69d'
CUPS_COLLATED='46b0d2a380fbcdbf350da34a1bb5109d2e401884506d3b5fd3e6f88c69677818'
REVIEWED={JOB:(2807,2,'two-copy'),COLLATED:(2483,6,'collated'),CUPS_COLLATED:(2483,6,'collated')}


def count_reply(data):
    found=[]
    for frame in data.replace(UEL,b'').split(b'\x0c')[:-1]:
        lines=frame.strip(b'\r\n\0 ').splitlines()
        if lines and lines[0]==b'@PJL INFO PAGECOUNT':
            match=re.fullmatch(rb'(?:PAGECOUNT\s*=\s*)?([0-9]+)',b'\n'.join(lines[1:]).strip())
            if match:found.append(int(match[1]))
    need(found and len(set(found))==1,'matching complete pagecount reply');return found[0]


def ready_reply(data):
    found=[]
    for frame in data.replace(UEL,b'').split(b'\x0c')[:-1]:
        lines=frame.strip(b'\r\n\0 ').splitlines()
        if not lines or lines[0]!=b'@PJL INFO STATUS':continue
        fields={}
        for line in lines[1:]:
            key,sep,value=line.partition(b'=');key=key.strip();value=value.strip()
            if sep and key in (b'CODE',b'ONLINE'):
                need(key not in fields or fields[key]==value,'conflicting status fields');fields[key]=value
        code=fields.get(b'CODE',b'')
        if re.fullmatch(rb'[0-9]+',code):found.append((int(code),fields.get(b'ONLINE')==b'TRUE'))
    need(found and len(set(found))==1 and found[0][0] in (10001,10407) and found[0][1] is True,'matching observed ready status')
    return found[0]


def verify(output,stdout,stderr,wait,expected_plan,*,expected_ids=(1000,1000)):
    need(type(wait) is int and wait in (0,2) and stderr==b'' and len(stdout)<=65536,'owned two-copy process receipt')
    external=json.loads(stdout)
    with ExitStack() as stack:
        fd=os.open(output,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(*expected_ids,0o700),'private two-copy output')
        def take(name):return read(fd,name,1000000,0o600,owner=expected_ids[0],group=expected_ids[1])
        raw=take('manifest.json');need(hashlib.sha256(raw).hexdigest()==external['manifest_sha256'],'two-copy manifest receipt')
        inventory=json.loads(raw);need(inventory['schema']=='m1136-scan-artifacts-v1' and len(inventory['files'])<=512 and
            set(os.listdir(fd))==set(inventory['files'])|{'manifest.json'},'bounded full two-copy inventory')
        files={}
        for name,fact in inventory['files'].items():
            data=take(name);need(len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'two-copy artifact bytes');files[name]=data
    result=json.loads(files['result.json']);need(external==dict(result,manifest_sha256=hashlib.sha256(raw).hexdigest()) and
        result['plan']==expected_plan and result['paper_verified'] is False,'two-copy result binding')
    digest=hashlib.sha256(files['job.bin']).hexdigest()
    need(digest in REVIEWED,'fixed copy job')
    job_bytes,count_delta,report_name=REVIEWED[digest]
    need(len(files['job.bin'])==job_bytes and expected_plan['job_sha256']==digest and
         expected_plan['job_bytes']==job_bytes and expected_plan['expected_counter_delta']==count_delta,'fixed copy job parameters')
    events=[json.loads(line) for line in files['events.jsonl'].splitlines()]
    need([e['sequence'] for e in events]==list(range(len(events))) and events[0]['event']=='print-test-begin' and
         events[-1]['event']=='result-candidate' and events[-1]['result']==result,'two-copy journal order')
    native=[];intents={};received={};job_writes=[];completed={}
    for event in events:
        if event['event']=='write-intent':
            phase=event['phase'];need(phase not in intents,'no write resubmission');intents[phase]=event
            if event['purpose']=='query':
                query=event['query'];need(query in ('STATUS','PAGECOUNT'),'fixed read query only')
                need(files[phase+'.request']==UEL+('@PJL INFO '+query+'\r\n').encode()+UEL,'exact fixed query bytes')
            else:need(phase=='job' and event['purpose']=='job' and event['bytes']==job_bytes and event['sha256']==digest,'one job intent')
        elif event['event']=='native-return':
            need(event['index']==len(native),'native event order');native.append(event)
            facts=event['native'];op=event['operation'];phase=event['phase']
            if op=='write':
                need(phase in intents and 'native_write' not in intents[phase],'one native write per intent');intents[phase]['native_write']=True
                if phase=='job':job_writes.append(event)
                else:need(event['result']==0 and facts['native_rc']==0 and facts['count_known']==1 and
                          facts['raw_count']==len(files[phase+'.request']),'known whole query OUT')
            elif op=='read':
                data=files[event['data_file']];known=facts['count_known']==1
                need((known and len(data)==facts['raw_count']) or (not known and not data),'native IN count')
                received.setdefault(phase,[]).append(data)
        elif event['event']=='query-complete':completed[event['phase']]=event
    for phase,parts in received.items():need(b''.join(parts)==files[phase+'.response'],'raw native/parsed response equality')
    context=result['context'];need(context['pending'] is False and context['closed'] is True and native and
        native[0]['operation']=='open','known native context')
    last=native[-1]['native'];need(last['close_returned']==last['exit_returned']==1,'known local close/exit')
    if context['claimed']:
        need(native[-1]['operation']=='close' and native[-1]['result']==0 and context['released'] is True and
             last['release_attempted']==last['release_returned']==1 and last['release_rc']==0,'known interface release')
    else:need(len(native)==1 and native[0]['result']!=0 and (not last['claimed'] or
         last['release_attempted']==last['release_returned']==1 and last['release_rc']==0),'closed failed native open')
    if 'job' in intents:
        need(list(intents)[:5]==['before-status-0','before-count-0','before-count-1','before-status-1','job'],
             'pre-job query/write order')
        need(len(job_writes)==1 and result['job_transfer']=='confirmed','print write must be fully known')
        event=job_writes[0];facts=event['native']
        need(event['result']==0 and facts['native_rc']==0 and facts['count_known']==1 and facts['raw_count']==job_bytes,'full fixed job confirmed once')
        need(count_reply(files['before-count-0.response'])==count_reply(files['before-count-1.response'])==result['before_count'],
             'stable pre-job counts')
        ready_reply(files['before-status-0.response']);ready_reply(files['before-status-1.response'])
    else:need(not job_writes and result['job_transfer']=='not-started','known query-only outcome')
    normal=result['result']==report_name+'-counter-confirmed'
    need((normal and wait==0 and result['error'] is None and result['counter_confirmed'] is True) or
         (not normal and wait==2 and result['result']==report_name+'-test-incomplete'),'print outcome/actual wait')
    if normal:
        need(job_writes and result['counter_delta']==count_delta and result['after_count']==result['before_count']+count_delta and
             result['observations'],'reported fixed count increment')
        last_observation=result['observations'][-1];phase='after-count-%02d'%last_observation['index']
        need(count_reply(files[phase+'.response'])==last_observation['count']==result['after_count'] and
             result['status']['online'] is True and result['status']['status_code'] in (10001,10407),'raw after-count and ready observation')
        need(ready_reply(files[phase.replace('count','status')+'.response'])==
             (result['status']['status_code'],result['status']['online']),'raw final ready status')
    return dict(classification=report_name+'-device-counter-confirmed' if normal else 'whole-fixed-job-closed-counter-unconfirmed' if job_writes else 'query-only-closed',
        job_bytes_confirmed=job_bytes if job_writes else 0,counter_delta=result['counter_delta'],paper_verified=False,
        manifest_sha256=external['manifest_sha256'],file_count=len(files)+1)
