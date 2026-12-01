# SPDX-License-Identifier: GPL-2.0-or-later
"""One fixed set of read queries, retaining each intent and native return.

No PJL SET, scan command, reset, interrupt endpoint read or retry. A settled
failed query may be locally closed; a lost native return keeps its context.
"""
import time
from .management_protocol import (PJL_NAMES,PJL_REQUESTS,CONSUMABLES_REQUEST,PRODUCT_STATUS_REQUEST,PRODUCT_CONFIG_REQUEST,
                                  PRODUCT_USAGE_REQUEST,
                                  MEDIA_HANDLING_REQUEST,DISCOVERY_TREE_REQUEST,SCANNER_STATUS_REQUEST,
                                  pjl_reply,printer_status_reply,consumables_reply,product_status_reply,media_handling_reply,
                                  discovery_tree_reply,scanner_status_reply,product_config_reply,product_usage_reply,
                                  media_details_reply)
from .scanner_capture_files import CaptureFiles

QUERIES=tuple((name,0,PJL_REQUESTS[name]) for name in PJL_NAMES)+(('CONSUMABLES',1,CONSUMABLES_REQUEST),)
PRINTER_STATUS_QUERIES=(('STATUS',0,PJL_REQUESTS['STATUS']),)
PRODUCT_STATUS_QUERIES=(('PRODUCT_STATUS',1,PRODUCT_STATUS_REQUEST),)
PRODUCT_CONFIG_QUERIES=(('PRODUCT_CONFIG',1,PRODUCT_CONFIG_REQUEST),)
PRODUCT_USAGE_QUERIES=(('PRODUCT_USAGE',1,PRODUCT_USAGE_REQUEST),)
MEDIA_HANDLING_QUERIES=(('MEDIA_HANDLING',1,MEDIA_HANDLING_REQUEST),)
MEDIA_DETAILS_QUERIES=(('MEDIA_DETAILS',1,MEDIA_HANDLING_REQUEST),)
DISCOVERY_TREE_QUERIES=(('DISCOVERY_TREE',1,DISCOVERY_TREE_REQUEST),)
SCANNER_STATUS_QUERIES=(('SCANNER_STATUS',1,SCANNER_STATUS_REQUEST),)
EWS_READERS={'CONSUMABLES':consumables_reply,'PRODUCT_STATUS':product_status_reply,
             'PRODUCT_CONFIG':product_config_reply,'PRODUCT_USAGE':product_usage_reply,
             'MEDIA_HANDLING':media_handling_reply,'MEDIA_DETAILS':media_details_reply,'DISCOVERY_TREE':discovery_tree_reply,
             'SCANNER_STATUS':scanner_status_reply}


def _profile(product_status, media_handling, discovery_tree, scanner_status, printer_status, product_config, product_usage,
             media_details):
    if sum((product_status, media_handling, discovery_tree, scanner_status, printer_status, product_config, product_usage,
            media_details)) > 1:
        raise ValueError('Choose at most one optional management endpoint')
    if printer_status:
        return 'm1136-management-printer-status-v1', PRINTER_STATUS_QUERIES
    if product_status:
        return 'm1136-management-product-status-v1', PRODUCT_STATUS_QUERIES
    if product_config:
        return 'm1136-management-product-config-v1', PRODUCT_CONFIG_QUERIES
    if product_usage:
        return 'm1136-management-product-usage-v1', PRODUCT_USAGE_QUERIES
    if media_handling:
        return 'm1136-management-media-handling-v1', MEDIA_HANDLING_QUERIES
    if media_details:
        return 'm1136-management-media-details-v1', MEDIA_DETAILS_QUERIES
    if discovery_tree:
        return 'm1136-management-discovery-tree-v1', DISCOVERY_TREE_QUERIES
    if scanner_status:
        return 'm1136-management-scanner-status-v1', SCANNER_STATUS_QUERIES
    return 'm1136-management-read-v1', QUERIES


