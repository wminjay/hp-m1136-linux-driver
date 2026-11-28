"""Audit unchanged production PEs and new private numeric DLLs, no OS loading."""
from pathlib import Path
import hashlib,json,re
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 rows=json.loads((HERE/'windows-results.json').read_bytes());old=json.loads((ROOT/'analysis/reimplementation/adaptive-palette/windows-results.json').read_bytes());unchanged=[];new=[]
 for row in rows:
  label=row['kind']+'-'+row['arch']
  for name,item in row['artifacts'].items():
   p=HERE/'windows'/label/name;raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==item['sha256']
   if row['kind']!='frame':assert raw==(ROOT/'analysis/reimplementation/adaptive-palette/windows'/label/name).read_bytes();unchanged.append(label+'/'+name);continue
   pe=pefile.PE(data=raw);exports=[s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols];assert len(exports)==4 and not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]);decoder=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if row['arch']=='x86' else capstone.CS_MODE_64);SSE=[];instructions=0
   for section in pe.sections:
    if section.Characteristics&0x20000000:
     for i in decoder.disasm(section.get_data(),pe.OPTIONAL_HEADER.ImageBase+section.VirtualAddress):
      instructions+=1
      if re.search(r'\b[xyz]mm\d+\b',i.op_str):SSE.append(hex(i.address))
   if row['arch']=='x86':assert not SSE
   new.append(dict(arch=row['arch'],name=name,bytes=len(raw),sha256=item['sha256'],exports=exports,imports=[],instructions=instructions,SSE_operands=len(SSE),unwind_records=item['unwind_records']))
 assert len(unchanged)==14 and len(new)==2
 result=dict(result='PASS-fourteen-prior-PEs-unchanged-and-two-import-free-indexed-frame-helpers',prior_PE_files_unchanged=unchanged,new_artifacts=new,Windows_execution=False,original_SDK_ABI=False,driver_complete=False);(HERE/'instruction-audits.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
