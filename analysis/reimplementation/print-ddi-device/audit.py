"""Audit the partial device DDI, native resource observations and open scope."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',oracle_cases=160,scenarios=113,allocations=566,bitmaps=1302,palettes=186,guard_checks=566)


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def read(name):return json.loads((HERE/name).read_text())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def source(name):
    return ROOT/('driver_reimplementation/native/'+name if name.startswith('print_ddi') else name)


def inputs():
    import pefile
    baseline=read('baseline.json');previous=ROOT/baseline['previous_stage']
    checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert baseline['implementation_commit']==checkpoint['implementation_commit']=='245d6ddb0fa955e2b0059e230941ce2d16e60ce6'
    assert baseline['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for name,wanted in baseline['sources'].items():
        if digest(ROOT/name)!=wanted:
            changed.append(name);assert digest(HERE/'before'/name)==wanted,name
    assert set(changed)=={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    for name,wanted in checkpoint['manifests'].items():assert pin((previous/name).read_bytes())==wanted
    old=json.loads((previous/'evidence-pins.json').read_text())
    for name,wanted in old.items():assert pin((previous/name).read_bytes())==wanted,name
    original=read('original-01/validation.json');assert original==read('original-reproduced/validation.json')
    assert original['cases']==160 and original['method']=='bounded-x86-original-SD-PDEV-explicit-API-fixtures-not-Windows-loader'
    assert original['original_sha256']==digest(ROOT/'extracted/drv32/HPM1210SD.DLL')=='54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'
    fixture=(HERE/'original-01/cases.bin').read_bytes()
    assert len(fixture)==original['bytes']==379532 and hashlib.sha256(fixture).hexdigest()==original['fixture_sha256']=='31d76c3047847c5c3a76ccb395983903312d8ac1f332ff605c56805312e9721b'
    assert fixture==(HERE/'original-reproduced/cases.bin').read_bytes()
    assert len(original['records'])==160
    assert {row['dpi'] for row in original['records']}=={75,150,300,600,1200}
    assert {row['private_flags'] for row in original['records']}=={0,1,0x8000,0x8001}
    for row in original['records']:
        assert len(row['calls'])==2 and all(c['stdcall_stack'] and c['nonvolatile_registers'] for c in row['calls'])
    edges=read('copy-edges.json');assert edges==read('original-reproduced/copy-edges.json')
    assert [(r['requested'],r['original_copies']) for r in edges]==[(0,0),(-1,-1)]
    host=read('host-final-03/validation.json');pi=read('pi-03/validation.json');abi=read('abi-05/validation.json')
    assert host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED)
    assert pi['result']=='passed' and pi['native']==dict(O0=EXPECTED,O2=EXPECTED)
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    assert read('pi-03/ssh-result.json')['exit']==0
    for name,wanted in host['source_sha256'].items():assert digest(ROOT/name)==wanted,name
    for name,wanted in pi['source_sha256'].items():
        assert (hashlib.sha256(fixture).hexdigest() if name=='cases.bin' else digest(source(name)))==wanted,name
    assert abi['result']=='passed-public-SDK-ABI' and abi['assertions_per_arch']==198 and abi['architectures']==['x86','x64']
    assert abi['header_sha256']==digest(source('print_ddi.h'))
    assert abi['SDK_winddi_sha256']==digest(HERE/'winddi.reference.h')=='2e34ca6d2ca84ee908274ce360940ca91db7fd056952ed638733961d107311aa'
    native=read('windows-observation.json');assert native['evidence_kind']=='manual-transcription-from-CUA-console-not-exported-guest-logs'
    assert native['own_prompt_closed'] and native['original_ISO_restored'] and native['final_revision']=='04'
    for name in ('Windows_EULA_accepted','Windows_installed','original_paused_VM_modified','real_USB','scanner_START',
                 'spooler_job','registered_HDEV','x86_executed','original_SD_executed_natively','full_driver'):
        assert native[name] is False,name
    assert [r['exit'] for r in native['records']]==[1,1,0,0]
    for row in native['records']:
        media=read('windows-'+row['revision']+'/media.json');build=read(row['build']+'/build-result.json')
        assert row['artifacts']==build['artifacts'] and row['ISO_pin']==media['ISO_pin']
        assert pin(Path(media['ISO']).read_bytes())==media['ISO_pin'] and not media['original_DLLs_included']
        for name,wanted in media['files'].items():assert pin((HERE/('windows-'+row['revision'])/'media'/name).read_bytes())==wanted
        assert set(media['files'])=={'cases.bin','go.cmd','m1136_print_device.dll','m1136_print_ddi_test.exe'}
        if row['revision']!='01':
            assert row['palette_created'] and row['bitmap_created'] and row['display_DC']
            assert not row['EngLockSurface_before_display_DC'] and not row['EngLockSurface_after_display_DC']
            assert row['palette_error']==row['bitmap_error']==row['lock_error']==0
        if row['exit']==0:
            assert row['native_PDEV']==80 and row['native_hatch_bitmaps']==480
            assert row['hatch_readbacks']==row['registered_HDEV']==0 and row['ResetPDEV_pairs']==1
    final=native['records'][-1];assert final['per_device_hatch_handles_distinct'] and final['retired_handle_checks']==560
    package=read('delivery-01/validation.json');assert package['result']=='passed-isolated-source-rebuild'
    assert not package['acquired_binaries'] and not package['SDK_headers'] and not package['full_driver']
    assert pin((HERE/'delivery-01/m1136-print-ddi-source.tar.gz').read_bytes())==package['bundle']
    for name,wanted in package['members'].items():
        if name in ('cases.bin','README.md'):continue
        assert pin((ROOT/name).read_bytes())==wanted,name
    summaries=[]
    for arch,directory,machine in (('x86','x86-final',0x14c),('x64','x64-final-04',0x8664)):
        build=read(directory+'/build-result.json');reproduced=HERE/'delivery-01'/('reproduced-'+arch)
        assert build==json.loads((reproduced/'build-result.json').read_text())
        for name,wanted in build['sources'].items():assert digest(source(name))==wanted and digest(HERE/directory/name)==wanted,name
        assert build['DDI_entries']==6 and not build['full_print_DDI'] and not build['spooler_jobs'] and not build['original_binary_included']
        for name,wanted in build['artifacts'].items():
            raw=(HERE/directory/name).read_bytes();assert pin(raw)==wanted and raw==(reproduced/name).read_bytes()
            pe=pefile.PE(data=raw);assert pe.FILE_HEADER.Machine==machine and pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            imports={entry.dll.decode():[i.name.decode() for i in entry.imports] for entry in pe.DIRECTORY_ENTRY_IMPORT}
            if name.endswith('.dll'):
                exports=[(e.ordinal,e.name.decode()) for e in pe.DIRECTORY_ENTRY_EXPORT.symbols]
                assert exports==[(6,'DrvDisableDriver'),(7,'DrvEnableDriver'),(8,'DrvQueryDriverInfo')]
                assert set(imports)=={'KERNEL32.dll','GDI32.dll','WINSPOOL.DRV'}
                assert set(imports['GDI32.dll'])=={'EngCreatePalette','EngDeletePalette','EngCreateBitmap','EngAssociateSurface','EngDeleteSurface'}
                assert imports['WINSPOOL.DRV']==['GetPrinterDataA']
            else:assert set(imports)=={'KERNEL32.dll'}
        summaries.append(dict(arch=arch,artifacts=build['artifacts']))
    return dict(changed_existing=sorted(changed),baseline_sources=len(baseline['sources']),previous_evidence_files=len(old),
        original_SD32_cases=160,model_scenarios=113,SDK_assertions_per_arch=198,Pi_ELF32_O0_O2=True,
        WinPE_native_PDEV=80,WinPE_native_hatch_bitmaps=480,WinPE_retired_handle_checks=560,
        WinPE_native_hatch_pixel_readbacks=0,DDI_entries=6,original_DDI_entries=24,PE_builds=summaries,
        x86_native=False,registered_HDEV=False,spooler_jobs=False,full_DEVMODE=False,full_print_DDI=False,driver_complete=False)


def evidence_files():
    excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
    for path in sorted(HERE.rglob('*')):
        relative=path.relative_to(HERE)
        if not path.is_file() or path.name in excluded or '__pycache__' in path.parts:continue
        if relative.parts[0]=='sdk-headers' or relative.parts[:2]==('delivery-01','source'):continue
        yield str(relative),path


def main():
    p=argparse.ArgumentParser(description=__doc__);group=p.add_mutually_exclusive_group()
    group.add_argument('--preflight',action='store_true');group.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-partial-device-inputs',**result)));return
    if a.seal:
        assert not (HERE/'checkpoint.json').exists()
        assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit implementation first'
        (HERE/'audit-result.json').write_text(json.dumps(result,indent=2)+'\n')
        names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
        sources={name:digest(ROOT/name) for name in sorted(names) if name}
        (HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
        evidence={name:pin(path.read_bytes()) for name,path in evidence_files()}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        receipt=dict(implementation_commit=commit,sources=len(sources),evidence_files=len(evidence),
            manifests={name:pin((HERE/name).read_bytes()) for name in ('current-source-pins.json','evidence-pins.json')},**result)
        (HERE/'checkpoint.json').write_text(json.dumps(receipt,indent=2)+'\n')
    receipt=read('checkpoint.json')
    for name,wanted in receipt['manifests'].items():assert pin((HERE/name).read_bytes())==wanted
    for name,wanted in read('current-source-pins.json').items():assert digest(ROOT/name)==wanted,name
    for name,wanted in read('evidence-pins.json').items():assert pin((HERE/name).read_bytes())==wanted,name
    print(json.dumps(dict(result='passed-sealed-partial-device',commit=receipt['implementation_commit'],**result)))


if __name__=='__main__':main()
