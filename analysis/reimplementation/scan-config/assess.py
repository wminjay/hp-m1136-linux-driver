from pathlib import Path
import hashlib,json,os,struct
from tools.scan_configure_verify import verify
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
work=HERE/'execution/20261126-182039-5f9d65';received=work/'received';root=json.loads((work/'root-result.json').read_text())
stdout=(received/'root/child.stdout').read_bytes();stderr=(received/'root/child.stderr').read_bytes();external=json.loads(stdout)
checked=verify(received/'output',stdout,stderr,root['child_wait'],external['plan'],expected_ids=(os.geteuid(),os.getegid()))
assert checked['classification']==root['verification']['classification'] and checked['manifest_sha256']==root['verification']['manifest_sha256']
events=[json.loads(line) for line in (received/'output/events.jsonl').read_bytes().splitlines()]
calls=[e for e in events if e['event']=='native-return'];assert all(e['result']==e['native']['result']==e['native']['native_rc']==0 for e in calls)
writes={k:[e['native']['raw_count'] for e in calls if e['context']==k and e['operation']=='write'] for k in ('query','capture')}
reads={k:[e['native']['raw_count'] for e in calls if e['context']==k and e['operation']=='read'] for k in ('query','capture')}
assert writes=={'query':[32],'capture':[32,32,100,32]} and sum(map(sum,writes.values()))==228 and sum(map(sum,reads.values()))==228
controls=[json.loads(line) for line in (received/'root/events.jsonl').read_bytes().splitlines()];assert [e['sequence'] for e in controls]==list(range(len(controls)))
assert controls[0]['event']=='window-begin' and controls[-1]['event']=='window-finished'
assert controls[0]['units'].keys()==root['units'].keys() and all(controls[0]['units'][n]['ActiveState']==root['units'][n]['ActiveState']=='active' for n in root['units'])
stops=[e for e in controls if e['event']=='stop-return'];starts=[e for e in controls if e['event']=='start-return']
assert all(e['returncode']==e['stdout_bytes']==e['stderr_bytes']==0 for e in stops+starts)
assert len(stops)==2 and [e['unit'] for e in stops]==['cups.socket','airsaned.service'] and len(starts)==4
assert hashlib.sha256((received/'libscan_usb_linux.so').read_bytes()).hexdigest()=='ddb4771ddb1c60ce52b22300eb3a47d5b35d5cca92a9b9a02324596cc353b1d3'
requested=(received/'output/requested-settings.bin').read_bytes();baseline=(received/'output/reviewed-template.bin').read_bytes();original=struct.unpack('>25I',baseline);selected=struct.unpack('>25I',requested)
changes={str(4*i):[old,new] for i,(old,new) in enumerate(zip(original,selected)) if old!=new};assert set(changes)=={'12','60','72','76','96'}
assessment=dict(result='real-configure-lock-set-release-verified',verification=checked,native_calls=len(calls),native_writes=writes,native_reads=reads,confirmed_out_bytes=228,confirmed_in_bytes=228,requested_words=list(selected),changed_offsets=changes,child_wait=root['child_wait'],root_wait=0,ssh_wait=0,services_restored=True,original_active_set_restored=True,control_events=len(controls),explicit_stop_calls=len(stops),startup_calls=len(starts),scan_start_sent=False,image_captured=False,settings_readback_performed=False,driver_complete=False)
(work/'assessment.json').write_text(json.dumps(assessment,indent=2)+'\n');print(json.dumps(assessment,indent=2))