def plan(*, product_status=False, media_handling=False, discovery_tree=False, scanner_status=False, printer_status=False,
         product_config=False, product_usage=False, media_details=False):
    schema, queries = _profile(product_status, media_handling, discovery_tree, scanner_status, printer_status,
                               product_config, product_usage, media_details)
    return dict(schema=schema,queries=[dict(name=n,channel=c,request_bytes=len(p)) for n,c,p in queries],
                per_query_seconds=30,read_bytes=4096,read_calls=32,response_bytes=65536,write_retries=0)


def run(output,factory,*,clock=time.monotonic,stop=lambda:False,begin=lambda:None,product_status=False,media_handling=False,
        discovery_tree=False,scanner_status=False,printer_status=False,product_config=False,product_usage=False,
        media_details=False):
    values={};contexts=[];error=None
    outstanding=False
    _, queries = _profile(product_status, media_handling, discovery_tree, scanner_status, printer_status,
                          product_config, product_usage, media_details)
    planned = plan(product_status=product_status,media_handling=media_handling,discovery_tree=discovery_tree,
                   scanner_status=scanner_status,printer_status=printer_status,product_config=product_config,
                   product_usage=product_usage,media_details=media_details)
    with CaptureFiles(output) as files:
        files.event('management-begin',plan=planned)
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
                    closed=backend.close(handle,5000)
                    context['released']=closed.settled and closed.released is True and closed.error is None
                    if not context['released']:raise RuntimeError('Native release not confirmed')
                finally:flush()
            context.update(pending=backend.possibly_inflight,closed=backend.closed)
            if context['pending'] or not context['closed']:raise RuntimeError('Unresolved native context')
            backend=None;handle=None
        try:
            for name,channel,request in queries:
                if stop():raise RuntimeError('Stopped before next read query')
                if current_channel!=channel:
                    close();current_channel=channel;recorded=0
                    context=dict(channel=channel,claimed=False,released=False,pending=False,closed=False);contexts.append(context)
                    backend=factory(channel);files.event('open-intent',channel=channel)
                    begin()
                    try:claimed=backend.claim(5000)
                    finally:flush()
                    handle=claimed.handle;context['claimed']=claimed.acquired
                    if not claimed.acquired or not claimed.settled or claimed.error or handle is None:
                        context['released']=claimed.settled and backend.failed_claim_released
                        raise RuntimeError('Native interface claim failed')
                else:
                    begin()
                files.put(name+'.request',request);files.event('query-write-intent',name=name,channel=channel)
                outstanding=True
                data=bytearray();parsed=None
                try:
                    try:written=backend.write(handle,request,5000)
                    finally:flush()
                    if not written.settled or written.error or written.count!=len(request):
                        raise RuntimeError('Query OUT not fully confirmed')
                    deadline=clock()+30
                    for index in range(32):
                        if stop() or clock()>=deadline:raise RuntimeError('Query read stopped or deadline elapsed')
                        files.event('query-read-intent',name=name,index=index)
                        try:read=backend.read(handle,4096,5000)
                        finally:flush()
                        data.extend(read.data)
                        if len(data)>65536:raise RuntimeError('Query response byte budget')
                        if not read.settled or read.error:raise RuntimeError('Query IN was not confirmed')
                        if printer_status:
                            parsed=printer_status_reply(bytes(data))
                        elif channel==1:
                            parsed=EWS_READERS[name](bytes(data))
                        else:
                            parsed=pjl_reply(name,bytes(data))
                        if parsed is not None:break
                    if parsed is None:raise RuntimeError('Query read call budget')
                    outstanding=False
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
        complete=error is None and len(values)==len(queries)
        usb_settled=not outstanding and all(context['closed'] and context['released'] and not context['pending']
                                           for context in contexts)
        result=dict(result='management-complete-and-closed' if complete else 'management-incomplete',
            values=values,contexts=contexts,error=error,queries_completed=len(values),plan=planned,usb_settled=usb_settled)
        receipt=files.finish(result)
    result['manifest_sha256']=receipt['sha256']
    return result
