# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed synthetic copy jobs with bounded counter queries.

Only the pinned job can be sent, once. Native failures never resume/replay it.
Counter/ready observations are device reports, not a physical image inspection.
"""
import hashlib
import time
from .management_protocol import PJL_REQUESTS,pjl_reply
from .scanner_capture_files import CaptureFiles

JOB_SHA256='56fbe2914d36e44000657e32cee349e6f35051fcc24e8c2ef448eaf3bf6d1c67'
JOB_BYTES=2807
COLLATED_SHA256='be44bb34e385d3ab0efe07640d2a26d388a993e8f6489c9f29d25420bb6fe69d'
CUPS_COLLATED_SHA256='46b0d2a380fbcdbf350da34a1bb5109d2e401884506d3b5fd3e6f88c69677818'
COLLATED_BYTES=2483
READY_CODES=(10001,10407)


def plan(job):
    if type(job) is not bytes or len(job) not in (JOB_BYTES,COLLATED_BYTES):
        raise ValueError('Reviewed synthetic copy job required')
    digest=hashlib.sha256(job).hexdigest()
    if len(job)==COLLATED_BYTES and digest in (COLLATED_SHA256,CUPS_COLLATED_SHA256):
        return dict(schema='m1136-fixed-collated-test-v1',job_sha256=digest,job_bytes=len(job),
            logical_pages=3,device_copies_per_page=1,expected_counter_delta=6,job_attempts=1,
            max_polls=60,monitor_seconds=120,ready_codes=list(READY_CODES),paper_verified=False)
    if len(job)!=JOB_BYTES or digest!=JOB_SHA256:
        raise ValueError('Reviewed synthetic copy job required')
    return dict(schema='m1136-fixed-two-copy-test-v1',job_sha256=JOB_SHA256,job_bytes=JOB_BYTES,
        logical_pages=1,device_copies_per_page=2,expected_counter_delta=2,job_attempts=1,
        max_polls=30,monitor_seconds=90,ready_codes=list(READY_CODES),paper_verified=False)


def run(output,job,factory,*,clock=time.monotonic,sleep=time.sleep,stop=lambda:False):
    prepared=plan(job);backend=None;handle=None;recorded=0;phase='open'
    count_delta=prepared['expected_counter_delta']
    report_name='two-copy' if count_delta==2 else 'collated'
    context=dict(claimed=False,released=False,pending=False,closed=False)
    transfer='not-started';before=None;after=None;status=None;observations=[];error=None;counter_confirmed=False
    with CaptureFiles(output) as files:
        files.put('job.bin',job);files.event('print-test-begin',plan=prepared)
        def flush():
            nonlocal recorded
            if backend is None:return
            for entry in backend.history[recorded:]:
                name=None
                if entry.operation=='read':
                    name='native-%03d.bin'%recorded;files.put(name,entry.data)
                files.event('native-return',index=recorded,phase=phase,operation=entry.operation,
                    result=entry.result,native=entry.native,data_file=name);recorded+=1
        def exchange(label,name):
            nonlocal phase
            if stop():raise RuntimeError('Stopped before next status query')
            phase=label;request=PJL_REQUESTS[name];data=bytearray()
            files.put(label+'.request',request);files.event('write-intent',phase=label,purpose='query',query=name)
            try:
                try:written=backend.write(handle,request,5000)
                finally:flush()
                if not written.settled or written.error or written.count!=len(request):raise RuntimeError('Query OUT not fully confirmed')
                deadline=clock()+10
                for index in range(32):
                    if stop() or clock()>=deadline:raise RuntimeError('Query stopped or deadline elapsed')
                    files.event('read-intent',phase=label,index=index)
                    try:read=backend.read(handle,4096,3000)
                    finally:flush()
                    data.extend(read.data)
                    if len(data)>16384:raise RuntimeError('PJL byte budget')
                    if not read.settled or read.error:raise RuntimeError('Query IN returned error')
                    parsed=pjl_reply(name,bytes(data))
                    if parsed is not None:
                        files.event('query-complete',phase=label,query=name,value=parsed);return parsed
                raise RuntimeError('Query read-call budget')
            finally:files.put(label+'.response',bytes(data))
        def ready(value):return value['online'] is True and value['status_code'] in READY_CODES
        try:
            if stop():raise RuntimeError('Stopped before native open')
            backend=factory();files.event('open-intent')
            try:claimed=backend.claim(5000)
            finally:flush()
            handle=claimed.handle;context['claimed']=claimed.acquired
            if not claimed.acquired or not claimed.settled or claimed.error or handle is None:raise RuntimeError('Native claim failed')
            status=exchange('before-status-0','STATUS')
            if not ready(status):raise RuntimeError('Pre-job status outside observed ready profile')
            before=exchange('before-count-0','PAGECOUNT')['value'];sleep(1)
            if exchange('before-count-1','PAGECOUNT')['value']!=before:raise RuntimeError('Device counter not stable before job')
            status=exchange('before-status-1','STATUS')
            if not ready(status) or stop():raise RuntimeError('Pre-job ready/stop check changed')
            phase='job';files.event('write-intent',phase=phase,purpose='job',bytes=len(job),sha256=prepared['job_sha256'])
            transfer='partial-or-unknown'
            try:written=backend.write(handle,job,10000)
            finally:flush()
            if not written.settled or written.error or written.count!=len(job):raise RuntimeError('Print OUT not fully confirmed; no retry')
            transfer='confirmed';deadline=clock()+prepared['monitor_seconds']
            for index in range(prepared['max_polls']):
                if stop() or clock()>=deadline:break
                after=exchange('after-count-%02d'%index,'PAGECOUNT')['value']
                status=exchange('after-status-%02d'%index,'STATUS')
                observation=dict(index=index,count=after,status=status);observations.append(observation);files.event('device-observation',**observation)
                if after<before or after>before+count_delta:raise RuntimeError('Unexpected counter change')
                if after==before+count_delta and ready(status):counter_confirmed=True;break
                sleep(1)
        except BaseException as exc:error=dict(type=type(exc).__name__,reason=str(exc)[:256])
        finally:
            if backend is not None:
                phase='close'
                try:
                    if handle is not None and not backend.possibly_inflight and not backend.closed:
                        files.event('close-intent')
                        try:closed=backend.close(handle,5000)
                        finally:flush()
                        context['released']=closed.released is True and closed.settled and not closed.error
                    context.update(pending=backend.possibly_inflight,closed=backend.closed)
                    if context['pending'] or not context['closed'] or (context['claimed'] and not context['released']):
                        raise RuntimeError('Local native cleanup unconfirmed')
                except BaseException as exc:
                    error=dict(error or {},cleanup=dict(type=type(exc).__name__,reason=str(exc)[:256]))
                    context.update(pending=backend.possibly_inflight,closed=backend.closed)
        complete=counter_confirmed and error is None and context['released'] and context['closed'] and not context['pending']
        result=dict(result=report_name+('-counter-confirmed' if complete else '-test-incomplete'),plan=prepared,
            job_transfer=transfer,context=context,before_count=before,after_count=after,status=status,observations=observations,
            counter_delta=None if before is None or after is None else after-before,counter_confirmed=bool(complete),
            paper_verified=False,error=error)
        receipt=files.finish(result)
    result['manifest_sha256']=receipt['sha256'];return result
