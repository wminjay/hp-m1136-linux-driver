from pathlib import Path
import hashlib,json,subprocess,sys
import pefile,capstone
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 work=HERE/'windows';work.mkdir(mode=0o700);rows=[];template=json.loads((ROOT/'analysis/reimplementation/twain-high-dpi/windows-results.json').read_bytes());template=[r for r in template if r['kind']=='numeric']
 for row in template:
  arch=row['arch'];args=row['argv'][:];args[0]=sys.executable;args[1]=str(ROOT/'tools/build_scan_contrast_win32.py');output=work/arch;args[args.index('--output')+1]=str(output);r=subprocess.run(args,capture_output=True,timeout=60)
  for n in ('stdout','stderr'):(work/(arch+'.'+n)).write_bytes(getattr(r,n))
  assert not r.returncode and not r.stderr,r.stderr;binary=output/'m1136_contrast_partial.dll';raw=binary.read_bytes();pe=pefile.PE(data=raw);assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and len(pe.DIRECTORY_ENTRY_EXPORT.symbols)==5
  section=next(s for s in pe.sections if s.Name.rstrip(b'\0')==b'.text');cs=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);instructions=list(cs.disasm(section.get_data(),pe.OPTIONAL_HEADER.ImageBase+section.VirtualAddress));sse=[i.address for i in instructions if any(n in i.op_str for n in ('xmm','ymm','zmm'))];assert not sse if arch=='x86' else True
  rows.append(dict(arch=arch,argv=args,wait=0,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),machine=hex(pe.FILE_HEADER.Machine),exports=5,instructions=len(instructions),SSE_operands=len(sse),unwind_records=len(getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[])),Windows_execution=False,original_SDK_ABI=False))
 (HERE/'windows-results.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
