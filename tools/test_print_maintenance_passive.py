"""Local models only: no systemctl, sockets, Pi or device nodes."""
from copy import deepcopy
import unittest
from unittest.mock import patch
from tools import print_pi_maintenance_passive as probe
from driver_reimplementation.print_maintenance import assess_passive

def ok(v):return {'ok':True,'value':v}
def snapshot():
    u={n:dict(Id=n,LoadState='loaded',ActiveState='inactive',SubState='dead') for n in probe.UNITS}
    c={n:dict(listen=0,established=0,other=0) for n in probe.PORTS.values()}
    return dict(utc='sample',units=ok(u),loaded_names=ok(list(probe.UNITS)),installed_names=ok(list(probe.UNITS)),target=ok(dict(fixed_identity_matches=True,node=probe.NODE,rdev=[189,6],interface_drivers=[None]*3)),sockets=ok(dict(tcp4=deepcopy(c),tcp6=deepcopy(c))))

def report():
    return dict(host='printpi',schema=probe.SCHEMA,uid=1000,before=snapshot(),after=snapshot(),visible_holders=ok(dict(pid_dirs=3,fd_dirs_listed=3,fd_dirs_denied=0,fd_dirs_other_errors=0,links_examined=30,link_denied=0,link_other_errors=0,target_links=0,capped=False)),ipp_jobs_queried=False,escl_status_queried=False,device_opened=False,services_modified=False)

class Assessment(unittest.TestCase):
    def test_all_quiet_still_no_maintenance(self):
        v=assess_passive(report());self.assertEqual(v['disposition'],'blocked');self.assertEqual(v['queue_job_state'],v['scanner_job_state']);self.assertEqual(v['queue_job_state'],'unknown');self.assertFalse(v['submit_permitted'] or v['pause_permitted'] or v['restore_required']);self.assertEqual(v['holder_coverage'],'visible-paths-sampled')
    def test_hidden_descriptors_block_despite_zero_matches(self):
        r=report();r['visible_holders']['value'].update(fd_dirs_denied=2,fd_dirs_listed=1);v=assess_passive(r);self.assertEqual(v['holder_coverage'],'partial');self.assertEqual(v['visible_target_fd_links'],0);self.assertIn('holder-visibility-incomplete',v['reasons'])
    def test_partial_and_positive_can_coexist(self):
        r=report();r['visible_holders']['value'].update(target_links=1,capped=True);v=assess_passive(r);self.assertIn('visible-target-fd',v['reasons']);self.assertEqual(v['holder_coverage'],'partial')
    def test_invalid_count_not_accepted(self):
        for change in (dict(link_denied=31),dict(fd_dirs_listed=0),dict(target_links=True),dict(pid_dirs=513)):
            r=report();r['visible_holders']['value'].update(change)
            with self.assertRaises(ValueError):assess_passive(r)
    def test_missing_target_not_equal_or_idle(self):
        r=report();r['before']['target']=r['after']['target']=r['visible_holders']=dict(ok=False,reason='missing');v=assess_passive(r);self.assertIsNone(v['section_equal_at_endpoints']['target']);self.assertIsNone(v['visible_target_fd_links']);self.assertIn('target-unavailable',v['reasons'])
    def test_extra_unit_not_stop_list(self):
        r=report();r['after']['installed_names']['value'].append('saned.socket');v=assess_passive(r);self.assertEqual(v['other_installed_names'],['saned.socket']);self.assertFalse(v['pause_permitted']);self.assertFalse(v['section_equal_at_endpoints']['installed_names'])
    def test_edges_binding_and_connections_are_not_jobs(self):
        r=report();r['before']['sockets']['value']['tcp4']['escl']['established']=1;r['after']['units']['value']['cups.service'].update(ActiveState='active',TriggeredBy='cups.path cups.socket');r['after']['target']['value']['interface_drivers'][1]='example'
        v=assess_passive(r);self.assertEqual(v['observed_trigger_edges'],[('cups.path','cups.service'),('cups.socket','cups.service')]);self.assertIn('selected-port-has-established-connection',v['reasons']);self.assertEqual(v['observed_kernel_bindings'],[(1,'example')]);self.assertEqual(v['scanner_job_state'],'unknown')
    def test_active_ops_report_refused(self):
        r=report();r['escl_status_queried']=True
        with self.assertRaises(ValueError):assess_passive(r)

class Probe(unittest.TestCase):
    def test_only_three_commands(self):
        with patch.object(probe.subprocess,'run',side_effect=AssertionError('unexpected child')):
            for argv in (('/usr/bin/lpstat','-o'),(probe.CTL,'start','cups.service'),probe.SHOW+('other.service',)):
                with self.assertRaises(probe.Incomplete):probe.command(argv)
    def test_no_pi_on_host_mismatch(self):
        with patch.object(probe,'survey',side_effect=AssertionError('must not query')),self.assertRaises(probe.Incomplete):probe.main()
    def test_manager_property_coverage(self):
        sample='\n\n'.join(f'Id={n}\nActiveState=active\nSubState=running\nLoadState=loaded\nTriggers=' for n in probe.UNITS);self.assertEqual(set(probe.parse_show(sample)),set(probe.UNITS))
        for invalid in (sample+'\nId=x',sample.split('\n\n',1)[1],sample+'\nExecStart=/tmp/program'):
            with self.assertRaises(probe.Incomplete):probe.parse_show(invalid)
    def test_net_table_aggregated_not_exported(self):
        raw=b'sl local_address rem_address st\n 0: 0100007F:1F9A 0A223344:EEEE 01 a b c d e f\n 1: 00000000:0277 00000000:0000 0A a b c d e f\n';v=probe.tcp_counts(raw);self.assertEqual(v['escl']['established'],1);self.assertEqual(v['ipp']['listen'],1);self.assertNotIn('0A223344',str(v))
        with self.assertRaises(probe.Incomplete):probe.tcp_counts(raw+b'invalid row\n')
    def test_unit_inventory_excludes_descriptions(self):
        self.assertEqual(probe.parse_names('cups.path enabled enabled\ncups.socket loaded active listening example\n'),['cups.path','cups.socket'])
        with self.assertRaises(probe.Incomplete):probe.parse_names('/tmp/wrong enabled')

if __name__=='__main__':unittest.main()
