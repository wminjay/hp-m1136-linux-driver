"""Only synthetic server/queue configuration, no protected file reads."""
import unittest
from tools import print_cups_policy_metadata as policy

MAIN=b'''DefaultPolicy default
<Location />
  Order allow,deny
  Allow all
</Location>
<Policy default>
  JobPrivateAccess default
  JobPrivateValues default
  <Limit Create-Job Print-Job>
    Order deny,allow
  </Limit>
  <Limit All>
    Order deny,allow
  </Limit>
</Policy>
'''
PRINTER=b'''<DefaultPrinter HP_M1136>
DeviceURI ignored://never-follow
OpPolicy default
</DefaultPrinter>
'''
FILES=b'User lp\nGroup lp\nServerRoot /etc/cups\n'


class Policy(unittest.TestCase):
    def run_profile(self,main=MAIN,printers=PRINTER,classes=b'',files=FILES):
        return policy.assess_configuration(main,printers,classes,files)

    def test_default_does_not_make_job_state_private(self):
        r=self.run_profile()
        self.assertEqual(r['profile'],'fixed-default-policy-job-state-visible')
        self.assertIs(r['all_users_scope_established'],False)
        self.assertIs(r['live_queries_performed'],False)
        self.assertNotIn('ignored',repr(r));self.assertNotIn('HP_M1136',repr(r))

    def test_job_state_or_all_private_is_not_qualified(self):
        for value in (b'all',b'job-state',b'job-name job-state',b'default job-name'):
            with self.subTest(value=value):
                self.assertEqual(self.run_profile(main=MAIN.replace(b'JobPrivateValues default',b'JobPrivateValues '+value))['profile'],
                                 'unqualified-configuration')

    def test_none_and_explicit_non_state_values(self):
        for value in (b'none',b'job-name job-originating-user-name'):
            self.assertEqual(self.run_profile(main=MAIN.replace(b'JobPrivateValues default',b'JobPrivateValues '+value))['profile'],
                             'fixed-default-policy-job-state-visible')

    def test_duplicate_or_nested_privacy_is_not_qualified(self):
        for main in (MAIN.replace(b'JobPrivateValues default',b'JobPrivateValues default\nJobPrivateValues none'),
                     MAIN.replace(b'<Limit All>',b'<Limit All>\nJobPrivateValues none')):
            self.assertEqual(self.run_profile(main=main)['profile'],'unqualified-configuration')

    def test_include_alternate_serverroot_and_policy_are_not_qualified(self):
        for changes in (dict(main=MAIN+b'Include /never/open\n'),dict(files=FILES+b'Include /never/open\n'),
                        dict(files=FILES.replace(b'/etc/cups',b'/different')),
                        dict(printers=PRINTER.replace(b'OpPolicy default',b'OpPolicy different')),
                        dict(main=MAIN.replace(b'DefaultPolicy default',b'DefaultPolicy different'))):
            self.assertEqual(self.run_profile(**changes)['profile'],'unqualified-configuration')

    def test_hidden_extra_destination_or_class_is_not_qualified(self):
        for changes in (dict(printers=PRINTER+PRINTER.replace(b'HP_M1136',b'other')),
                        dict(classes=b'<Class LocalClass>\nOpPolicy default\n</Class>\n')):
            self.assertEqual(self.run_profile(**changes)['profile'],'unqualified-configuration')

    def test_malformed_nesting_and_overlong_data_fail(self):
        for raw in (MAIN[:-2],MAIN+b'<Policy different>\n',b'<Policy default>\n</Limit>\n',b'a'*65537,b'\0'):
            with self.subTest(raw=raw[:20]),self.assertRaises((policy.PolicyFault,UnicodeError)):
                self.run_profile(main=raw)

    def test_tabs_comments_and_missing_default_directive(self):
        main=b'# comment\n'+MAIN.replace(b'DefaultPolicy default\n',b'').replace(b'JobPrivateValues default',b'JobPrivateValues\tdefault')
        self.assertEqual(self.run_profile(main=main)['profile'],'fixed-default-policy-job-state-visible')

    def test_scheduler_written_next_printer_id_is_bounded_metadata(self):
        self.assertEqual(self.run_profile(printers=b'NextPrinterId 2\n'+PRINTER)['profile'],
                         'fixed-default-policy-job-state-visible')
        for prefix in (b'NextPrinterId 0\n',b'NextPrinterId 2147483648\n',b'Unknown abc\n',
                       b'NextPrinterId 2\nNextPrinterId 3\n'):
            self.assertEqual(self.run_profile(printers=prefix+PRINTER)['profile'],'unqualified-configuration')


if __name__=='__main__':unittest.main()
