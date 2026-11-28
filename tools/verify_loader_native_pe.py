"""Inspect the partial x86 lifecycle DLL against the acquired export facts.

Static PE/entry-stub checks only. Does not execute, install or certify a Windows
runtime ABI, nor prove the missing SDK algorithms or full original DLL surface.
"""
import argparse
import hashlib
import json
from pathlib import Path
import capstone as cs
import pefile
from tools.generate_loader_native import ROOT

EXPECTED={'?GetLoadedLibraries@LBase@@SAIXZ':2104,'?LoadLibraries@LBase@@SAIII@Z':2977,
          '?UnloadLibraries@LBase@@SAXII@Z':4260}
SOURCE='8a58f8418efb2fa50b34172e243fd023fe540ea3dd3f9fde05424916ba3fb449'


def verify(path,*,acquired_source=True):
    if acquired_source:
        original=(ROOT/'extracted/support/Ltwvc15u.dll').read_bytes()
        if hashlib.sha256(original).hexdigest()!=SOURCE:raise ValueError('Acquired source DLL changed')
        acquired=pefile.PE(data=original)
        old={e.name.decode('ascii'):e.ordinal for e in acquired.DIRECTORY_ENTRY_EXPORT.symbols if e.name}
        if any(old.get(name)!=ordinal for name,ordinal in EXPECTED.items()):raise ValueError('Source lifecycle exports differ')
    data=Path(path).read_bytes();p=pefile.PE(data=data)
    if (p.FILE_HEADER.Machine,p.OPTIONAL_HEADER.Magic,p.OPTIONAL_HEADER.AddressOfEntryPoint)!=(0x14c,0x10b,0):
        raise ValueError('x86 PE32/no entry point required')
    exports={e.name.decode('ascii'):e.ordinal for e in p.DIRECTORY_ENTRY_EXPORT.symbols if e.name}
    if exports!=EXPECTED or len(p.DIRECTORY_ENTRY_EXPORT.symbols)!=3:raise ValueError('Exact three named/ordinal lifecycle exports required')
    imports={d.dll.decode('ascii'):[i.name.decode('ascii') if i.name else i.ordinal for i in d.imports] for d in p.DIRECTORY_ENTRY_IMPORT}
    if imports!={'KERNEL32.dll':['FreeLibrary','GetProcAddress','LoadLibraryW']}:raise ValueError('Only the three documented native API imports')
    if not p.FILE_HEADER.Characteristics&0x2000 or p.OPTIONAL_HEADER.DllCharacteristics&0x140!=0x140:
        raise ValueError('DLL, relocation and NX flags required')
    if any(s.Characteristics&0xa0000000==0xa0000000 for s in p.sections):raise ValueError('No writable executable section')
    if getattr(p,'DIRECTORY_ENTRY_DELAY_IMPORT',None) or getattr(p,'DIRECTORY_ENTRY_TLS',None):raise ValueError('Unexpected delay/TLS runtime')
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_32);entries={}
    for symbol in p.DIRECTORY_ENTRY_EXPORT.symbols:
        instructions=[]
        for instruction in decoder.disasm(p.get_data(symbol.address,256),p.OPTIONAL_HEADER.ImageBase+symbol.address):
            instructions.append(dict(address=hex(instruction.address),bytes=instruction.bytes.hex(),
                operation=instruction.mnemonic,operands=instruction.op_str))
            if instruction.mnemonic=='ret':
                if instruction.op_str:raise ValueError('Public cdecl stub must not pop caller arguments')
                break
        else:raise ValueError('No bounded cdecl return in public entry stub')
        entries[symbol.name.decode()]=instructions
    return dict(result='static-x86-lifecycle-surface-matches',source_sha256=SOURCE,dll_sha256=hashlib.sha256(data).hexdigest(),
        dll_bytes=len(data),machine='I386',exports=exports,imports=imports,entrypoint=0,public_stubs=entries,
        sections=[dict(name=s.Name.rstrip(b'\0').decode('ascii'),raw_bytes=s.SizeOfRawData,
            virtual_bytes=s.Misc_VirtualSize,characteristics=hex(s.Characteristics)) for s in p.sections],
        acquired_source_rechecked=acquired_source,pe_executions=0,windows_runtime_verified=False,full_original_dll_surface=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('dll',type=Path);p.add_argument('--output',type=Path)
    p.add_argument('--without-original',action='store_true',help='Check the recorded surface without reading the proprietary source DLL')
    args=p.parse_args();result=verify(args.dll,acquired_source=not args.without_original)
    if args.output:
        with args.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('public_stubs','sections')},indent=2))


if __name__=='__main__':main()
