from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
revision=json.loads((HERE/'revision-verification.json').read_text());host=json.loads((HERE/revision['host']/'result.json').read_text());payload={}
for name in host['sources']:
    if name in ('tools/scan_port_pi_validate.py','tools/scan_port_pi_validate_remote.py'):continue
    payload['source/'+name]=(ROOT/name).read_bytes()
with zipfile.ZipFile(ROOT/'analysis/reimplementation/wia-properties/m1136-wia-properties-partial.zip') as old:license=old.read('GPL-2.0.txt')
for prefix in ('','source/'):
    payload[prefix+'BUILD.md']=(HERE/'package/BUILD.md').read_bytes();payload[prefix+'GPL-2.0.txt']=license
for arch in ('x86','x64'):
    p=HERE/('windows-'+arch+'-current')
    for name in ('m1136_scanner_port_partial.dll','test-scanner-port.exe'):payload[arch+'/'+name]=(p/name).read_bytes()
    for name in ('build-result.json','static-verification.json'):payload['evidence/'+arch+'-'+name]=(p/name).read_bytes()
for label,p in [('host-result.json',HERE/revision['host']/'result.json'),('pi-result.json',HERE/revision['pi']/'ssh.stdout'),('abi-layout-probe.json',HERE/'abi-layout-probe-current/result.json'),('revision-verification.json',HERE/'revision-verification.json')]:payload['evidence/'+label]=p.read_bytes()
manifest=dict(result='existing-port-capture-source-package',files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in sorted(payload.items())},existing_port_capture=True,wia_stream_connected=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
payload['manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode();path=HERE/'m1136-scan-existing-port-partial.zip'
with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
    for n,b in sorted(payload.items()):
        item=zipfile.ZipInfo(n,(2026,11,26,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;archive.writestr(item,b)
result=dict(path=str(path.relative_to(ROOT)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),files=len(payload),source_files=sum(n.startswith('source/') for n in payload),existing_port_capture=True,wia_stream_connected=False,pe_executions=0,physical_scan_executed=False,driver_complete=False)
(HERE/'package-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
