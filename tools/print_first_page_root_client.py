# SPDX-License-Identifier: GPL-2.0-or-later
"""Owned RPC process for the fixed maintenance actor; no action at import.

The reviewed root payload travels over stdin, not a user-writable root import
path or a shell command. An independent payload digest and scope digest are
embedded in the small isolated-interpreter bootstrap. Supplying digests does
not grant operator approval. The authorized parent owns this process and must
close its input and wait on every outcome, including failed initialization.
"""
import hashlib
import json
import re
import subprocess
import tempfile

MODULES=(
    'driver_reimplementation.print_zjs','driver_reimplementation.print_jbig_tables',
    'driver_reimplementation.print_jbig','driver_reimplementation.print_jbig_tpb','driver_reimplementation.print_jbig_at',
    'driver_reimplementation.print_job','driver_reimplementation.print_render','driver_reimplementation.print_transaction',
    'driver_reimplementation.print_native_plan','driver_reimplementation.print_native_receipts','driver_reimplementation.print_transport_outcome',
    'driver_reimplementation.print_maintenance_ipp','driver_reimplementation.print_maintenance_scanner',
    'driver_reimplementation.print_maintenance_http','tools.print_cups_policy_metadata',
    'tools.print_first_page_live_status','tools.print_first_page_issue','tools.print_first_page_window',
)
ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','SYSTEMD_COLORS':'0'}


class BrokerFault(ValueError):
    pass


def need(value,why):
    if not value:raise BrokerFault(why)


def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')


def stderr_metadata(raw):
    """Bounded diagnostics from our sealed actor, never application responses."""
    need(type(raw) is bytes and len(raw)<=4097,'bounded actor diagnostic')
    lines=raw.splitlines();tail=lines[-1].decode('ascii','replace') if lines else ''
    prefixes=('WindowFault:','IssueFault:','StatusFault:','PolicyFault:','BrokerFault:',
              'tools.print_first_page_window.WindowFault:','tools.print_first_page_issue.IssueFault:',
              'tools.print_first_page_live_status.StatusFault:','tools.print_cups_policy_metadata.PolicyFault:')
    terminal=tail[:256] if tail.startswith(prefixes) and all(32<=ord(c)<=126 for c in tail) else None
    return dict(stderr_bytes_observed=len(raw),stderr_truncated=len(raw)>4096,
                stderr_prefix_sha256=hashlib.sha256(raw).hexdigest(),terminal_error=terminal)


def payload_from_sources(sources):
    """Packaging only; performs no imports, process execution or authorization."""
    need(type(sources) is dict and set(sources)==set(MODULES),'fixed root source inventory')
    need(all(type(v) is bytes and 0<len(v)<=100000 for v in sources.values()),'source bound')
    data=encoded([[name,sources[name].hex()] for name in MODULES])
    need(len(data)<=1_000_000,'root payload bound')
    return data


def bootstrap(size,digest,scope_pin):
    need(type(size) is int and 0<size<=1_000_000 and all(type(v) is str and re.fullmatch('[0-9a-f]{64}',v)
         for v in (digest,scope_pin)),'independent root payload/scope pins')
    return ('import hashlib,json,sys,types\n'
        'assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode\n'
        'raw=sys.stdin.buffer.read('+str(size)+')\n'
        'assert len(raw)=='+str(size)+' and hashlib.sha256(raw).hexdigest()=='+repr(digest)+'\n'
        'items=json.loads(raw)\n'
        'assert type(items) is list and tuple(v[0] for v in items)=='+repr(MODULES)+'\n'
        'for p in ("driver_reimplementation","tools"):\n'
        ' m=types.ModuleType(p);m.__path__=[];sys.modules[p]=m\n'
        'for name,text in items:\n'
        ' source=bytes.fromhex(text)\n'
        ' m=types.ModuleType(name);m.__package__=name.rsplit(".",1)[0];m.__file__="<sealed:"+name+">"\n'
        ' m.__sealed_source__=source;m.__sealed_sha256__=hashlib.sha256(source).hexdigest()\n'
        ' sys.modules[name]=m;setattr(sys.modules[m.__package__],name.rsplit(".",1)[1],m)\n'
        ' exec(compile(source,m.__file__,"exec"),m.__dict__)\n'
        'sys.stdout.buffer.write('+repr(encoded(dict(result='sealed-window-loaded',payload_sha256=digest,scope_sha256=scope_pin))+b'\n')+')\n'
        'sys.stdout.buffer.flush()\n'
        'sys.modules["tools.print_first_page_window"].serve(sys.stdin.buffer,sys.stdout.buffer,approved_scope_sha256='+repr(scope_pin)+')\n')


