"""Static ABI/instruction audit; no Windows or physical CPU acceptance."""
from pathlib import Path
import hashlib,json,re
import pefile,capstone
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 rows=json.loads((HERE/'windows-results.json').read_bytes());old=json.loads((ROOT/'analysis/reimplementation/twain-edit-palette/windows-results.json').read_bytes());unchanged=[];artifacts=[]
 for row in rows:
  label=row['kind']+'-'+row['arch'];prior=next(r for r in old if r['kind']==row['kind'] and r['arch']==row['arch'])
  for name,item in row['artifacts'].items():
   path=HERE/'windows'/label/name;raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==item['sha256'];p=pefile.PE(data=raw)
   if raw==(ROOT/'analysis/reimplementation/twain-edit-palette/windows'/label/name).read_bytes():unchanged.append(label+'/'+name)
   if row['kind'] not in ('capture','unbound'):continue
   x86=row['arch']=='x86';decoder=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if x86 else capstone.CS_MODE_64);SSE=[];instructions=0
   for section in p.sections:
    if section.Characteristics&0x20000000:
     for ins in decoder.disasm(section.get_data(),p.OPTIONAL_HEADER.ImageBase+section.VirtualAddress):
      instructions+=1
      if re.search(r'\b[xyz]mm\d+\b',ins.op_str):SSE.append(dict(address=hex(ins.address),instruction=ins.mnemonic+' '+ins.op_str))
   if x86:assert not SSE
   if name.endswith('.ds'):
    exports=p.DIRECTORY_ENTRY_EXPORT.symbols;assert len(exports)==1 and exports[0].name==b'DS_Entry' and exports[0].ordinal==1 and not exports[0].forwarder
   artifacts.append(dict(kind=row['kind'],arch=row['arch'],name=name,bytes=len(raw),sha256=item['sha256'],instructions_decoded=instructions,SSE_operands=len(SSE),unwind_records=item['unwind_records']))
 assert len(unchanged)==6
 before=(HERE/'before/driver_reimplementation/native/twain_core.h').read_text();current=(ROOT/'driver_reimplementation/native/twain_core.h').read_text()
 packed=lambda s:s[s.index('#pragma pack(push,2)'):s.index('#pragma pack(pop)')]
 assert packed(current).replace('struct tw_element8 { uint8_t index,red,green,blue; };\nstruct tw_palette8 { uint16_t count,type; struct tw_element8 colors[256]; };\n','')==packed(before)
 for name in ('tw_page','tw_backend','tw_scan_request'):
  pattern=r'struct '+name+r' \{.*?\};';assert re.search(pattern,current,re.S).group()==re.search(pattern,before,re.S).group()
 result=dict(result='PASS-static-palette8-ABI-and-cross-build-audit',prior_PE_files_unchanged=unchanged,artifacts=artifacts,existing_packed_ABI_unchanged=True,tw_page_backend_request_unchanged=True,new_palette8_bytes=1028,new_element8_bytes=4,x86_SSE_operands=0,Windows_execution=False,driver_complete=False)
 (HERE/'instruction-audits.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
