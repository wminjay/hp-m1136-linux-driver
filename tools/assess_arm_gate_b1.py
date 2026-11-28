"""Post-exit B1 DATA assessment; no process, loader, device or network calls."""
import base64
import json
import struct

from driver_reimplementation.print_linux_image import inspect_arm_load_image
from tools import print_arm_gate_build_only as b


def binary_symbols(image):
    """Inspect retained global text definitions and dynsym imports as ELF32 DATA.

    Validate the narrow load profile first. Do not use names from nm alone to
    distinguish the new gate entry from the ordinary historical fake CLI.
    """
    load=inspect_arm_load_image(image)
    shoff=struct.unpack_from('<I',image,32)[0];count=struct.unpack_from('<H',image,48)[0]
    sections=[struct.unpack_from('<10I',image,shoff+40*i) for i in range(count)]
    def contents(section):
        off,size=section[4:6];b.require(off<=len(image) and size<=len(image)-off,'Section outside image')
        return image[off:off+size]
    strong=set();imports=set()
    for kind in (2,11):  # SHT_SYMTAB and SHT_DYNSYM
        matches=[s for s in sections if s[1]==kind];b.require(len(matches)==1,'One symbol table per kind')
        s=matches[0];b.require(s[9]==16 and 0<s[5]<=16*4096 and s[5]%16==0 and 0<s[6]<count,'Symbol table bounds')
        st=sections[s[6]];b.require(st[1]==3,'Symbol string link');names=contents(st)
        for idx,addr,size,info,_,section in struct.iter_unpack('<IIIBBH',contents(s)):
            b.require(idx<len(names),'Symbol name offset');end=names.find(b'\0',idx,idx+257);b.require(end>=0,'Symbol name bound')
            name=names[idx:end].decode('ascii')
            if kind==11 and section==0 and name:imports.add(name)
            if kind==2 and info==0x12 and 0<section<count and sections[section][2]&4:  # GLOBAL,FUNC,SHF_EXECINSTR
                addr &= ~1  # Thumb bit, not a claim about instructions
                if size and any(p.flags==5 and p.address<=addr and addr+size<=p.address+p.file_size for p in load.load_segments):
                    strong.add(name)
    return load,strong,imports


def assess(stdout, stderr, *, ssh_returncode, bundle_sha256):
    """Success-only reader; caller preserves rejected/partial/unknown captures verbatim.

    ssh_returncode is caller-observed, not parsed from child output. Returned ELF
    is DATA, never an execution grant. This checks a cooperating runner's claims,
    not independent tool-output provenance or the actual loaded dependency set.
    """
    b.require(type(ssh_returncode) is int and ssh_returncode==0 and stderr==b'', 'No clean outer wait/stderr')
    b.require(type(stdout) is bytes and len(stdout)<=1024*1024 and stdout.endswith(b'\n'),'Capture bound/tail')
    lines=stdout[:-1].split(b'\n');recipe=b.recipe();b.require(len(lines)==len(recipe)+1,'Fixed return sequence')
    def parse(line):
        value=json.loads(line);b.require(b.encode(value)==line+b'\n','Unexpected record encoding');return value
    logs={}
    for (name,argv),line in zip(recipe,lines):
        rec=parse(line)
        b.require(set(rec)=={'event','name','argv','rc','stdout','stderr'} and rec['event']=='tool-return' and
                  rec['name']==name and rec['argv']==list(argv) and type(rec['rc']) is int and rec['rc']==0 and
                  rec['stderr']=='','Tool record mismatch')
        data=base64.b64decode(rec['stdout'],validate=True);b.require(len(data)<=65536,'Tool output bound')
        logs[name]=data.decode('ascii')
    b.require(logs['target'].strip()=='arm-linux-gnueabihf' and logs['version'].strip()=='12.2.0','Unexpected compiler')
    facts=b.audit(logs);rec=parse(lines[-1]);image=base64.b64decode(rec.pop('data'),validate=True)
    b.require(0<len(image)<=256*1024,'ELF size bound')
    expected=dict(event='compiled-data',root=str(b.ROOT),bundle_sha256=bundle_sha256,bytes=len(image),sha256=b.digest(image),
                  static_review=facts,product_invocations=0,production_enabled=False)
    b.require(b.encode(rec)==b.encode(expected),'Final record disagreement')
    load,strong,imports=binary_symbols(image)
    b.require(load.needed==('libc.so.6',),'Unexpected direct ELF dependencies')
    b.require({n[7:] for n in strong if n.startswith('libusb_')}==b.USB and
              {'main','pu_existing_fake_transaction_main','pu_send_checked','puj_create','pu_test_clock'}<=strong,
              'Gate symbols absent from returned bytes')
    b.require(imports==set(facts['imports']),'ELF/nm imports disagree')
    return image,dict(expected,interpreter=load.interpreter,load_profile=load.profile,
                      scope='compile-and-static-DATA-only',gate_runtime_verified=False,production_authorized=False)
