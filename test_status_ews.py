"""Native EWS framing, namespace-aware cartridge IDs and no-replay exchange."""
from pathlib import Path
import hashlib,json,shutil,subprocess,tempfile,unittest,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('requests',)+tuple('xml-'+s for s in ('normal','zero','negative','saturation','entities','cdata','declaration','default-ns','first','rebound','missing','bad-close','undeclared','bad-entity','duplicate','dtd','nested-serial','bad-utf8','bad-declaration','extra-root','depth'))+tuple('http-'+s for s in ('split','chunked','chunk-bad','duplicate','ambiguous','no-length','compression','leading-zero','fold','trailing','bound','after-done'))+tuple('run-'+s for s in ('success','write-fail','short-write','read-fail','read-unknown','read-zero','read-over','read-budget','cancel','refused'))
class StatusEWS(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-ews-') as directory:
            binary=Path(directory)/'fixture'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(NATIVE),str(NATIVE/'status_ews.c'),str(ROOT/'test_status_ews.c'),'-o',str(binary)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            outputs=[Path(directory)/'serial-request.bin',Path(directory)/'cancel-request.bin']
            r=subprocess.run([str(binary),'request-files',*map(str,outputs)],capture_output=True,timeout=10)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for operation,path in zip(('serial','cancel'),outputs):
                self.assertEqual(path.read_bytes(),(ROOT/('analysis/focused/fixtures/status-ews-'+operation+'-request.bin')).read_bytes())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status EWS passed\n').encode())
            captured=ROOT/'analysis/focused/fixtures/captured-consumables-http.bin'
            wire=captured.read_bytes();self.assertEqual(hashlib.sha256(wire).hexdigest(),'b66cdc610dae9665d58aeb52a88b2f5c244b1eb2919c348f3eab144cc1eb6fcc')
            from driver_reimplementation.management_protocol import http_reply
            body=http_reply(wire)['body'];tree=ET.fromstring(body)
            ns={'c':'http://www.hp.com/schemas/imaging/con/ledm/consumableconfigdyn/2007/11/19','d':'http://www.hp.com/schemas/imaging/con/dictionaries/1.0/'}
            serial=tree.find('.//c:ConsumableInfo/d:SerialNumber',ns).text
            expected=max(-2147483648,min(2147483647,int(serial)))&0xffffffff
            for step in (1,7,512,4096):
                r=subprocess.run([str(binary),'file',str(captured),str(step)],capture_output=True,timeout=10)
                self.assertEqual(r.returncode,0,r.stderr.decode());d=json.loads(r.stdout)
                self.assertEqual(d,dict(result=1,status=200,body_bytes=len(body),serial_ok=1,present=1,value=expected))
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
