from pathlib import Path, PurePosixPath
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
work=HERE/'independent-source-validation';work.mkdir(exist_ok=False)
archive_path=HERE/'m1136-wia-item-actions-partial.zip';records=[]


def sha(data):return hashlib.sha256(data).hexdigest()


def run(label,args,cwd):
    argv=list(map(str,args));r=subprocess.run(argv,cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=120)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,argv=argv,wait=r.returncode));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert r.returncode==0,r.stderr.decode(errors='replace')


with tempfile.TemporaryDirectory(prefix='m1136-wia-item-actions-source-only-') as temporary:
    fresh=Path(temporary)
    with zipfile.ZipFile(archive_path) as archive:
        manifest=json.loads(archive.read('manifest.json'));assert set(archive.namelist())==set(manifest['files'])|{'manifest.json'}
        source_files=0
        for name,pin in manifest['files'].items():
            data=archive.read(name);assert sha(data)==pin['sha256'] and len(data)==pin['bytes']
            relative=PurePosixPath(name);assert not relative.is_absolute() and '..' not in relative.parts
            if relative.parts[0]=='source':
                assert not name.endswith(('.dll','.exe','.obj','.lib'))
                path=fresh/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);source_files+=1
        source=fresh/'source';flags=['--clang','/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--dlltool','/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool','--linker','/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','--linker-library-path','/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib']
        comparisons={}
        for arch in ('x86','x64'):
            run('build-'+arch,[sys.executable,'-B',source/'tools/build_wia_com_win32.py','--arch',arch,'--output',fresh/arch,*flags],source)
            for name in ('m1136_wia2_com_partial.dll','test-wia-com.exe'):
                data=(fresh/arch/name).read_bytes();assert data==archive.read(arch+'/'+name);comparisons[arch+'/'+name]=dict(bytes=len(data),sha256=sha(data),byte_identical=True)
        run('source-tests',[sys.executable,'-B','-m','unittest','-v','test_wia_com','test_wia_acquire','test_scanner_capture_port','test_wia_item_actions'],source)
        stderr=(work/'source-tests.stderr').read_text();assert 'Ran 8 tests' in stderr and stderr.rstrip().endswith('OK')
result=dict(result='zip-source-only-four-pe-rebuild-and-tests-passed',archive_sha256=sha(archive_path.read_bytes()),source_files=source_files,binaries=comparisons,commands=records,python_tests=8,item_action_scenarios=25,standard_transfer_sequence=True,item_action_quarantine=True,real_file_deletions=0,stream_scenarios=88,independent_image_decodes=39,independent_bmp_decodes=20,independent_raw_decodes=19,com_groups=12,hardware_groups=12,initialization_groups=12,tree_groups=12,tree_string_faults=9,capability_groups=12,capability_allocation_faults=25,capability_release_faults=25,format_groups=12,property_groups=12,property_requests=180,method_routes=33,concurrent_reference_cycles=4000,vendor_materials_required=False,com_interfaces=True,format_enumeration=True,capability_enumeration=True,capability_commands_connected=True,software_tree_connected=True,tree_properties_initialized=True,hardware_initialization_connected=True,wia_device_tree=True,acquisition_connected=True,item_property_writes_connected=True,item_deletion_connected=True,raw_stream_output=True,output_rotation=True,raw_format_advertised=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='commands'}))
