"""Exercise PJL replies and reader policy with synthetic system, EndDoc, stream and base layers on the project Pi."""
import ast,base64,datetime,hashlib,os,secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.build_language_monitor_cache_win32 import SOURCES
from test_language_monitor_cache import CASES as CACHE_CASES,vector_bytes as cache_vector_bytes
from test_language_monitor_workers import CASES as WORKER_CASES
from test_language_monitor_reply import CASES as REPLY_CASES,expected_oracles
from test_language_monitor_system import CASES as SYSTEM_CASES
from test_language_monitor_end import CASES as END_CASES,vector_bytes as end_vector_bytes
from test_language_monitor_stream import CASES,vector_bytes
from test_language_monitor import CASES as BASE_CASES
FILES=tuple('driver_reimplementation/native/'+n for n in SOURCES)+('test_language_monitor_stream.c','test_language_monitor.c','test_language_monitor_end.c','test_language_monitor_system.c','test_language_monitor_reply.c','test_language_monitor_workers.c','test_language_monitor_cache.c')
def main():
    os.umask(0o077);stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/language-monitor-cache/pi-validation'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in FILES};files['vectors.bin']=vector_bytes();files['end-vectors.bin']=end_vector_bytes();files['cache-vectors.bin']=cache_vector_bytes();pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    for n,b in files.items():
        path=work/'sources'/n;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(b)
    save(work,'source-pins.json',pins)
    inputs=('test_language_monitor_cache.py','test_language_monitor_workers.py','test_language_monitor_reply.py','test_language_monitor_system.py','test_language_monitor_end.py','test_language_monitor_stream.py','test_language_monitor.py','tools/language_monitor_cache_pi_validate.py','tools/language_monitor_cache_pi_validate_remote.py')
    save(work,'validation-input-pins.json',{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs})
    program=('FILES='+repr({n:base64.b64encode(b).decode() for n,b in files.items()})+'\nPINS='+repr(pins)+'\nCASES='+repr(CASES)+'\nBASE_CASES='+repr(BASE_CASES)+'\nEND_CASES='+repr(END_CASES)+'\nSYSTEM_CASES='+repr(SYSTEM_CASES)+'\nCACHE_CASES='+repr(CACHE_CASES)+'\nWORKER_CASES='+repr(WORKER_CASES)+'\nREPLY_CASES='+repr(REPLY_CASES)+'\nREPLY_ORACLE_OUTPUT='+repr(expected_oracles())+'\nRUN_NAME='+repr('language-monitor-cache-'+stamp)+'\n').encode()+(ROOT/'tools/language_monitor_cache_pi_validate_remote.py').read_bytes()
    ast.parse(program.decode('ascii'),feature_version=(3,11))
    return 0 if exchange(work,program,scope=f'uid1000 ARMv6 build, {len(CACHE_CASES)} cache cases and 1458 independent cache vectors, {len(WORKER_CASES)} real pthread worker cases plus 19 repeated races, {len(REPLY_CASES)} replies and reader, independent numeric/status oracles, {len(SYSTEM_CASES)} system, {len(END_CASES)} EndDoc, {len(CASES)} stream and {len(BASE_CASES)} base synthetic cases, 1600 PJL and 1600 EOJ byte vectors; no root, Windows PE, USB, services, queue, printing or private images')==0 else 1
if __name__=='__main__':raise SystemExit(main())
