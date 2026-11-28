"""Pin original COM contracts and cross-compile the portable COM object only."""
from pathlib import Path
import csv,hashlib,json,struct,subprocess,uuid
import capstone,pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(b):return hashlib.sha256(b).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
GUIDS=dict(clsid='ae169625-6478-4a84-a425-71521609ec5b',unknown='00000000-0000-0000-c000-000000000046',factory='00000001-0000-0000-c000-000000000046',stream='0000000c-0000-0000-c000-000000000046',filter='a8a79ffa-450b-41f1-8f87-849ccd94ebf6',callback='27d4eaaf-28a6-4ca5-9aab-e678168b9527',properties='98b5e8a0-29cc-491a-aac0-e6db4fdcceb6',file='ff2b77ca-cf84-432b-a735-3a130dde2a88',folder='c692a446-6f5a-481d-85bb-92e2e86fd30a',root='f193526f-59b8-4a26-9888-e16e4f97ce10',raw='6f120719-f1a8-4e07-9ade-9b64c63a3dcc')
LAYOUTS={
 'x86':dict(folder='14c-2268f37b5d',path='x32',filter=[0x2f10,0x2fe0,0x3010,0x3070,0x31e0,0x3240,0x3920],callback_tail=[0x39c0,0x3ae0],cache=[0x2ad0,0x2b70,0x2ba0,0x2d80,0x2e10,0x2c00,0x2c30,0x2c90,0x2cc0,0x2ce0,0x2c60,0x2d00,0x2d30,0x2d60]),
 'x64':dict(folder='8664-24bb36e6c9',path='x64',filter=[0x3a60,0x3b80,0x3bc0,0x3c40,0x3e00,0x3e80,0x48b0],callback_tail=[0x4990,0x4af0],cache=[0x33f0,0x34d0,0x3510,0x3810,0x38e0,0x3590,0x35e0,0x3670,0x36d0,0x3710,0x3620,0x3740,0x3790,0x37d0])}
def originals():
    records=[]
    for arch,layout in LAYOUTS.items():
        path=ROOT/'extracted/catalog'/layout['path']/'HPImgFlt.dll';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase;image=pe.get_memory_mapped_image()
        width=4 if arch=='x86' else 8;pack=lambda values:struct.pack('<'+('I' if width==4 else 'Q')*len(values),*(base+v for v in values))
        tables={}
        for name in ('filter','cache'):
            value=pack(layout[name]);offset=image.find(value);assert offset>=0,(arch,name)
            assert image.find(value,offset+1)<0;tables[name]=dict(rva=hex(offset),slots=[hex(v) for v in layout[name]],bytes=value.hex())
        offset=image.find(pack(layout['callback_tail']));assert offset>=3*width
        table=image[offset-3*width:offset+2*width];slots=[v-base for v in struct.unpack('<'+('I' if width==4 else 'Q')*5,table)]
        assert all(0x1000<=v<0x8000 for v in slots);tables['callback']=dict(rva=hex(offset-3*width),slots=[hex(v) for v in slots],bytes=table.hex())
        guids={}
        for name,value in GUIDS.items():
            raw=uuid.UUID(value).bytes_le;offset=image.find(raw);assert offset>=0,(arch,name)
            guids[name]=dict(value=value,rva=hex(offset),bytes=raw.hex())
        exports={e.name.decode():dict(ordinal=e.ordinal,rva=hex(e.address)) for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}
        assert {n:v['ordinal'] for n,v in exports.items()}==dict(DllCanUnloadNow=1,DllGetClassObject=2,DllRegisterServer=3,DllUnregisterServer=4)
        folder=ROOT/'analysis/full-driver/decompiled'/('HPImgFlt.dll-'+layout['folder'])
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((folder/'functions.tsv').open(),delimiter='\t')}
        targets=set(layout['filter'])|set(layout['callback_tail'])|{int(v['rva'],16) for v in exports.values()};functions=[]
        dis=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if width==4 else capstone.CS_MODE_64)
        for rva in sorted(targets):
            code=pe.get_data(rva,sizes[rva]);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in dis.disasm(code,base+rva)))
            functions.append(dict(rva=hex(rva),bytes=len(code),sha256=sha(code),disassembly=name))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),exports=exports,vtables=tables,guids=guids,functions=functions,original_executed=False))
    save('original-contract.json',dict(originals=records,original_executions=0))
def compile_objects(source,output):
    output.mkdir(mode=0o700,parents=True,exist_ok=False);records=[];objects={}
    clang='/opt/homebrew/Cellar/llvm/20.1.2/bin/clang';nm='/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-nm'
    for arch,target in [('x86','i686-pc-windows-msvc'),('x64','x86_64-pc-windows-msvc')]:
        obj=output/(arch+'.obj')
        args=[clang,'--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding',*(['-fasynchronous-unwind-tables'] if arch=='x64' else []),'-mno-incremental-linker-compatible','-fno-builtin','-fno-stack-protector','-fno-ident','-c','driver_reimplementation/native/image_filter_com.c','-o',str(obj)]
        r=subprocess.run(args,cwd=source,capture_output=True,timeout=45);records.append(dict(arch=arch,argv=args,wait=r.returncode,stderr=r.stderr.decode()));assert r.returncode==0,r.stderr.decode()
        r=subprocess.run([nm,'--undefined-only',str(obj)],capture_output=True,timeout=15);assert r.returncode==0 and not r.stderr and not r.stdout,r.stdout.decode()
        data=obj.read_bytes();machine,sections=struct.unpack_from('<HH',data);assert machine==(0x14c if arch=='x86' else 0x8664) and struct.unpack_from('<I',data,4)[0]==0
        offset=20+struct.unpack_from('<H',data,16)[0];table={}
        for i in range(sections):
            entry=offset+40*i;name=data[entry:entry+8].rstrip(b'\0').decode();size=struct.unpack_from('<I',data,entry+16)[0];table[name]=size
        if arch=='x64':assert table.get('.pdata',0)>0 and table['.pdata']%12==0
        objects[arch]=dict(bytes=len(data),sha256=sha(data),machine=hex(machine),sections=table,undefined_symbols=[],path=str(obj))
    result=dict(result='portable-COM-object-cross-compilation-only',objects=objects,commands=records,pe_linked=False,pe_executions=0,driver_complete=False)
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
    originals();result=compile_objects(ROOT,HERE/'windows-objects');print(json.dumps(result))
