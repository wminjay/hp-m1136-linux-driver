"""Check changed TWAIN frontends and byte-identical numeric/client baseline."""
from pathlib import Path
import hashlib,json,re
import capstone,pefile
HERE=Path(__file__).resolve().parent
def main():
 rows=json.loads((HERE/'windows-results.json').read_bytes());changed=[];unchanged=[];audits=[]
 for row in rows:
  label=row['kind']+'-'+row['arch']
  for name,item in row['artifacts'].items():
   path=HERE/'windows'/label/name;raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==item['sha256'];old=(HERE.parent/'twain-module-lifetime/windows'/label/name).read_bytes();same=raw==old
   if name.endswith('.ds'):assert not same;changed.append(label+'/'+name)
   else:assert same;unchanged.append(label+'/'+name)
   pe=pefile.PE(data=raw);decoder=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if row['arch']=='x86' else capstone.CS_MODE_64);instructions=0;SSE=[]
   for section in pe.sections:
    if section.Characteristics&0x20000000:
     for i in decoder.disasm(section.get_data(),pe.OPTIONAL_HEADER.ImageBase+section.VirtualAddress):
      instructions+=1
      if re.search(r'\b[xyz]mm\d+\b',i.op_str):SSE.append(hex(i.address))
   if row['arch']=='x86':assert not SSE
   if name.endswith('.ds'):assert [s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols]==['DS_Entry'] and set(item['imports'])<=({'KERNEL32.dll','USER32.dll','GDI32.dll','SETUPAPI.dll','COMCTL32.dll'} if row['kind']=='capture' else {'KERNEL32.dll','USER32.dll','GDI32.dll'})
   audits.append(dict(kind=row['kind'],arch=row['arch'],name=name,bytes=len(raw),sha256=item['sha256'],byte_identical_to_previous=same,decoded_instructions=instructions,SSE_operands=len(SSE),unwind_records=item['unwind_records'],imports=item['imports']))
 assert len(changed)==4 and len(unchanged)==12;result=dict(result='PASS-four-connected-TWAIN-DS-and-twelve-byte-identical-PEs',changed=changed,unchanged=unchanged,artifacts=audits,Windows_execution=False,driver_complete=False);(HERE/'instruction-audits.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='artifacts'},indent=2))
if __name__=='__main__':main()
