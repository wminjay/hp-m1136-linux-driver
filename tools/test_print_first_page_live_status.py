"""Coverage never follows from a zero alone or from a fresh metadata hash."""
import copy
import unittest
from unittest.mock import patch
from tools import print_first_page_live_status as status


class Coverage(unittest.TestCase):
    def test_inactive_legacy_scanner_requires_explicit_scan_window_and_dead_process(self):
        raw=(b'Id=airsaned.service\nLoadState=loaded\nActiveState=inactive\nSubState=dead\n'
             b'MainPID=0\nInvocationID=\n')
        with patch.object(status,'command',return_value=raw):
            self.assertIsNone(status.service('airsaned.service',inactive=True))
            with self.assertRaises(status.StatusFault):status.service('airsaned.service')
        for changed in (raw.replace(b'MainPID=0',b'MainPID=7'),raw.replace(b'SubState=dead',b'SubState=failed'),
                        raw.replace(b'ActiveState=inactive',b'ActiveState=deactivating')):
            with patch.object(status,'command',return_value=changed),self.assertRaises(status.StatusFault):
                status.service('airsaned.service',inactive=True)

    def test_duplicate_or_additional_activation_listener_is_not_ignored(self):
        raw=(b'Id=cups.socket\nLoadState=loaded\nActiveState=active\nListen=/run/cups/cups.sock (Stream)\nTriggers=cups.service\n')
        status.socket_activation(raw)
        for value in (raw+b'Listen=631 (Stream)\n',raw.replace(b'active',b'inactive'),raw+b'Extra=1\n'):
            with self.assertRaises(status.StatusFault):status.socket_activation(value)

    def test_exact_job_scope_requires_both_views_and_destination_counts(self):
        queue=dict(classification='no-work-reported-in-visible-scope',complete_visible_exchange_set=True,
                   server_nonterminal_groups=0,nonterminal_groups_observed=0,destinations_before=1,classes_before=0)
        profile=dict(declared_printers=1,declared_classes=0)
        self.assertEqual(status.qualified_queue(queue,profile),'pinned-cups-2.4.2-valid-active-job-list')
        for key,value in (('classification','unknown'),('complete_visible_exchange_set',False),
                          ('server_nonterminal_groups',None),('nonterminal_groups_observed',1),
                          ('destinations_before',0),('classes_before',1),('server_nonterminal_groups',False)):
            with self.subTest(key=key),self.assertRaises(status.StatusFault):
                status.qualified_queue(dict(queue,**{key:value}),profile)

    def test_changed_or_unreviewed_scheduler_and_policy_fail(self):
        metadata=dict(scheduler_sha256=status.SCHEDULER,package_version='2.4.2-3+deb12u9',
                      configuration_files={'fixed':'digest'},current_service_pid=123,current_service_invocation='abc',
                      scheduler_matches_local_package_manifest=True,configuration_predates_current_process=True,
                      service_environment_arrays_verified_empty=True,policy={'profile':'fixed-default-policy-job-state-visible'})
        status.configuration_matches(metadata,metadata)
        for key,value in (('scheduler_sha256','0'*64),('package_version','2.4.3'),('configuration_files',{}),
                          ('current_service_pid',124),('current_service_invocation','def'),
                          ('scheduler_matches_local_package_manifest',False),('configuration_predates_current_process',False),
                          ('service_environment_arrays_verified_empty',False),('policy',{'profile':'unqualified-configuration'})):
            changed=copy.deepcopy(metadata);changed[key]=value
            with self.subTest(key=key),self.assertRaises(status.StatusFault):status.configuration_matches(metadata,changed)


if __name__=='__main__':unittest.main()
