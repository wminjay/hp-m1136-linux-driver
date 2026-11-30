"""Read-only artifact/lifecycle check after an actual owned management child."""
from contextlib import ExitStack
import hashlib
import json
import os
import stat
from tools.scan_capture_package import need,read


PRODUCT_EWS_PATHS = {
    'PRODUCT_CONFIG': b'/DevMgmt/ProductConfigDyn.xml',
    'PRODUCT_USAGE': b'/DevMgmt/ProductUsageDyn.xml',
}
PRODUCT_EWS_HEADERS = (
    b' HTTP/1.1\r\nHost: localhost:3910\r\nContent-Length: 0\r\n'
    b'User-Agent: m1136-readonly-research/1.0\r\nConnection: close\r\n\r\n'
)


def verify(output,stdout,stderr,wait,expected_plan,*,expected_ids=(1000,1000)):
    need(type(wait) is int and wait in (0,2) and stderr==b'' and len(stdout)<=65536,'owned management wait and receipt')
    external=json.loads(stdout)
    with ExitStack() as stack:
        fd=os.open(output,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(*expected_ids,0o700),'private management output')
        def take(name):return read(fd,name,1000000,0o600,owner=expected_ids[0],group=expected_ids[1])
        raw=take('manifest.json');need(hashlib.sha256(raw).hexdigest()==external['manifest_sha256'],'management manifest receipt')
        manifest=json.loads(raw);need(manifest['schema']=='m1136-scan-artifacts-v1' and len(manifest['files'])<=512 and
            set(os.listdir(fd))==set(manifest['files'])|{'manifest.json'},'bounded complete management inventory')
        files={}
        for name,fact in manifest['files'].items():
            data=take(name);need(len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'management artifact content')
            files[name]=data
    result=json.loads(files['result.json']);need(external==dict(result,manifest_sha256=hashlib.sha256(raw).hexdigest()) and
        result['plan']==expected_plan,'management child result binding')
    complete=result['result']=='management-complete-and-closed'
    queries = expected_plan['queries']
    need((complete and wait==0 and result['queries_completed']==len(queries) and result['error'] is None) or
         (not complete and wait==2 and result['result']=='management-incomplete'),'management outcome and exit')
    events=[json.loads(line) for line in files['events.jsonl'].splitlines()]
    need([e['sequence'] for e in events]==list(range(len(events))) and events[0]['event']=='management-begin' and
        events[-1]['event']=='result-candidate' and events[-1]['result']==result,'ordered management journal')
    lifetimes={};writes=[];responses={};current=None
    for event in events:
        if event['event']=='query-write-intent':
            current=event['name'];need(current not in responses,'no query resubmission');responses[current]=[]
        elif event['event']=='native-return':
            channel=event['channel'];items=lifetimes.setdefault(channel,[])
            need(channel in (0,1) and event['index']==len(items),'fixed management native order');items.append(event)
            facts=event['native'];op=event['operation']
            if op=='write':
                need(current is not None and len(writes)<len(queries) and channel==queries[len(writes)]['channel'],
                     'ordered write channel')
                request=files[current+'.request'];need(len(request)==queries[len(writes)]['request_bytes'],'request size')
                if current in PRODUCT_EWS_PATHS:
                    expected = b'GET ' + PRODUCT_EWS_PATHS[current] + PRODUCT_EWS_HEADERS
                    need(request == expected, 'fixed EWS request')
                writes.append(current)
                if complete:need(event['result']==0 and facts['native_rc']==0 and facts['count_known']==1 and
                                 facts['raw_count']==len(request),'complete confirmed OUT')
            elif op=='read':
                data=files[event['data_file']];need(current is not None,'read belongs to a query')
                known=facts['count_known']==1
                need((known and len(data)==facts['raw_count']) or (not known and not data),'native management IN count')
                responses[current].append(data)
                if complete:need(event['result']==0 and facts['native_rc']==0 and known,'complete confirmed IN')
    need(writes==[q['name'] for q in expected_plan['queries'][:len(writes)]],'fixed request order without resend')
    for name,parts in responses.items():need(b''.join(parts)==files[name+'.response'],'native and parsed response bytes')
    contexts=result['contexts'];need(len(contexts)==len(lifetimes) and len(lifetimes)<=2,'all native contexts accounted')
    for context in contexts:
        items=lifetimes[context['channel']];need(context['pending'] is False and context['closed'] is True and
            items[0]['operation']=='open' and sum(e['operation']=='open' for e in items)==1,'settled context')
        final=items[-1]['native']
        need(final['close_returned']==final['exit_returned']==1,'known native local close')
        if context['claimed']:
            need(items[-1]['operation']=='close' and items[-1]['result']==0 and context['released'] is True and
                final['release_attempted']==final['release_returned']==1 and final['release_rc']==0,'known interface release')
        else:
            need(len(items)==1 and items[0]['result']!=0,'failed open already cleaned')
            # An open can claim successfully and fail its later identity check.
            # Its public acquisition result is false, but native cleanup still
            # must account for that claimed interface.
            if final['claimed']==1:
                need(final['release_attempted']==final['release_returned']==1 and final['release_rc']==0,
                     'failed-open interface release')
    if complete:need(writes==[q['name'] for q in queries] and set(lifetimes)=={q['channel'] for q in queries},'all planned query exchanges')
    return dict(classification='management-normal' if complete else 'management-incomplete-locally-closed',
                queries_completed=result['queries_completed'],manifest_sha256=external['manifest_sha256'],file_count=len(files)+1)
