"""Default Win32 job/queue/registry/completion services with synthetic APIs."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
from test_language_monitor_stream import SOURCES
ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'
CASES=('init-invalid','cs-fail','double-init','bind-invalid','double-bind','busy-close','no-optionals',
       'job','job-ansi','job-offline','job-both','job-clear','job-first-fail','job-second-fail','job-alloc-fail','job-free-fail','job-small','job-oversize','job-overread','job-no-proc','job-no-module',
       'pending','pending-zero','pending-first-fail','pending-second-fail','pending-alloc-fail','pending-free-fail','pending-small','pending-oversize','pending-overread',
       'pending-no-proc','pending-no-enum','pending-no-module','pending-no-open','pending-open-fail','pending-open-dirty','pending-open-null','pending-close-fail','pending-no-close',
       'pending-enum-empty','pending-enum-first-fail','pending-enum-second-fail','pending-enum-alloc-fail','pending-enum-free-fail','pending-enum-overread','pending-enum-count','pending-enum-short','custom-budget',
       'setting','setting-fail','setting-no-proc','setting-open-fail','setting-open-dirty','setting-open-null','setting-close-fail','setting-no-close',
       'command','command-fail','command-no-proc','command-open-fail','command-close-fail',
       'complete','complete-zero','count-two','count-two-generic','underflow','named-two','legacy-complete','current-job','release-fallback','first-command-fail','setprinter-fail',
       'listener-fail','event-fail','broker-fail','signal-fail','no-notifications','no-listener','no-delivery','reentry','complete-close-fail','complete-open-fail',
       'finish','finish-unknown','finish-kind3','finish-null-hook','symbol-fallback','job-symbol-fallback','aux-symbol-fallback',
       'policy-invalid','once-complete','once-two-bindings','once-empty','once-diagnostic-wrap')
class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-lm-system-') as name:
            binary=Path(name)/'fixture';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,*(str(NATIVE/n) for n in SOURCES),str(NATIVE/'language_monitor_end.c'),str(NATIVE/'language_monitor_system.c'),str(ROOT/'test_language_monitor_system.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,(case+' language monitor system passed; synthetic Win32 only\n').encode())
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