class RootBroker:
    def __init__(self,payload,*,reviewed_payload_sha256,reviewed_scope_sha256):
        need(type(payload) is bytes and hashlib.sha256(payload).hexdigest()==reviewed_payload_sha256,'root payload pin')
        program=bootstrap(len(payload),reviewed_payload_sha256,reviewed_scope_sha256)
        self.child=None;self.errors=None;self.closed=False;self.failed=False;self.sequence=0;self.phase='new';self.wait_result=None
        self.diagnostics=None
        try:
            self.errors=tempfile.TemporaryFile()
            self.child=subprocess.Popen(('/usr/bin/sudo','-n','--','/usr/bin/env','-i',
                *(key+'='+value for key,value in ENV.items()),'/usr/bin/python3.11','-I','-S','-B','-c',program),
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.errors,close_fds=True,cwd='/',env=ENV,bufsize=0)
            self._write(payload)
            row=self._read()
            need(row==dict(result='sealed-window-loaded',payload_sha256=reviewed_payload_sha256,scope_sha256=reviewed_scope_sha256),
                 'root actor did not load sealed payload')
        except BaseException:
            self.failed=True;self.close();raise

    def _write(self,data):
        view=memoryview(data)
        while view:
            n=self.child.stdin.write(view)
            need(type(n) is int and 0<n<=len(view),'short/unknown root stream write')
            view=view[n:]
        self.child.stdin.flush()

    def _read(self):
        raw=self.child.stdout.readline(32769)
        need(0<len(raw)<=32768 and raw.endswith(b'\n'),'root actor EOF or reply bound')
        row=json.loads(raw);need(type(row) is dict and raw==encoded(row)+b'\n','noncanonical root actor reply')
        return row

    def request(self,op,**fields):
        need(not self.closed and not self.failed and self.sequence<4,'root actor unavailable')
        permitted={'new':('begin',),'paused':('issue','finish'),'issued':('arm','finish'),'armed':('finish',)}
        need(op in permitted.get(self.phase,()),'root actor request order')
        self.failed=True
        raw=encoded(dict(sequence=self.sequence,op=op,**fields))+b'\n';need(len(raw)<=32768,'root request bound')
        self._write(raw);row=self._read()
        need(set(row)=={'sequence','result'} and type(row['sequence']) is int and row['sequence']==self.sequence and
             type(row['result']) is dict,'root reply sequence')
        expected={'begin':'fixed-window-paused','arm':'fixed-go-window-returned','finish':'original-active-set-restored'}
        if op=='issue':
            need(type(row['result'].get('issuer_wait')) is int and row['result']['issuer_wait']==0 and
                 type(row['result'].get('receipt')) is dict,'issuer actual wait receipt')
        else:need(row['result'].get('result')==expected[op],'root actor reply operation')
        self.phase={'begin':'paused','issue':'issued','arm':'armed','finish':'finished'}[op]
        self.sequence+=1;self.failed=False;return row['result']

    def close(self):
        if self.closed:return self.wait_result
        self.closed=True;failures=[]
        if self.child is not None:
            for stream in (self.child.stdin,self.child.stdout):
                if stream is not None:
                    try:stream.close()
                    except BaseException as exc:failures.append(exc)
            try:
                try:self.wait_result=self.child.wait()
                except BaseException:
                    self.wait_result=self.child.wait();raise
            except BaseException as exc:failures.append(exc)
        if self.errors is not None:
            try:
                self.errors.seek(0);raw=self.errors.read(4097)
                self.diagnostics=dict(wait_result=self.wait_result,**stderr_metadata(raw))
                if raw:failures.append(BrokerFault('root actor stderr or output bound'))
            except BaseException as exc:failures.append(exc)
            try:self.errors.close()
            except BaseException as exc:failures.append(exc)
        if failures:
            self.failed=True
            terminal=(self.diagnostics or {}).get('terminal_error')
            raise BrokerFault('root actor cleanup uncertain'+(': '+terminal if terminal else '')) from failures[0]
        return self.wait_result
