"""Audit request routing against original bytes and both provisional PE builds."""
from pathlib import Path
import csv,hashlib,importlib.util,json
import capstone,pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('prior_audit',HERE.parent/'language-monitor-counting/audit.py')
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
prior.HERE=HERE
def sha(data):return hashlib.sha256(data).hexdigest()
def http_contract():
    """Keep the next missing path's static ABI separate from implemented routes."""
    records=[]
    for arch,folder,version,targets in (
        ('x86','drv32','14c-f6ada9fbe1',(0x4740,0x4940,0x49d0,0x4a60,0x4a90)),
        ('x64','drv64','8664-45b4c73421',(0x7910,0x7c00,0x7cd0,0x7d90,0x7e50))):
        path=ROOT/'extracted'/folder/'HPM1210LM.dll';data=path.read_bytes()
        pe=pefile.PE(data=data);base=pe.OPTIONAL_HEADER.ImageBase
        source=ROOT/'analysis/full-driver/decompiled'/('HPM1210LM.dll-'+version)
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((source/'functions.tsv').open(),delimiter='\t')}
        md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64)
        functions=[]
        for rva in targets:
            # The x86 decompiler omitted these two executable functions.
            # Their final ret instructions and following INT3 padding establish
            # the ranges; preserve the actual bytes rather than invent C.
            length={0x4a60:0x22,0x4a90:0x63}.get(rva,sizes.get(rva))
            assert length
            code=pe.get_data(rva,length);name=f'{arch}-http-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in md.disasm(code,base+rva)))
            functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),sha256=sha(data),
            pseudocode_sha256=sha((source/'pseudocode.c').read_bytes()),functions=functions))
    result=dict(result='static-contract-only-not-implemented',mapping='zlmsflimflam',
        magic=0x3a9eef78,peer_pid_offset=4,
        request_blocks=[dict(offset=8,request_event=0x1c,reply_event=0x120),
                        dict(offset=0x224,request_event=0x238,reply_event=0x33c)],
        block_fields=dict(data_offset=0,length=4,result=8,last_error=12,transferred=16),
        peer_stop_event=0x440,document_name=0x544,event_name_capacity=260,
        original_callback_arguments=['port state','mapping base + DWORD data offset','DWORD length','address of DWORD transferred'],
        x64_argument_registers=['RCX','RDX','R8D','R9'],
        x86_callback='four stack arguments; caller removes 16 bytes',
        decompiler_correction='x64 pseudocode omits three callback arguments; native instructions establish the four-argument call',
        x86_omitted_functions=[dict(rva=0x4a60,role='read-thread entry'),dict(rva=0x4a90,role='shared request pump')],
        originals=records,code_blocks=sum(len(r['functions']) for r in records),
        Windows_execution=False,implemented=False,driver_complete=False)
    (HERE/'http-shared-contract.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
def main():
    contract=prior.originals()
    contract['differences']=[s for s in contract['differences'] if 'special HTTP/AppRequest/PJLPass' not in s]
    contract['differences'].append('HTTP shared-memory request remains rejected with error50; PJLPass/AppRequest use original forced-class3 dispatch')
    records=[]
    for arch,folder,rva,expected in (
        ('x86','drv32',0x30c3,'c7833403000003000000'),
        ('x64','drv64',0x4118,'41c7852004000003000000')):
        path=ROOT/'extracted'/folder/'HPM1210LM.dll'
        data=path.read_bytes();pe=pefile.PE(data=data)
        instruction=bytes.fromhex(expected)
        assert pe.get_data(rva,len(instruction))==instruction
        literals=[]
        for name in ('ZlmsPJLPass','ZlmsAppRequest','ZlmsHttpServer'):
            for encoding in ('ascii','utf-16-le'):
                literal=(name+'\0').encode(encoding)
                at=data.find(literal);assert at>=0
                literals.append(dict(name=name,encoding=encoding,rva=pe.get_rva_from_offset(at),bytes=literal.hex()))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),sha256=sha(data),
                            force_class3=dict(rva=rva,bytes=expected),literals=literals))
    contract['request_dispatch']=dict(prefixes=['ZlmsPJLPass','ZlmsAppRequest'],case_sensitive=True,
        suffix_allowed=True,channel_mode_has_precedence=True,port_probe_skipped=True,
        startup_and_EndDoc_hooks_retained=True,originals=records,
        original_execution=False,Windows_execution=False)
    (HERE/'original-contract.json').write_text(json.dumps(contract,indent=2)+'\n')
    audit=prior.windows();http=http_contract()
    print(json.dumps(dict(original_code_blocks=contract['code_blocks'],request_variants=len(records),
        next_HTTP_static_blocks=http['code_blocks'],
        artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries']) for r in audit['artifacts']])))
if __name__=='__main__':main()
