"""Synthetic listener attribution; no service endpoint is contacted."""
import json
import unittest
from unittest.mock import patch
from tools import print_pi_listener_passive as p


def table(*rows):
    return b'sl local_address rem_address st x inode\n'+b''.join(
        b'0: '+address+b':'+port+b' private-peer '+state+b' 0 0 0 0 0 '+inode+b'\n'
        for address,port,state,inode in rows)


def units_text():
    return '\n\n'.join('Id='+n+'\nLoadState=loaded\nActiveState=active\nSubState=running\nInvocationID='+'a'*32+
                          ('\nMainPID='+str(20+i) if i<2 else '\nTriggers=cups.service')+
                          ('\nListen=/run/cups/cups.sock (Stream)' if i==2 else '') for i,n in enumerate(p.UNITS)).encode()


class Listeners(unittest.TestCase):
    def test_exact_bind_classification_and_filter(self):
        data=table((b'0100007F',b'0277',b'0A',b'16'),(b'00000000',b'1F9A',b'0A',b'17'),
                   (b'01020304',b'0277',b'01',b'0'),(b'01020304',b'AAAA',b'0A',b'18'))
        self.assertEqual([r[1:3] for r in p.listeners(data,'tcp')],[('ipp','loopback'),('escl','wildcard')])
    def test_ipv6_word_order(self):
        data=table((b'0'*24+b'01000000',b'0277',b'0A',b'19'),(b'0'*31+b'1',b'0277',b'0A',b'20'))
        self.assertEqual([r[2] for r in p.listeners(data,'tcp6')],['loopback','other'])
    def test_missing_inode_and_wrong_family_fail(self):
        for addr,inode in ((b'0100007F',b'0'),(b'0'*32,b'3')):
            with self.assertRaises(p.Incomplete):p.listeners(table((addr,b'0277',b'0A',inode)),'tcp')
    def test_bound(self):
        with self.assertRaises(p.Incomplete):p.listeners(table(*[(b'0'*8,b'0277',b'0A',str(i+1).encode()) for i in range(33)]),'tcp')
    def test_manager_checks(self):
        u=units_text();self.assertEqual(set(p.parse_units(u)),set(p.UNITS))
        for bad in (u.replace(b'MainPID=20',b'MainPID=1'),u.replace(b'MainPID=21',b'MainPID=20'),
                    u.replace(b'active',b'inactive'),u+b'\nMainPID=22\nMainPID=22',u.split(b'\n\n',1)[1]):
            with self.assertRaises(p.Incomplete):p.parse_units(bad)
    def test_pid_stat_with_parens(self):
        with patch.object(p,'small',return_value=b'20 (odd ) x) S '+b'0 '*18+b'123 0\n'):
            self.assertEqual(p.start_ticks('20'),123)
            with self.assertRaises(p.Incomplete):p.start_ticks('21')
    def sample(self,starts,fdread):
        data=table((b'0100007F',b'0277',b'0A',b'883721'))
        with patch.object(p,'units_now',return_value=p.parse_units(units_text())),patch.object(p,'small',side_effect=[data,table()]),patch.object(p,'start_ticks',side_effect=starts),patch.object(p,'reference',side_effect=fdread),patch.object(p,'netns',side_effect=['net:[345]',PermissionError(),'net:[345]','net:[345]']):
            return p.sample()
    def test_denial_unknown_not_zero_and_no_raw_values(self):
        sample,_=self.sample([1,1,2,2,3,3],[PermissionError('secret-fd'),{883721},set()]);r=sample['selected_holders']
        self.assertIsNone(r['manager']['matched_listener_counts']);self.assertIsNone(r['manager']['same_net_namespace'])
        self.assertEqual(r['cups']['matched_listener_counts']['ipp'],1);self.assertEqual(r['airsane']['matched_listener_counts']['ipp'],0)
        for private in ('883721','0100007F','private-peer','secret-fd','net:[345]'):
            self.assertNotIn(private,json.dumps(sample))
    def test_pid_change_invalidates_match(self):
        sample,_=self.sample([1,1,2,7,3,3],[set(),{883721},set()]);r=sample['selected_holders']['cups']
        self.assertFalse(r['pid_lifetime_sample_matches']);self.assertIsNone(r['matched_listener_counts'])

if __name__=='__main__':unittest.main()
