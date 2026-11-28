"""Standalone SYNTHETIC mmap worker. No device paths, ioctl, sysfs or sockets.
Start by exec in a new interpreter, not by forking a live Python interpreter and
continuing it. Stdout is a bounded binary protocol, never a debug log.
"""
from dataclasses import dataclass
import mmap
import os
import struct
import sys

WIRE=struct.Struct('>4sQIiI')
MAGIC=b'MPR1'
MAX_BODY=65536
HELLO=b'M1136 synthetic anonymous ring v1'
FETCH,READ,FLUSH,RELEASE=1,2,3,9
PROFILES=('normal','fragmented','hold-fetch','hold-flush','drop-flush','short-flush',
          'bad-sequence','bad-op','oversize','short-header','short-body','extra','negative','bad-vector','eof-alive')


@dataclass(frozen=True)
class Message:
    sequence: int
    op: int
    status: int
    data: bytes


def encode(m):
    if type(m) is not Message or type(m.data) is not bytes or len(m.data)>MAX_BODY: raise ValueError('Bounded immutable message required')
    return WIRE.pack(MAGIC,m.sequence,m.op,m.status,len(m.data))+m.data


def header(raw):
    if type(raw) is not bytes or len(raw)!=WIRE.size: raise ValueError('Exact IPC header required')
    magic,seq,op,status,n=WIRE.unpack(raw)
    if magic!=MAGIC or n>MAX_BODY: raise ValueError('Unknown/oversized IPC frame')
    return seq,op,status,n


def read_exact(fd,n):
    result=bytearray()
    while len(result)<n:
        part=os.read(fd,n-len(result))
        if not part: raise EOFError()
        result.extend(part)
    return bytes(result)


def receive():
    seq,op,status,n=header(read_exact(0,WIRE.size))
    return Message(seq,op,status,read_exact(0,n))


def send(data,fragmented=False):
    offset=0
    while offset<len(data):
        n=os.write(1,data[offset:offset+7] if fragmented else data[offset:])
        if n<=0: raise OSError('No progress')
        offset+=n


def run(profile):
    if profile not in PROFILES: raise ValueError('Synthetic profile required')
    # The mapping lives ONLY in this worker. No memoryview or fd is exported.
    memory=mmap.mmap(-1,8192)
    layout=struct.Struct('<QBBBBHBBqiiII8siiII')
    secret=b'FOREIGN-SYNTHETIC-NETWORK'
    def raw(event,address,length,cap):
        return layout.pack(1,ord(event),3,0x85,address,1,45,ord('<') if event=='S' else 0,
                           1,0,-115 if event=='S' else 0,length,cap,b'\0'*8,0,0,0,0)
    records=[]; offset=0
    for data,payload,target in ((raw('C',8,len(secret),len(secret)),secret,False),
                                (raw('S',7,32,0),b'',True),(raw('C',7,3,3),b'abc',True)):
        memory[offset:offset+64]=data; memory[offset+64:offset+64+len(payload)]=payload
        records.append((offset,len(payload),target)); offset+=((64+len(payload)+63)//64)*64
    head=0; held=(); expected=1; fault_used=False
    try:
        send(encode(Message(0,0,0,HELLO)))
        while True:
            request=receive()
            if request.sequence!=expected or request.status or request.op not in (FETCH,READ,FLUSH): return 72
            expected+=1
            if expected>4097: return 73
            if not fault_used and profile==('hold-fetch' if request.op==FETCH else 'hold-flush' if request.op==FLUSH else ''):
                fault_used=True
                control=receive()
                if control!=Message(0,RELEASE,0,b''): return 74
            if profile=='eof-alive':
                os.close(1); receive(); return 81 # Wait for explicit stdin EOF, not output EOF.
            status=0; reply=b''
            if request.op==FETCH:
                if len(request.data)!=4: return 75
                maximum=struct.unpack('>I',request.data)[0]
                if not 1<=maximum<=256 or held: status=-16
                else:
                    held=tuple(records[head:head+maximum]); reply=b''.join(struct.pack('>I',r[0]) for r in held)
            elif request.op==READ:
                if len(request.data)!=8: return 76
                start,n=struct.unpack('>II',request.data)
                allowed=any((start==off and n==64) or
                            (target and off+64<=start<=off+64+cap and n<=off+64+cap-start)
                            for off,cap,target in held)
                if not allowed or n>MAX_BODY or start+n>8192: status=-13
                else: reply=memory[start:start+n]
            else:
                if len(request.data)!=4: return 77
                count=struct.unpack('>I',request.data)[0]
                if count!=len(held) or not count: status=-22
                else:
                    removed=count-1 if profile=='short-flush' else count
                    head+=removed; held=held[removed:]; reply=struct.pack('>I',removed)
                    if profile=='drop-flush': return 71
            message=Message(request.sequence,request.op,status,reply)
            if not fault_used and profile in ('bad-sequence','bad-op','oversize','short-header','short-body','extra','negative','bad-vector'):
                fault_used=True
                if profile=='bad-sequence': message=Message(request.sequence+1,request.op,status,reply)
                if profile=='bad-op': message=Message(request.sequence,request.op+1,status,reply)
                if profile=='negative': message=Message(request.sequence,request.op,-5,b'')
                if profile=='bad-vector': message=Message(request.sequence,request.op,status,b'bad')
                packet=encode(message)
                if profile=='oversize': send(WIRE.pack(MAGIC,request.sequence,request.op,0,MAX_BODY+1)); return 78
                if profile=='short-header': send(packet[:9]); return 79
                if profile=='short-body': send(packet[:WIRE.size+1]); return 80
                send(packet)
                if profile=='extra': send(packet)
            else: send(encode(message),profile=='fragmented')
    except EOFError: return 0
    finally: memory.close()


if __name__=='__main__':
    try: code=run(sys.argv[1]) if len(sys.argv)==2 else 70
    except BaseException: code=70  # No raw packet/traceback/debug output.
    raise SystemExit(code)
