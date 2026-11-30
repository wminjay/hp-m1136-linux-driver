"""Coverage never follows from a zero alone or from a fresh metadata hash."""
import copy
import json
import os
from pathlib import Path
import socket
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock,patch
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

    def test_scanner_address_uses_only_the_verified_daemons_listener(self):
        def row(host,inode,port=8090,state=b'0A'):
            local=b'%08X:%04X'%(struct.unpack('<I',socket.inet_aton(host))[0],port)
            return [b'0:',local,b'00000000:0000',state,*[b'0']*5,str(inode).encode()]

        rows=[row('192.0.2.30',13),row('127.0.0.1',14),row('192.0.2.99',15),
              row('198.51.100.7',16,port=18090),row('198.51.100.8',17,state=b'01')]
        with patch.object(status,'scanner_tcp_rows',return_value=rows), \
             patch.object(status,'owned_scanner_sockets',return_value={13,14}) as owned:
            self.assertEqual(status.scanner_listener(42),'192.0.2.30')
            self.assertEqual(set(owned.call_args.args[1]),{13,14,15})
            self.assertEqual(status.scanner_listener(42,configured_address='127.0.0.1'),'127.0.0.1')
            for address in ('192.0.2.99','203.0.113.1','0.0.0.0','hostname.local','::1','1.2.3.4\r\nHost: bogus'):
                with self.subTest(address=address),self.assertRaises(status.StatusFault):
                    status.scanner_listener(42,configured_address=address)
            owned.return_value={13,15}
            with self.assertRaisesRegex(status.StatusFault,'ambiguous'):
                status.scanner_listener(42)
            self.assertEqual(status.scanner_listener(42,configured_address='192.0.2.30'),'192.0.2.30')
            owned.return_value=set()
            with self.assertRaisesRegex(status.StatusFault,'missing'):
                status.scanner_listener(42)

        for host in ('127.0.0.1','0.0.0.0'):
            with self.subTest(host=host),patch.object(status,'scanner_tcp_rows',return_value=[row(host,20)]), \
                 patch.object(status,'owned_scanner_sockets',return_value={20}):
                self.assertEqual(status.scanner_listener(42),'127.0.0.1')

    def test_scanner_address_file_has_fixed_scope_and_trust(self):
        real_fstat=os.fstat
        with TemporaryDirectory() as root:
            path=Path(root)/'legacy-scanner-address';owner=0
            def fstat(fd):
                info=real_fstat(fd)
                return SimpleNamespace(st_uid=owner,st_mode=info.st_mode,st_nlink=info.st_nlink,
                                       st_size=info.st_size,st_mtime_ns=info.st_mtime_ns,st_ctime_ns=info.st_ctime_ns)
            with patch.object(status,'SCANNER_ADDRESS_FILE',path),patch.object(status.os,'fstat',side_effect=fstat):
                self.assertIsNone(status.configured_scanner_address())
                path.write_bytes(b'192.0.2.30\n');path.chmod(0o644)
                self.assertEqual(status.configured_scanner_address(),'192.0.2.30')
                owner=1000
                with self.assertRaises(status.StatusFault):status.configured_scanner_address()
                owner=0
                path.chmod(0o666)
                with self.assertRaises(status.StatusFault):status.configured_scanner_address()
                path.chmod(0o644);path.write_bytes(b'192.0.2.30\n1.1.1.1\n')
                with self.assertRaises(status.StatusFault):status.configured_scanner_address()
                path.rename(path.with_suffix('.bak'));path.symlink_to(path.with_suffix('.bak'))
                with self.assertRaises(status.StatusFault):status.configured_scanner_address()

    def test_discovered_address_is_bound_to_the_route_peer_and_fixed_get(self):
        address='192.0.2.30';anchor=(42,17,'invocation');source_port=50000
        address_hex=struct.unpack('<I',socket.inet_aton(address))[0]
        accepted=[b'0:',b'%08X:1F9A'%address_hex,b'%08X:%04X'%(address_hex,source_port),
                  b'01',*[b'0']*5,b'23']
        route=[dict(type='local',dev='lo',dst=address,**{'from':address})]
        counts={'scanner_queries':0}
        stream=MagicMock()
        stream.__enter__.return_value=stream
        stream.getsockname.return_value=(address,source_port)
        stream.getpeername.return_value=(address,8090)
        stream.getsockopt.return_value=0
        with patch.object(status,'service',return_value=anchor), \
             patch.object(status,'configured_scanner_address',return_value=address), \
             patch.object(status,'scanner_listener',return_value=address) as listener, \
             patch.object(status.socket,'SO_MARK',36,create=True), \
             patch.object(status.socket,'SO_BINDTODEVICE',25,create=True), \
             patch.object(status.socket,'socket',return_value=stream), \
             patch.object(status,'command',return_value=json.dumps(route).encode()) as command, \
             patch.object(status,'scanner_tcp_rows',return_value=[accepted]), \
             patch.object(status,'owned_scanner_sockets',return_value={23}) as owned, \
             patch.object(status.http,'_receive',return_value=b'xml'), \
             patch.object(status,'reduce_scanner_status',return_value={'classification':'idle'}):
            self.assertEqual(status.scanner_status(anchor,counts),{'classification':'idle'})
            listener.assert_called_once_with(42,configured_address=address)
            stream.bind.assert_called_once_with((address,0))
            stream.connect.assert_called_once_with((address,8090))
            stream.sendall.assert_called_once_with(
                b'GET /eSCL/ScannerStatus HTTP/1.1\r\nHost: 192.0.2.30:8090\r\n'
                b'Accept: text/xml\r\nConnection: close\r\n\r\n')
            owned.assert_called_once_with(42,[23])
            self.assertEqual(command.call_count,3)
            self.assertEqual(counts,{'scanner_queries':1})
            owned.return_value=set()
            stream.reset_mock()
            with self.assertRaisesRegex(status.StatusFault,'did not accept the verified peer'):
                status.scanner_status(anchor,counts)
            stream.sendall.assert_not_called()
            command.return_value=json.dumps([dict(route[0],dev='eth0')]).encode()
            stream.reset_mock()
            with self.assertRaisesRegex(status.StatusFault,'not explicit same-host local'):
                status.scanner_status(anchor,counts)
            stream.connect.assert_not_called()
            stream.sendall.assert_not_called()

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
