"""Read-only artifact/lifecycle check after an actual owned management child."""
from contextlib import ExitStack
import hashlib
import json
import os
import stat
from driver_reimplementation import management_protocol as protocol
from tools.scan_capture_package import encoded,need,read


EWS_QUERIES = {
    'CONSUMABLES': (b'/DevMgmt/ConsumableConfigDyn.xml', protocol.consumables_reply),
    'PRODUCT_CONFIG': (b'/DevMgmt/ProductConfigDyn.xml', protocol.product_config_reply),
    'PRODUCT_USAGE': (b'/DevMgmt/ProductUsageDyn.xml', protocol.product_usage_reply),
    'PRODUCT_STATUS': (b'/DevMgmt/ProductStatusDyn.xml', protocol.product_status_reply),
    'MEDIA_HANDLING': (b'/DevMgmt/MediaHandlingDyn.xml', protocol.media_handling_reply),
    'MEDIA_DETAILS': (b'/DevMgmt/MediaHandlingDyn.xml', protocol.media_details_reply),
    'DISCOVERY_TREE': (b'/DevMgmt/DiscoveryTree.xml', protocol.discovery_tree_reply),
    'SCANNER_STATUS': (b'/DevMgmt/ScannerStatusDyn.xml', protocol.scanner_status_reply),
}
EWS_HEADERS = (
    b' HTTP/1.1\r\nHost: localhost:3910\r\nContent-Length: 0\r\n'
    b'User-Agent: m1136-readonly-research/1.0\r\nConnection: close\r\n\r\n'
)
PROFILE_QUERIES = {
    'm1136-management-read-v1': ('POWERSAVETIME', 'INACTIVEOFFTIME', 'STATUS', 'PAGECOUNT', 'CONSUMABLES'),
    'm1136-management-printer-status-v1': ('STATUS',),
    **{'m1136-management-' + name.lower().replace('_', '-') + '-v1': (name,)
       for name in EWS_QUERIES if name != 'CONSUMABLES'},
}


def fixed_exchange(schema, name):
    if name in EWS_QUERIES:
        path, reader = EWS_QUERIES[name]
        return 1, b'GET ' + path + EWS_HEADERS, reader
    if schema == 'm1136-management-printer-status-v1':
        return 0, protocol.PJL_REQUESTS[name], protocol.printer_status_reply
    return 0, protocol.PJL_REQUESTS[name], lambda raw: protocol.pjl_reply(name, raw)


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
    schema = expected_plan['schema']
    names = PROFILE_QUERIES.get(schema)
    need(names is not None and len(queries) == len(names), 'known fixed management plan')
    exchanges = {name: fixed_exchange(schema, name) for name in names}
    need(queries == [dict(name=name, channel=exchanges[name][0], request_bytes=len(exchanges[name][1]))
                     for name in names], 'fixed management query descriptors')
    need((complete and wait==0 and result['queries_completed']==len(queries) and result['error'] is None) or
         (not complete and wait==2 and result['result']=='management-incomplete'),'management outcome and exit')
    events=[json.loads(line) for line in files['events.jsonl'].splitlines()]
    need([e['sequence'] for e in events]==list(range(len(events))) and events[0]['event']=='management-begin' and
        encoded(events[0]['plan']) == encoded(expected_plan) and
        events[-1]['event']=='result-candidate' and events[-1]['result']==result,'ordered management journal')
    lifetimes={};writes=[];responses={};readable={};completed={};current=None
    for event in events:
        if event['event']=='query-write-intent':
            need(len(responses) < len(names) and event['name'] == names[len(responses)] and
                 len(completed) == len(responses), 'fixed query intent order without resend')
            current=event['name'];responses[current]=[]
            expected_channel, expected_request, _ = exchanges[current]
            need(event['channel'] == expected_channel and files[current+'.request'] == expected_request,
                 'fixed EWS request bytes' if expected_channel == 1 else 'fixed PJL request bytes')
        elif event['event']=='native-return':
            channel=event['channel'];items=lifetimes.setdefault(channel,[])
            need(channel in (0,1) and event['index']==len(items),'fixed management native order');items.append(event)
            facts=event['native'];op=event['operation']
            if op=='write':
                need(current is not None and current not in completed and current not in readable and
                     len(writes)<len(queries) and channel==queries[len(writes)]['channel'],
                     'ordered write channel')
                writes.append(current)
                readable[current] = (event['result']==0 and facts['native_rc']==0 and facts['count_known']==1 and
                                     facts['raw_count']==len(exchanges[current][1]))
            elif op=='read':
                need(current in readable and current not in completed and channel==exchanges[current][0],
                     'read belongs to the current written query')
                data=files[event['data_file']]
                known=facts['count_known']==1
                need((known and len(data)==facts['raw_count']) or (not known and not data),'native management IN count')
                responses[current].append(data)
                readable[current] &= event['result']==0 and facts['native_rc']==0 and known
        elif event['event'] == 'query-complete':
            need(current in readable and readable[current] and event['name'] == current and
                 current not in completed, 'completed query requires confirmed OUT and IN')
            response = b''.join(responses[current])
            parsed = exchanges[current][2](response)
            need(parsed is not None and event['response_bytes'] == len(response) and
                 encoded(event['value']) == encoded(parsed), 'query value does not match raw response')
            completed[current] = parsed
    need(writes==[q['name'] for q in expected_plan['queries'][:len(writes)]],'fixed request order without resend')
    for name,parts in responses.items():need(b''.join(parts)==files[name+'.response'],'native and parsed response bytes')
    need(result['queries_completed'] == len(completed) and encoded(result['values']) == encoded(completed),
         'management values do not match verified raw responses')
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
