"""Queue/devnode mapping, kernel-compatible EWS I/O, cleanup and default wiring."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('invalid','success','repeat','cancel','second-interface','remote','pooled','nonusb','query-pointer','query-growth','query-huge',
       'detail-huge','no-interface','no-match','duplicate','cycle','no-child','bad-path','port-type','port-size',
       'allocate-first','allocate-second','printer-open','printer-partial','printer-size','printer-data','class-list','enumerate','interface-size','interface-data',
       'parent','child','sibling','device-id','child-list','open-node','device-key','device-port','key-close','info-close','free',
       'outer-create','outer-wait','outer-timeout','outer-abandoned','device-open','bulk-create','bulk-wait','bulk-timeout','bulk-abandoned',
       'timeout-get','timeout-set','timeout-restore','write','short-write','over-count','read','read-zero','write-pending','read-pending',
       'set-pending','get-pending','wrong-thread','device-close','bulk-release','bulk-close','outer-release','outer-close',
       'service-query','service-cancel','service-failure','service-pending')
SOURCES=('status_ews.c','status_ews_win32.c','status_controller.c','status_controller_win32.c')
class StatusEWSWindows(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-ews-windows-') as directory:
            binary=Path(directory)/'fixture'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API',*flags,'-I'+str(NATIVE),
                *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_status_ews_win32.c'),'-o',str(binary)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status EWS native Windows passed; synthetic APIs only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
