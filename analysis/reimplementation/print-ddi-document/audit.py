"""Audit the original ZIMF document/raster bridge and its remaining gaps."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',device_oracles=160,device_scenarios=113,document_oracles=10,pages=46,resets=3,
    io_failures=34,allocation_failures=6,invalid_states=21,document_guard_checks=459)
CHANGED={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md',
    'driver_reimplementation/native/print_ddi.c','driver_reimplementation/native/print_ddi.h',
    'driver_reimplementation/native/print_ddi_internal.h','driver_reimplementation/native/print_ddi_win32.c',
    'test_print_ddi_cases.c','test_print_ddi_cases.h','test_print_ddi_windows.c','tools/build_print_ddi_win32.py'}


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def read(name):return json.loads((HERE/name).read_text())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def source(name):return ROOT/('driver_reimplementation/native/'+name if name.startswith('print_') else name)


def inputs():
    import pefile
    base=read('baseline.json');previous=ROOT/base['previous_stage'];receipt=json.loads((previous/'checkpoint.json').read_text())
    assert base['implementation_commit']==receipt['implementation_commit']=='622f7829a0cb0685234634ac140ed726a9ff84cd'
    assert base['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for name,wanted in base['sources'].items():
        if digest(ROOT/name)!=wanted:changed.append(name);assert digest(HERE/'before'/name)==wanted,name
    assert set(changed)==CHANGED
    for name,wanted in receipt['manifests'].items():assert pin((previous/name).read_bytes())==wanted
    old=json.loads((previous/'evidence-pins.json').read_text())
    for name,wanted in old.items():assert pin((previous/name).read_bytes())==wanted,name
    original=read('original-01/validation.json');assert original==read('original-reproduced/validation.json')
    assert original['cases']==10 and original['pages']==46 and len(original['records'])==10
    assert original['method']=='bounded-original-SD32-and-GC32-tag-instructions-with-explicit-heap-output-fixtures'
    for row in original['images'].values():assert pin((ROOT/row['path']).read_bytes())=={k:row[k] for k in ('bytes','sha256')}
    data=(HERE/'original-01/cases.bin').read_bytes();assert data==(HERE/'original-reproduced/cases.bin').read_bytes()
    assert pin(data)==dict(bytes=original['bytes'],sha256=original['sha256'])==dict(bytes=1174518,sha256='75e628451fafeb3114369e3806119d370f5070bc04e1413ae5d7ab1fb39a6962')
    resets=0
    for row in original['records']:
        index=row['index'];wire=(HERE/'original-01'/f'case-{index:02d}.zimf').read_bytes()
        assert wire==(HERE/'original-reproduced'/f'case-{index:02d}.zimf').read_bytes()
        assert pin(wire)==dict(bytes=row['bytes'],sha256=row['sha256']) and sum(row['write_lengths'])==len(wire)
        assert all(c['stdcall_stack'] and c['nonvolatile_registers'] for c in row['calls'])
        if row['reset_after'] is not None:
            resets+=1;assert row['original_reset_return']==(0 if row['reset_after']==0 else 1)
        offset=4;previous_size=0;kinds=[];assert wire[:4]==b'ZIMF'
        while offset<len(wire):
            magic,n,external,prev,kind,flags,unused,vectors=struct.unpack_from('<8I',wire,offset)
            assert magic==0xdca99acd and 32<=n<=len(wire)-offset and external<=n-32 and prev==previous_size and unused==0
            if kind==9:assert vectors==3 and struct.unpack_from('<4I',wire,offset+32)==(48,88,104,228)
            kinds.append(kind);offset+=n;previous_size=n
        assert offset==len(wire) and kinds.count(9)==kinds.count(2)==kinds.count(3)==row['pages']
        assert kinds[-1]==0 and struct.unpack_from('<I',wire,len(wire)-12)[0]==0xffffffff
    assert resets==3
    host=read('host-final/validation.json');pi=read('pi-final/validation.json');abi=read('abi-02/validation.json')
    assert host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED)
    assert pi['result']=='passed' and pi['native']==dict(O0=EXPECTED,O2=EXPECTED)
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    assert read('pi-final/ssh-result.json')['exit']==0
    for name,wanted in host['sources'].items():assert digest(ROOT/name)==wanted,name
    for name,wanted in pi['source_sha256'].items():
        path=previous/'original-01/cases.bin' if name=='cases.bin' else HERE/'original-01/cases.bin' if name=='doc-cases.bin' else source(name)
        assert digest(path)==wanted,name
    assert abi['assertions_per_arch']==198 and abi['architectures']==['x86','x64']
    assert abi['header_sha256']==digest(source('print_ddi.h'))
    assert abi['SDK_winddi_sha256']==digest(previous/'winddi.reference.h')
    native=read('windows-observation.json');media=read('windows-01/media.json')
    assert native['evidence_kind']=='manual-transcription-from-CUA-console-not-exported-guest-logs' and native['exit']==0
    assert native['document_model']==dict(oracle=10,pages=46,resets=3,io_failures=34,allocation_failures=6,invalid_states=21,guards=459)
    assert native['device_model']==dict(oracle=160,scenarios=113,allocations=566,bitmaps=1302,palettes=186,guards=566)
    assert native['native_PDEV']==80 and native['native_hatch_bitmaps']==480 and native['retired_handle_checks']==560
    assert native['native_hatch_readbacks']==0 and native['native_ResetPDEV_pairs']==1
    assert native['own_prompt_closed'] and native['original_ISO_restored']
    for name in ('Windows_EULA_accepted','Windows_installed','original_paused_VM_modified','production_WritePrinter_calls',
                 'real_USB','scanner_START','spooler_job','x86_executed','original_SD_executed_natively','registered_HDEV','driver_complete'):
        assert native[name] is False,name
    assert native['ISO_pin']==media['ISO_pin']==pin(Path(media['ISO']).read_bytes())
    for name,wanted in media['files'].items():assert pin((HERE/'windows-01/media'/name).read_bytes())==wanted
    assert set(media['files'])=={'m1136_print_device.dll','m1136_print_ddi_test.exe','HPM1210GC.dll','cases.bin','doc-cases.bin','go.cmd'}
    assert not media['production_WritePrinter_calls_by_client'] and not media['registered_HDEV'] and not media['spooler_jobs']
    package=read('delivery-02/validation.json');assert package['result']=='passed-isolated-source-rebuild'
    assert not package['acquired_binaries'] and not package['SDK_headers'] and not package['full_driver']
    bundle=HERE/'delivery-02/m1136-print-ddi-source.tar.gz';assert pin(bundle.read_bytes())==package['bundle']
    with tarfile.open(bundle,'r:gz') as archive:
        names=set()
        for item in archive.getmembers():
            assert item.isfile() and not Path(item.name).is_absolute() and '..' not in Path(item.name).parts
            payload=archive.extractfile(item).read();names.add(item.name)
            if item.name=='manifest.json':assert json.loads(payload)==package['members'];continue
            assert pin(payload)==package['members'][item.name]
            path=previous/'original-01/cases.bin' if item.name=='cases.bin' else HERE/'original-01/cases.bin' if item.name=='doc-cases.bin' else ROOT/item.name
            if item.name!='README.md':assert pin(path.read_bytes())==package['members'][item.name],item.name
        assert names==set(package['members'])|{'manifest.json'}
    builds=[]
    order=[(0,'DrvEnablePDEV',44),(2,'DrvDisablePDEV',4),(1,'DrvCompletePDEV',8),(7,'DrvResetPDEV',8),
        (3,'DrvEnableSurface',4),(4,'DrvDisableSurface',4),(35,'DrvStartDoc',12),(34,'DrvEndDoc',8),(33,'DrvStartPage',4),(32,'DrvSendPage',4)]
    for arch,machine in (('x86',0x14c),('x64',0x8664)):
        directory=HERE/'delivery-02'/('reproduced-'+arch);build=json.loads((directory/'build-result.json').read_text())
        assert build['DDI_entries']==10 and not build['full_print_DDI'] and build['downstream_original_GC_required'] and not build['spooler_jobs']
        for name,wanted in build['sources'].items():assert digest(source(name))==digest(directory/name)==wanted,name
        for name,wanted in build['artifacts'].items():
            raw=(directory/name).read_bytes();assert pin(raw)==wanted and raw==(HERE/(arch+'-final')/name).read_bytes()
            if arch=='x64':assert native['artifacts'][name]==wanted
            pe=pefile.PE(data=raw);assert pe.FILE_HEADER.Machine==machine and pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            imports={entry.dll.decode():[i.name.decode() for i in entry.imports] for entry in pe.DIRECTORY_ENTRY_IMPORT}
            if name.endswith('.dll'):
                assert [(e.ordinal,e.name.decode()) for e in pe.DIRECTORY_ENTRY_EXPORT.symbols]==[(6,'DrvDisableDriver'),(7,'DrvEnableDriver'),(8,'DrvQueryDriverInfo')]
                assert set(imports)=={'KERNEL32.dll','GDI32.dll','WINSPOOL.DRV','HPM1210GC.dll'}
                assert imports['HPM1210GC.dll']==['WritePrinter'] and imports['WINSPOOL.DRV']==['GetPrinterDataA']
                assert 'EngCheckAbort' in imports['GDI32.dll'] and 'WritePrinter' not in imports.get('WINSPOOL.DRV',[])
                symbols={m[1]:int(m[2],16) for m in (re.match(r'\s+[0-9A-Fa-f]+:[0-9A-Fa-f]+\s+(\S+)\s+([0-9A-Fa-f]+)',line) for line in (directory/'core.map').read_text().splitlines()) if m}
                table=symbols['_functions' if arch=='x86' else 'functions']-pe.OPTIONAL_HEADER.ImageBase
                for i,(index,function,stack) in enumerate(order):
                    fmt='<II' if arch=='x86' else '<I4xQ';actual=struct.unpack(fmt,pe.get_data(table+i*(8 if arch=='x86' else 16),8 if arch=='x86' else 16))
                    symbol='_'+function+'@'+str(stack) if arch=='x86' else function
                    assert actual==(index,symbols[symbol]),(arch,index,function)
            else:assert set(imports)=={'KERNEL32.dll'}
        builds.append(dict(arch=arch,artifacts=build['artifacts']))
    return dict(changed_existing=sorted(changed),baseline_sources=len(base['sources']),previous_evidence_files=len(old),
        original_document_cases=10,original_pages=46,ResetPDEV_cases=3,original_pending_Reset_return=0,candidate_pending_Reset_return=1,
        model_IO_failure_cases=34,model_allocation_failure_cases=6,model_invalid_state_cases=21,document_guards=459,
        Pi_ELF32_O0_O2=True,WinPE_document_model=True,WinPE_native_PDEV=80,DDI_entries=10,original_DDI_entries=24,
        builds=builds,production_GC_WritePrinter_executed=False,registered_HDEV=False,spooler_jobs=False,
        x86_native=False,native_pixel_readback=False,independent_GC_output=False,full_print_DDI=False,driver_complete=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-document-inputs',**result)));return
    if a.seal:
        assert not (HERE/'checkpoint.json').exists() and not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit implementation first'
        (HERE/'audit-result.json').write_text(json.dumps(result,indent=2)+'\n')
        names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
        sources={name:digest(ROOT/name) for name in sorted(names) if name};(HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
        excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
        evidence={str(path.relative_to(HERE)):pin(path.read_bytes()) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name not in excluded and '__pycache__' not in path.parts and not ('source' in path.relative_to(HERE).parts and path.relative_to(HERE).parts[0].startswith('delivery-'))}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        receipt=dict(implementation_commit=commit,sources=len(sources),evidence_files=len(evidence),manifests={name:pin((HERE/name).read_bytes()) for name in ('current-source-pins.json','evidence-pins.json')},**result)
        (HERE/'checkpoint.json').write_text(json.dumps(receipt,indent=2)+'\n')
    receipt=read('checkpoint.json')
    for name,wanted in receipt['manifests'].items():assert pin((HERE/name).read_bytes())==wanted
    for name,wanted in read('current-source-pins.json').items():assert digest(ROOT/name)==wanted,name
    for name,wanted in read('evidence-pins.json').items():assert pin((HERE/name).read_bytes())==wanted,name
    print(json.dumps(dict(result='passed-sealed-document-bridge',commit=receipt['implementation_commit'],**result)))


if __name__=='__main__':main()
