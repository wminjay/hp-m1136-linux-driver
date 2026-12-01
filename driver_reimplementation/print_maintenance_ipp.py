# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline CUPS status-query bodies and privacy-reduced exchange accounting.

No network, HTTP client, credentials, arbitrary operation, job creation or
maintenance admission. An IPP success can still be filtered by server policy.
Only a complete, matching set of exchanges can yield visible-empty; even then
all-user visibility, physical identity and a quiet service window are unknown.
Do not serialize/log Query, Exchange or raw responses in a live collector.
"""
from dataclasses import dataclass
import re
import struct

MAX_BODY = 65536
MAX_TOTAL = 1024 * 1024
MAX_DEST = 32
MAX_JOB_GROUPS = 512
TARGET = b'HP_M1136'
HOST = b'ipp://localhost:631'
GET_PRINTERS, GET_JOBS = 0x4002, 0x000a
OP, JOB, END, PRINTER = 1, 2, 3, 4
INT, BOOL, ENUM, TEXT, NAME, KEYWORD, URI, CHARSET, LANG = 0x21, 0x22, 0x23, 0x41, 0x42, 0x44, 0x45, 0x47, 0x48
HEAD = struct.Struct('>BBHI')
LEN = struct.Struct('>H')
FIRST, JOB_BASE, LAST = 1, 2, MAX_DEST+2
ATTRS = ((b'printer-name', NAME), (b'printer-type', ENUM), (b'printer-state', ENUM),
         (b'queued-job-count', INT), (b'printer-is-accepting-jobs', BOOL))


class _Unknown(ValueError):
    """Only fixed reason codes, never server strings."""


def _need(condition, reason):
    if not condition:
        raise _Unknown(reason)


@dataclass(frozen=True, repr=False)
class Query:
    # HTTP POST at this origin-form resource; transport/peer not established here.
    resource: str
    body: bytes


@dataclass(frozen=True, repr=False)
class Exchange:
    request: Query
    http_status: int
    media_type: str
    response: bytes  # Complete, separately bounded HTTP entity, not a stream.


def _attr(tag, name, value):
    return bytes((tag,))+LEN.pack(len(name))+name+LEN.pack(len(value))+value


def _prefix(opcode, rid):
    return (HEAD.pack(2,0,opcode,rid)+bytes([OP])+_attr(CHARSET,b'attributes-charset',b'utf-8')+
            _attr(LANG,b'attributes-natural-language',b'en'))


def inventory_request(*, after=False):
    """Unfiltered local CUPS-Get-Printers, including classes; no pagination."""
    _need(type(after) is bool, 'phase')
    attrs=b''.join(_attr(KEYWORD,b'requested-attributes' if i==0 else b'',name) for i,(name,_) in enumerate(ATTRS))
    return Query('/', _prefix(GET_PRINTERS,LAST if after else FIRST)+attrs+bytes([END]))


def _job_query(i, name, printer_type):
    # No server-supplied URI, username, host or opaque path is followed.
    return _jobs_body(JOB_BASE+i, (b'/classes/' if printer_type & 1 else b'/printers/')+name)


def server_jobs_request():
    """CUPS scheduler-wide Get-Jobs on '/', distinct from /printers or /classes."""
    return _jobs_body(LAST+1, b'/')


def _jobs_body(rid, resource):
    body=(_prefix(GET_JOBS,rid)+_attr(URI,b'printer-uri',HOST+resource)+
          _attr(KEYWORD,b'which-jobs',b'not-completed')+_attr(BOOL,b'my-jobs',b'\x00')+
          _attr(KEYWORD,b'requested-attributes',b'job-state')+bytes([END]))
    return Query(resource.decode('ascii'),body)


def _groups(exchange, expected, group, limit, *, shape=None, optional=()):
    _need(type(exchange) is Exchange and type(exchange.request) is Query and
          type(exchange.request.resource) is str and type(exchange.request.body) is bytes and
          exchange.request==expected, 'request-scope-or-order')
    _need(type(exchange.http_status) is int and exchange.http_status==200 and
          type(exchange.media_type) is str and exchange.media_type=='application/ipp','http-not-exact-success')
    b=exchange.response
    _need(type(b) is bytes and 10<=len(b)<=MAX_BODY,'ipp-body-bound')
    major,minor,status,rid=HEAD.unpack_from(b)
    _need((major,minor,status,rid)==(2,0,0,HEAD.unpack_from(expected.body)[3]),'ipp-status-version-or-id')
    pos=8
    def take(n):
        nonlocal pos
        _need(pos+n<=len(b),'truncated-ipp');part=b[pos:pos+n];pos+=n;return part
    def attr():
        tag=take(1)[0];n=LEN.unpack(take(2))[0];_need(0<n<=64,'attribute-name')
        name=take(n);size=LEN.unpack(take(2))[0];_need(size<=1023,'attribute-size')
        return name,(tag,take(size))
    _need(take(1)==bytes([OP]),'operation-group')
    for name,val in ((b'attributes-charset',(CHARSET,b'utf-8')),(b'attributes-natural-language',(LANG,b'en'))):
        _need(attr()==(name,val),'operation-attributes')
    if pos<len(b) and b[pos]>=0x10:
        name,(tag,_)=attr();_need(name==b'status-message' and tag==TEXT,'unexpected-operation-attribute')
    if shape is None:
        shape=dict(ATTRS) if group==PRINTER else {b'job-state':ENUM}
    required=shape.keys()-set(optional)
    result=[]
    while pos<len(b) and b[pos]!=END:
        _need(take(1)[0]==group and len(result)<limit,'unexpected-or-too-many-groups')
        fields={}
        while pos<len(b) and b[pos]>=0x10:
            name,(tag,value)=attr()
            _need(name in shape and shape[name]==tag and name not in fields,'unexpected-or-duplicate-attribute')
            fields[name]=value
        _need(required<=fields.keys(),'missing-required-attribute')
        result.append(fields)
    _need(take(1)==bytes([END]) and pos==len(b),'end-of-attributes')
    return result


def _number(b):
    _need(len(b)==4,'numeric-size');v=int.from_bytes(b,'big',signed=True);_need(v>=0,'negative-value');return v


def _inventory(exchange,after):
    rows={};names=set()
    for fields in _groups(exchange,inventory_request(after=after),PRINTER,MAX_DEST):
        name=fields[b'printer-name'];ptype=_number(fields[b'printer-type']);state=_number(fields[b'printer-state'])
        count=_number(fields[b'queued-job-count']);accept=fields[b'printer-is-accepting-jobs']
        _need(re.fullmatch(rb'[A-Za-z0-9][A-Za-z0-9_.-]{0,126}',name) is not None and name.lower() not in names,'ambiguous-destination')
        _need(state in (3,4,5) and accept in (b'\x00',b'\x01'),'printer-state-or-accepting')
        names.add(name.lower());rows[name]=(ptype,state,count,accept==b'\x01')
    _need(TARGET in rows and not rows[TARGET][0]&1,'missing-fixed-printer')
    return rows


def job_requests(inventory):
    """Ephemeral fixed-origin DATA plan; raises on an incomplete first inventory."""
    rows=_inventory(inventory,False)
    return tuple(_job_query(i,name,rows[name][0]) for i,name in enumerate(sorted(rows)))


def _visible_jobs(exchange, expected):
    rows=_groups(exchange,expected,JOB,MAX_JOB_GROUPS)
    _need(all(_number(f[b'job-state']) in (3,4,5,6) for f in rows),'unexpected-job-state')
    return len(rows)


def reduce_queue_status(before, jobs, after, server=None):
    """Count visible groups only; never claim global empty/idle. No names in result.

    A validated positive observation survives a later inconsistent/missing reply.
    A malformed individual reply contributes no partial counts. Repeated jobs
    across class/member views cannot be deduplicated without additional data.
    """
    summary=dict(classification='unknown',complete_visible_exchange_set=False,coverage_reason=None,
                 destinations_before=None,classes_before=None,accepting_before=None,stopped_before=None,
                 validated_job_queries=0,nonterminal_groups_observed=0,all_users_visibility='unverified',
                 all_destinations_visibility='unverified',continuous_idle_proven=False,submit_permitted=False)
    # Independent global query: policy/visibility can differ for the server
    # and an individual queue. A positive response in either view matters.
    server_bytes=0;global_count=None
    try:
        global_count=_visible_jobs(server,server_jobs_request());server_bytes=len(server.response)
        summary['server_problem']=None
    except _Unknown as e:
        summary['server_problem']=str(e) if server is not None else 'missing-server-exchange'
    summary['server_nonterminal_groups']=global_count
    busy=bool(global_count)
    try:
        first=_inventory(before,False)
        def work(rows):return any(state==4 or count>0 for _,state,count,_ in rows.values())
        busy=busy or work(first)
        summary.update(destinations_before=len(first),classes_before=sum(t&1 for t,_,_,_ in first.values()),
                       accepting_before=sum(a for _,_,_,a in first.values()),stopped_before=sum(s==5 for _,s,_,_ in first.values()))
        _need(type(jobs) is tuple and len(jobs)<=len(first),'extra-or-invalid-exchanges')
        total=server_bytes+len(before.response);agrees=True
        for i,(name,exchange) in enumerate(zip(sorted(first),jobs)):
            ptype,_,count,_=first[name];q=_job_query(i,name,ptype)
            observed=_visible_jobs(exchange,q)
            total+=len(exchange.response);_need(total<=MAX_TOTAL,'transcript-bound')
            busy=busy or bool(observed);summary['validated_job_queries']+=1;summary['nonterminal_groups_observed']+=observed
            agrees=agrees and count==observed
        _need(len(jobs)==len(first),'missing-destination-exchange')
        last=_inventory(after,True);_need(total+len(after.response)<=MAX_TOTAL,'transcript-bound')
        busy=busy or work(last)
        _need(first==last,'destination-set-or-state-changed')
        _need(agrees,'queue-count-and-job-groups-disagree')
        _need(global_count is not None,'server-exchange-not-verified')
        _need(global_count==summary['nonterminal_groups_observed'],'server-and-destinations-disagree')
        summary['complete_visible_exchange_set']=True
        if not busy:
            _need(summary['stopped_before']==0,'stopped-destination')
            summary['classification']='no-work-reported-in-visible-scope'
    except _Unknown as e:
        summary['coverage_reason']=str(e)
    if busy:summary['classification']='reported-work'
    return summary
