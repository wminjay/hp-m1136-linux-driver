"""Audit original framing observations, independent receiving and open scope."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tarfile

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',documents=10,streams=48,records=2298,rasters=256,tags=46,bridges=7,bridge_pages=29,rejections=927,contracts=20,guards=4164)
EXPORTS={'pz_create','pz_destroy','pz_write','pz_finish','pz_abort','pz_status','pz_vector','pz_tag_next','pz_tag_find','pz_tag_uint','pz_tag_int','pz_raster24'}


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def read(name):return json.loads((HERE/name).read_text())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def source(name):return ROOT/('driver_reimplementation/native/'+name if name.startswith('print_') else name)


def inputs():
    import pefile
    base=read('baseline.json');previous=ROOT/base['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert base['implementation_commit']==checkpoint['implementation_commit']=='9413cbd275f7641e3dfb1c5d3a5a2758cce67a61'
    assert base['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for name,wanted in base['sources'].items():
        if digest(ROOT/name)!=wanted:changed.append(name);assert digest(HERE/'before'/name)==wanted,name
    assert set(changed)=={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    for name,wanted in checkpoint['manifests'].items():assert pin((previous/name).read_bytes())==wanted
    evidence=json.loads((previous/'evidence-pins.json').read_text())
    for name,wanted in evidence.items():assert pin((previous/name).read_bytes())==wanted,name
    original=read('original-01/validation.json');assert original==read('original-reproduced/validation.json')
    assert original['method']=='original-GC32-framing-with-dispatch-fixture-and-original-tag-accessors'
    assert original['original_sha256']==digest(ROOT/'extracted/drv32/HPM1210GC.dll')=='346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'
    assert original['documents']==10 and original['record_events']==235 and original['framing_runs']==20 and original['tag_cases']==46
    assert not original['renderer_executed'] and not original['spooler_jobs']
    data=(HERE/'original-01/cases.bin').read_bytes();assert data==(HERE/'original-reproduced/cases.bin').read_bytes()
    assert pin(data)==dict(bytes=original['fixture_bytes'],sha256=original['fixture_sha256'])==dict(bytes=1369843,sha256='0fbc4979d27fab6b43cd3727e354f52cbea4fce0880dcb303964eb4277fd55dc')
    offset=16;assert data[:8]==b'PZREF01\0' and struct.unpack_from('<II',data,8)==(10,46)
    for index,row in enumerate(original['documents_detail']):
        case,n,count=struct.unpack_from('<III',data,offset);offset+=12;wire=data[offset:offset+n];offset+=n
        assert case==index and pin(wire)['sha256']==row['source_sha256'] and wire==(previous/'original-01'/f'case-{index:02d}.zimf').read_bytes()
        assert count==len(row['records'])
        for record in row['records']:
            mn,en,kind,flags=struct.unpack_from('<4I',data,offset);assert (mn,en,kind,flags)==tuple(record[k] for k in ('metadata_bytes','external_bytes','kind','flags'))
            assert data[offset+16:offset+48].hex()==record['metadata_sha256'] and data[offset+48:offset+80].hex()==record['external_sha256'];offset+=80
        assert [run['framed'] for run in row['runs']]==[False,True]
        for run in row['runs']:
            assert all(c['stdcall_stack'] and c['nonvolatile_registers'] for c in run['calls'])
            assert run['calls'][0]['export']=='ImfStartDoc' and run['calls'][-1]['export']=='ImfEndDoc'
            assert all(c['returned']==1 for c in run['calls'] if c['export']=='ImfWritePrinter')
    for row in original['tags']:
        id,type,unit,n,bytes_,unsigned,signed=struct.unpack_from('<7I',data,offset)
        assert (id,type,unit,n,bytes_,unsigned,signed)==tuple(row[k] for k in ('id','type','unit','wire_bytes','bytes','unsigned','signed'))
        assert data[offset+28:offset+60].hex()==row['sha256'];offset+=60
        assert pin(data[offset:offset+n])==dict(bytes=n,sha256=row['wire_sha256']);offset+=n
        assert all(c['stdcall_stack'] and c['nonvolatile_registers'] for c in row['calls'])
        assert [c['export'] for c in row['calls']]==['ZTagCreateBlock','ZTagAddElement','ZTagGetBlock','ZTagGetElement','ZTagGetUINT','ZTagGetINT','ZTagCloseBlock']
    assert offset==len(data)
    host=read('host-01/validation.json');pi=read('pi-01/validation.json');native=read('windows-observation.json');media=read('windows-01/media.json')
    assert host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED) and host['fixture_sha256']==original['fixture_sha256']
    assert pi['native']==dict(O0=EXPECTED,O2=EXPECTED) and pi['result']=='passed' and read('pi-01/ssh-result.json')['exit']==0
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    for name,wanted in host['sources'].items():assert digest(source(name))==digest(HERE/'host-01'/name)==wanted,name
    for name,wanted in pi['source_sha256'].items():assert digest(HERE/'original-01/cases.bin' if name=='cases.bin' else source(name))==wanted,name
    assert native['evidence_kind']=='manual-transcription-from-CUA-console-not-exported-guest-logs' and native['result']==EXPECTED and native['exit']==0
    assert native['own_prompt_closed'] and native['original_ISO_restored']
    for name in ('original_binaries_loaded','renderer','original_Imf_ABI','spooler_jobs','real_USB','scanner_START','registered_HDEV',
                 'x86_executed','Windows_EULA_accepted','Windows_installed','original_paused_VM_modified','driver_complete'):
        assert native[name] is False,name
    assert media['ISO_pin']==native['ISO_pin']==pin(Path(media['ISO']).read_bytes())
    assert not media['original_binaries'] and not media['renderer'] and not media['spooler_jobs']
    assert set(media['files'])=={'m1136_zimf_receiver.dll','m1136_zimf_test.exe','cases.bin','go.cmd'}
    for name,wanted in media['files'].items():assert pin((HERE/'windows-01/media'/name).read_bytes())==wanted,name
    package=read('delivery-02/validation.json');assert package['result']=='passed-isolated-source-rebuild' and not package['original_binaries'] and not package['full_driver']
    bundle=HERE/'delivery-02/m1136-zimf-source.tar.gz';assert pin(bundle.read_bytes())==package['bundle']
    with tarfile.open(bundle,'r:gz') as archive:
        names=set()
        for member in archive.getmembers():
            assert member.isfile() and not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
            payload=archive.extractfile(member).read();names.add(member.name)
            if member.name=='manifest.json':assert json.loads(payload)==package['members'];continue
            assert pin(payload)==package['members'][member.name]
            if member.name!='README.md':assert pin((HERE/'original-01/cases.bin' if member.name=='cases.bin' else ROOT/member.name).read_bytes())==package['members'][member.name]
        assert names==set(package['members'])|{'manifest.json'}
    builds=[]
    for arch,machine,directory in (('x86',0x14c,'x86-final-02'),('x64',0x8664,'x64-final')):
        build=read(directory+'/build-result.json');reproduced=HERE/'delivery-02'/('reproduced-'+arch)
        assert build==json.loads((reproduced/'build-result.json').read_text())
        assert build['independent_receiver'] and not build['original_binary_included'] and not build['original_Imf_ABI'] and not build['renderer'] and not build['spooler_jobs']
        for name,wanted in build['sources'].items():assert digest(source(name))==digest(HERE/directory/name)==wanted,name
        for name,wanted in build['artifacts'].items():
            raw=(HERE/directory/name).read_bytes();assert pin(raw)==wanted and raw==(reproduced/name).read_bytes()
            if arch=='x64':assert native['artifacts'][name]==wanted and pin((HERE/'windows-01/media'/name).read_bytes())==wanted
            pe=pefile.PE(data=raw);assert pe.FILE_HEADER.Machine==machine and pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            imports={entry.dll.decode():[i.name.decode() for i in entry.imports] for entry in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])}
            if name.endswith('.dll'):
                assert not imports and {e.name.decode() for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}==EXPORTS
            else:assert set(imports)=={'KERNEL32.dll'}
        builds.append(dict(arch=arch,artifacts=build['artifacts']))
    return dict(changed_existing=sorted(changed),baseline_sources=len(base['sources']),previous_evidence_files=len(evidence),
        original_framing_runs=20,original_record_events=235,original_tag_cases=46,streams=48,bridged_documents=7,bridged_pages=29,
        rejections=927,contracts=20,guards=4164,Pi_ELF32_O0_O2=True,WinPE_receiver_DLL=True,builds=builds,
        previous_production_changed=False,original_renderer_executed=False,original_Imf_ABI=False,renderer=False,
        final_ZJS_connected=False,spooler_jobs=False,registered_HDEV=False,x86_native=False,driver_complete=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-receiver-inputs',**result)));return
    if a.seal:
        assert not (HERE/'checkpoint.json').exists() and not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit implementation first'
        (HERE/'audit-result.json').write_text(json.dumps(result,indent=2)+'\n')
        names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0');sources={n:digest(ROOT/n) for n in sorted(names) if n}
        (HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n');excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
        evidence={str(path.relative_to(HERE)):pin(path.read_bytes()) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name not in excluded and '__pycache__' not in path.parts and not ('source' in path.relative_to(HERE).parts and path.relative_to(HERE).parts[0].startswith('delivery-'))}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        receipt=dict(implementation_commit=commit,sources=len(sources),evidence_files=len(evidence),manifests={n:pin((HERE/n).read_bytes()) for n in ('current-source-pins.json','evidence-pins.json')},**result)
        (HERE/'checkpoint.json').write_text(json.dumps(receipt,indent=2)+'\n')
    receipt=read('checkpoint.json')
    for n,wanted in receipt['manifests'].items():assert pin((HERE/n).read_bytes())==wanted
    for n,wanted in read('current-source-pins.json').items():assert digest(ROOT/n)==wanted,n
    for n,wanted in read('evidence-pins.json').items():assert pin((HERE/n).read_bytes())==wanted,n
    print(json.dumps(dict(result='passed-sealed-receiver',commit=receipt['implementation_commit'],**result)))


if __name__=='__main__':main()
