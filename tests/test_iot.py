"""IoT groups: no internet access at all, local network still reachable."""
import ipaddress
import json
import os
import unittest

from fake_adguard import FakeAdGuard
from helpers import FakeSystem, device, group, make_daemon, parse, xml_config

IOT = 'dddddddd-1111-2222-3333-444444444444'
KIDS = 'aaaaaaaa-1111-2222-3333-444444444444'
T_IOT, T_KIDS = 'pc_dddddddd1111', 'pc_aaaaaaaa1111'
MAC_IOT, MAC_KID = 'a0:b1:c2:d3:e4:01', 'a0:b1:c2:d3:e4:02'
ALL_DAY = ('<bedtime uuid="b1"><enabled>1</enabled><groups>%s</groups><days>mon,tue,wed,thu,fri,sat,sun</days>'
           '<start>00:00</start><end>23:59</end></bedtime>')


def config(extra_general='', backend=None):
    groups = ('<group uuid="%s"><enabled>1</enabled><name>Smart home</name><kind>iot</kind>'
              '<profile>pppppppp-1111-2222-3333-444444444444</profile></group>' % IOT
              + '<group uuid="%s"><enabled>1</enabled><name>Kids</name></group>' % KIDS)
    xml = xml_config(general=extra_general, groups=groups,
                     devices=device('1', MAC_IOT, IOT) + device('2', MAC_KID, KIDS),
                     bedtimes=ALL_DAY % IOT,
                     budgets='<budget uuid="b9"><enabled>1</enabled><groups>%s</groups>'
                             '<days>mon,tue,wed,thu,fri,sat,sun</days><minutes>0</minutes></budget>' % IOT)
    profile = ('<profile uuid="pppppppp-1111-2222-3333-444444444444"><name>P</name><safesearch>1</safesearch>'
               '<parental>1</parental><categories>social</categories></profile>')
    return xml.replace('<groups>', '<profiles>%s</profiles><groups>' % profile, 1)


class IotTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeSystem()
        self.fake.neighbours = {MAC_IOT: '192.168.1.50', MAC_KID: '192.168.1.60'}
        self.fake.traffic_ips = {'192.168.1.50', '192.168.1.60'}
        self.ctx = make_daemon(config(), self.fake)
        self.d, self.mod = self.ctx.d, self.ctx.mod
        self.day = self.mod.date.today().isoformat()

    def step(self, n=1):
        for _ in range(n):
            self.fake.n += 1
            self.d.tick()
            if self.d.last_mono is not None:
                self.d.last_mono -= 10

    def test_group_kind_is_parsed_with_a_standard_default(self):
        cfg = self.d.cfg['groups']
        self.assertEqual((cfg[IOT]['kind'], cfg[KIDS]['kind']), ('iot', 'standard'))

    def test_local_networks_are_valid_and_cover_only_local_addresses(self):
        nets = [ipaddress.ip_network(n) for n in self.mod.LOCAL_NETWORKS]
        covered = lambda ip: any(ipaddress.ip_address(ip) in n for n in nets if n.version == ipaddress.ip_address(ip).version)
        for local in ('192.168.1.1', '10.1.2.3', '172.20.0.5', '169.254.1.1', '224.0.0.251', 'fd00::1', 'fe80::1', 'ff02::fb'):
            self.assertTrue(covered(local), local)
        for internet in ('8.8.8.8', '1.1.1.1', '172.32.0.1', '100.64.0.1', '2001:db8::1', '2606:4700::1111'):
            self.assertFalse(covered(internet), internet)

    def test_ruleset_blocks_only_internet_for_iot(self):
        rules = self.mod.build_ruleset([{'table': 'pc_a', 'kind': 'iot'}, {'table': 'pc_b', 'kind': 'standard'}], 8089)
        self.assertIn('table <pc_local> const {', rules)
        self.assertIn('block drop in quick from <pc_a> to ! <pc_local>', rules)
        self.assertIn('block return in quick from <pc_b> to any', rules)
        self.assertNotIn('<pc_a> to any', rules)
        self.assertNotIn('rdr pass inet proto tcp from <pc_a>', rules)           # no block page redirect for IoT
        self.assertIn('rdr pass inet proto tcp from <pc_b>', rules)
        none = self.mod.build_ruleset([{'table': 'pc_b', 'kind': 'standard'}], 8089)
        self.assertNotIn('pc_local', none)                                         # no table without IoT groups

    def test_iot_devices_are_blocked_permanently_and_kids_are_not(self):
        self.step(3)
        self.assertEqual(self.fake.tables[T_IOT], {'192.168.1.50'})
        self.assertEqual(self.fake.tables.get(T_KIDS, set()), set())
        self.assertEqual(self.d.states[IOT], 'iot')
        self.assertIn('192.168.1.50', self.fake.killed)                            # existing connections are cut
        self.assertIn('table <pc_local> const', self.fake.loaded[-1])

    def test_bedtimes_budgets_and_overrides_do_not_apply(self):
        self.step(3)
        self.assertEqual(self.d.states[IOT], 'iot')                                # not 'bedtime' / 'exhausted'
        self.assertEqual(self.d.usage.get(self.day, IOT), 0)                       # no time is counted
        self.assertNotIn('192.168.1.50', self.d.web_ips)                           # no block page for IoT devices
        self.assertFalse(self.d.page_info('192.168.1.50')['blocked'])

    def test_manual_commands_and_extra_time_are_ignored_for_iot(self):
        self.step(2)
        os.makedirs(self.mod.QUEUE_DIR, exist_ok=True)
        for i, cmd in enumerate(({'action': 'group_cmd', 'group': IOT, 'cmd': 'open_day'},
                                 {'action': 'add_time', 'group': IOT, 'minutes': 30},
                                 {'action': 'extend_bedtime', 'group': IOT, 'minutes': 30})):
            with open(os.path.join(self.mod.QUEUE_DIR, '%d.json' % i), 'w') as handle:
                json.dump(cmd, handle)
        self.step(2)
        self.assertEqual(self.d.states[IOT], 'iot')
        self.assertEqual(self.fake.tables[T_IOT], {'192.168.1.50'})                # not opened
        self.assertIsNone(self.d.usage.get_override(self.day, IOT))
        self.assertEqual((self.d.usage.get_extra(self.day, IOT), self.d.usage.grace_until(IOT)), (0.0, 0.0))

    def test_changes_follow_the_device_address_and_the_event_is_logged_once(self):
        self.step(2)
        self.fake.neighbours[MAC_IOT] = '192.168.1.77'
        self.step(1)
        self.assertEqual(self.fake.tables[T_IOT], {'192.168.1.77'})
        self.step(2)
        with open(self.mod.EVENTS_FILE) as handle:
            blocked = [e for e in handle.read().splitlines() if '"blocked"' in e and IOT in e]
        self.assertEqual(len(blocked), 1)
        self.assertIn('"reason": "iot"', blocked[0])

    def test_status_exposes_the_addresses_and_state(self):
        self.step(2)
        with open(self.mod.STATUS_FILE) as handle:
            group = json.load(handle)['groups'][IOT]
        self.assertEqual((group['state'], group['ips'], group['limit']), ('iot', ['192.168.1.50'], None))

    def test_website_profiles_never_reach_the_backend_for_iot(self):
        srv = FakeAdGuard()
        self.addCleanup(srv.close)
        general = ('<filter_backend>adguard</filter_backend><backend_url>%s</backend_url><backend_user>admin</backend_user>'
                   '<backend_password>secret</backend_password>' % srv.url)
        ctx = make_daemon(config(general), self.fake)
        ctx.d.tick()
        ctx.d.syncer.sync_once(now=1000)
        self.assertEqual(srv.clients, [])                                          # the IoT group has a profile, ignored

    def test_iot_group_does_not_break_the_dns_block_table(self):
        general = ('<dns_servers>192.168.1.2</dns_servers><dns_enforce>1</dns_enforce><dns_interfaces>lan</dns_interfaces>')
        xml = config(general).replace('<opnsense>', '<opnsense><interfaces><lan><if>igb1</if></lan></interfaces>', 1)
        ctx = make_daemon(xml, self.fake)
        ctx.d.tick()
        ctx.d.tick()
        self.assertEqual(self.fake.tables.get('pc_pdev', set()), set())            # IoT devices are not "profile devices"


if __name__ == '__main__':
    unittest.main()
