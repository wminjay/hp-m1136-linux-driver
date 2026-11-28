# SPDX-License-Identifier: GPL-2.0-or-later
"""One fixed set of read queries, retaining each intent and native return.

No PJL SET, scan command, reset, interrupt endpoint read or retry. A settled
failed query may be locally closed; a lost native return keeps its context.
"""
import time
from .management_protocol import PJL_NAMES,PJL_REQUESTS,CONSUMABLES_REQUEST,pjl_reply,consumables_reply
from .scanner_capture_files import CaptureFiles

QUERIES=tuple((name,0,PJL_REQUESTS[name]) for name in PJL_NAMES)+(('CONSUMABLES',1,CONSUMABLES_REQUEST),)


def plan():
    return dict(schema='m1136-management-read-v1',queries=[dict(name=n,channel=c,request_bytes=len(p)) for n,c,p in QUERIES],
                per_query_seconds=30,read_bytes=4096,read_calls=32,response_bytes=65536,write_retries=0)


def run(output,factory,*,clock=time.monotonic,stop=lambda:False):
    values={};contexts=[];error=None
    with CaptureFiles(output) as files:
        files.event('management-begin',plan=plan())
        backend=None;handle=None;recorded=0;current_channel=None;context=None
        def flush():
            nonlocal recorded
            if backend is None:return
            for entry in backend.history[recorded:]:
                name=None
                if entry.operation=='read':
                    name='native-%d-%03d.bin'%(current_channel,recorded);files.put(name,entry.data)
                files.event('native-return',channel=current_channel,index=recorded,operation=entry.operation,
                    result=entry.result,native=entry.native,data_file=name)
                recorded+=1
        def close():
            nonlocal backend,handle
            if backend is None:return
            if handle is not None and not backend.possibly_inflight and not backend.closed:
                files.event('close-intent',channel=current_channel)
                try:
                    closed=backend.close(handle,5000);context['released']=closed.released
                    if not closed.released:raise RuntimeError('Native release not confirmed')
                finally:flush()
            context.update(pending=backend.possibly_inflight,closed=backend.closed)
            if context['pending'] or not context['closed']:raise RuntimeError('Unresolved native context')
            backend=None;handle=None
        try:
            for name,channel,request in QUERIES:
                if stop():raise RuntimeError('Stopped before next read query')
                if current_channel!=channel:
                    close();current_channel=channel;recorded=0
                    context=dict(channel=channel,claimed=False,released=False,pending=False,closed=False);contexts.append(context)
                    backend=factory(channel);files.event('open-intent',channel=channel)
                    try:claimed=backend.claim(5000)
                    finally:flush()
                    handle=claimed.handle;context['claimed']=claimed.acquired
                    if not claimed.acquired or not claimed.settled or claimed.error or handle is None:
                        raise RuntimeError('Native interface claim failed')
                files.put(name+'.request',request);files.event('query-write-intent',name=name,channel=channel)
                data=bytearray();parsed=None
                try:
                    try:written=backend.write(handle,request,5000)
                    finally:flush()
                    if written.error or written.count!=len(request):raise RuntimeError('Query OUT not fully confirmed')
                    deadline=clock()+30
                    for index in range(32):
                        if stop() or clock()>=deadline:raise RuntimeError('Query read stopped or deadline elapsed')
                        files.event('query-read-intent',name=name,index=index)
                        try:read=backend.read(handle,4096,5000)
                        finally:flush()
                        data.extend(read.data)
                        if len(data)>65536:raise RuntimeError('Query response byte budget')
                        if read.error:raise RuntimeError('Query IN returned a native error')
                        parsed=consumables_reply(bytes(data)) if name=='CONSUMABLES' else pjl_reply(name,bytes(data))
                        if parsed is not None:break
                    if parsed is None:raise RuntimeError('Query read call budget')
                    values[name]=parsed;files.event('query-complete',name=name,response_bytes=len(data),value=parsed)
                finally:files.put(name+'.response',bytes(data))
            close()
        except BaseException as exc:
            error=dict(type=type(exc).__name__,reason=str(exc)[:256])
            try:close()
            except BaseException as cleanup:
                error['cleanup']=dict(type=type(cleanup).__name__,reason=str(cleanup)[:256])
        # Unsettled native buffers remain retained by the backend module until
        # process exit. No cleanup or automatic retry is inferred here.
        if backend is not None:
            context.update(pending=backend.possibly_inflight,closed=backend.closed)
        complete=error is None and len(values)==5
        result=dict(result='management-complete-and-closed' if complete else 'management-incomplete',
            values=values,contexts=contexts,error=error,queries_completed=len(values),plan=plan())
        receipt=files.finish(result)
    result['manifest_sha256']=receipt['sha256']
    return result
