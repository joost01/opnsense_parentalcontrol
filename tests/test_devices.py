"""Per-device usage: which device used the time up (attribution, traffic, sessions, block detail)."""
import json
import os
import time
import unittest
from datetime import date, datetime
from unittest import mock

from helpers import FakeSystem, G1, T1, budget, group, load, make_daemon, xml_config

MAC_A, MAC_B = 'a0:b1:c2:d3:e4:11', 'a0:b1:c2:d3:e4:22'
IP_A, IP_B = '192.168.1.20', '192.168.1.21'
st = load('pc_stats_devices_test', 'pc_stats.py')


def devices_xml():
    return ''.join('<device uuid="d%d"><enabled>1</enabled><name>%s</name><mac>%s</mac><group>%s</group></device>'
                   % (i, name, mac, G1) for i, (name, mac) in enumerate((('iPad', MAC_A), ('Laptop', MAC_B))))


class Base(unittest.TestCase):
    def setUp(self):
        self.clock = {'t': time.time()}          # starts at the real time: date.today() follows this clock too
        patcher = mock.patch('time.time', side_effect=lambda: self.clock['t'])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fake = FakeSystem()
        self.fake.neighbours = {MAC_A: IP_A, MAC_B: IP_B}
        general = '<blockpage>0</blockpage>' + self.general()
        xml = xml_config(general=general, groups=group(G1, 'Kids'), devices=devices_xml(), budgets=self.budgets())
        self.ctx = make_daemon(xml, self.fake)
        self.d, self.mod = self.ctx.d, self.ctx.mod
        self.day = date.today().isoformat()

    def general(self):
        return ''

    def budgets(self):
        return budget(G1, 1)                     # one minute: easily used up

    def step(self, n=1):
        for _ in range(n):
            self.fake.n += 1
            self.clock['t'] += 10
            self.d.tick()
            if self.d.last_mono is not None:
                self.d.last_mono -= 10

    def entry(self, mac):
        return self.d.usage.devices.get(self.day, {}).get(mac, {'s': 0.0, 'as': 0.0, 'b': 0, 'ab': 0})

    def events(self, kind):
        with open(self.mod.EVENTS_FILE) as handle:
            return [e for e in (json.loads(line) for line in handle) if e['kind'] == kind]


class AttributionTests(Base):
    def test_the_active_device_gets_all_the_time(self):
        self.fake.traffic_ips = {IP_A}
        self.step(4)
        group_time = self.d.usage.get(self.day, G1)
        self.assertGreater(group_time, 0)
        self.assertAlmostEqual(self.entry(MAC_A)['s'], group_time, delta=0.2)
        self.assertEqual(self.entry(MAC_B)['s'], 0.0)
        self.assertGreater(self.entry(MAC_A)['b'], 0)

    def test_simultaneous_devices_share_the_time_and_it_adds_up_to_the_group_time(self):
        self.fake.traffic_ips = {IP_A, IP_B}
        self.step(4)
        group_time = self.d.usage.get(self.day, G1)
        a, b = self.entry(MAC_A), self.entry(MAC_B)
        self.assertAlmostEqual(a['s'] + b['s'], group_time, delta=0.3)
        self.assertAlmostEqual(a['s'], b['s'], delta=0.2)
        self.assertAlmostEqual(a['as'], b['as'], delta=0.1)         # both were active on their own as well
        self.assertGreater(a['as'] + b['as'], group_time)           # own active times overlap

    def test_background_traffic_below_the_threshold_is_counted_as_traffic_only(self):
        self.fake.traffic_ips = {IP_A, IP_B}
        self.fake.traffic_rates = {IP_A: 5_000_000, IP_B: 1_000}     # the laptop only chats a little
        self.step(4)
        b = self.entry(MAC_B)
        self.assertGreater(b['b'], 0)
        self.assertEqual((b['s'], b['as'], b['ab']), (0.0, 0.0, 0))
        self.assertAlmostEqual(self.entry(MAC_A)['s'], self.d.usage.get(self.day, G1), delta=0.2)

    def test_group_activity_caused_by_the_sum_of_small_devices_is_split(self):
        self.fake.traffic_ips = {IP_A, IP_B}
        self.fake.traffic_rates = {IP_A: 6_000, IP_B: 6_000}         # each below the 10 KB threshold, 12 KB together
        self.step(4)
        self.assertGreater(self.d.usage.get(self.day, G1), 0)
        a, b = self.entry(MAC_A), self.entry(MAC_B)
        self.assertAlmostEqual(a['s'], b['s'], delta=0.2)
        self.assertGreater(a['s'], 0)
        self.assertEqual((a['as'], b['as']), (0.0, 0.0))

    def test_no_device_data_without_traffic_and_not_for_blocked_groups(self):
        self.step(3)
        self.assertEqual(self.d.usage.devices, {})
        self.fake.traffic_ips = {IP_A}
        self.step(9)                                                  # the minute is used up: group blocked
        self.assertEqual(self.d.states[G1], 'exhausted')
        seconds = self.entry(MAC_A)['s']
        self.step(3)
        self.assertEqual(self.entry(MAC_A)['s'], seconds)

    def test_reset_counters_clears_the_device_breakdown(self):
        self.fake.traffic_ips = {IP_A}
        self.step(4)
        self.assertGreater(self.entry(MAC_A)['s'], 0)
        os.makedirs(self.mod.QUEUE_DIR, exist_ok=True)
        with open(os.path.join(self.mod.QUEUE_DIR, '1.json'), 'w') as handle:
            json.dump({'action': 'group_cmd', 'group': G1, 'cmd': 'reset_counters'}, handle)
        self.fake.traffic_ips = set()
        self.step(1)
        self.assertEqual(self.entry(MAC_A)['s'], 0.0)

    def test_usage_survives_a_restart(self):
        self.fake.traffic_ips = {IP_A}
        self.step(4)
        self.d.usage.save()
        again = self.mod.UsageStore(self.mod.USAGE_FILE)
        self.assertEqual(again.devices[self.day][MAC_A]['s'], self.entry(MAC_A)['s'])


class SessionAndDetailTests(Base):
    def general(self):
        return '<idle_grace>0</idle_grace>'

    def test_sessions_are_logged_with_device_start_end_and_traffic(self):
        self.fake.traffic_ips = {IP_A}
        start = self.clock['t']
        self.step(3)
        self.fake.traffic_ips = set()
        self.step(4)                                                 # silence longer than the grace period
        sessions = self.events('session')
        self.assertEqual(len(sessions), 1)
        session = sessions[0]
        self.assertEqual((session['device'], session['mac']), ('iPad', MAC_A))
        self.assertGreaterEqual(session['start'], start)
        self.assertGreater(session['end'], session['start'])
        self.assertGreater(session['bytes'], 0)

    def test_a_running_session_is_closed_on_shutdown(self):
        self.fake.traffic_ips = {IP_B}
        self.step(2)
        self.assertEqual(self.events('session') if os.path.exists(self.mod.EVENTS_FILE) else [], [])
        self.d.end_session(MAC_B)
        self.assertEqual([s['device'] for s in self.events('session')], ['Laptop'])

    def test_the_blocked_event_names_the_devices_that_used_the_time(self):
        self.fake.traffic_ips = {IP_A, IP_B}
        self.fake.traffic_rates = {IP_A: 9_000_000, IP_B: 9_000_000}
        self.step(9)
        self.step(2)
        blocked = [e for e in self.events('blocked') if e.get('reason') == 'exhausted']
        self.assertEqual(len(blocked), 1)
        names = [row[0] for row in blocked[0]['by_device']]
        self.assertEqual(sorted(names), ['Laptop', 'iPad'])
        self.assertTrue(all(row[1] > 0 for row in blocked[0]['by_device']))

    def test_status_lists_todays_devices_most_time_first(self):
        self.fake.traffic_ips = {IP_A, IP_B}
        self.fake.traffic_rates = {IP_A: 5_000_000, IP_B: 1_000}
        self.step(4)
        with open(self.mod.STATUS_FILE) as handle:
            devices = json.load(handle)['groups'][G1]['devices']
        self.assertEqual([d['name'] for d in devices], ['iPad', 'Laptop'])
        self.assertGreater(devices[0]['seconds'], devices[1]['seconds'])
        self.assertGreater(devices[1]['bytes'], 0)


class StatisticsTests(unittest.TestCase):
    def test_device_summary_and_days(self):
        day = datetime.now().date().isoformat()
        data = {day: {MAC_A: {'s': 600.0, 'as': 600.0, 'b': 9_000_000, 'ab': 6_144_000},
                      MAC_B: {'s': 60.0, 'as': 0.0, 'b': 5_000, 'ab': 0}, 'gone': {'s': 5.0, 'as': 5.0, 'b': 1, 'ab': 1}},
                '2000-01-01': {MAC_A: {'s': 99.0, 'as': 99.0, 'b': 1, 'ab': 1}}}
        since = st.period_start('week')
        names = {MAC_A: 'iPad', MAC_B: 'Laptop'}
        rows = st.device_summary(data, names, since)
        self.assertEqual([r['name'] for r in rows], ['iPad', 'Laptop'])                # most time first; old days and strangers ignored
        self.assertEqual((rows[0]['seconds'], rows[0]['active_seconds'], rows[0]['bytes']), (600, 600, 9_000_000))
        self.assertEqual(rows[0]['rate_kb_min'], 600)                                   # 6000 KB over 10 active minutes
        self.assertEqual(rows[1]['rate_kb_min'], 0)                                     # never active: no rate
        days = st.device_days(data, names, since)
        self.assertEqual(list(days), [day])
        self.assertEqual(days[day], [{'name': 'iPad', 'seconds': 600}, {'name': 'Laptop', 'seconds': 60}])

    def test_group_devices_come_from_the_configuration(self):
        import tempfile
        gs = load('group_stats_devices_test', 'group_stats.py')
        cfg = os.path.join(tempfile.mkdtemp(), 'config.xml')
        with open(cfg, 'w') as handle:
            handle.write(xml_config(groups=group(G1, 'Kids'), devices=devices_xml()))
        gs.CONFIG_XML = cfg
        self.assertEqual(gs.group_devices(G1), {MAC_A: 'iPad', MAC_B: 'Laptop'})
        self.assertEqual(gs.group_devices('other'), {})


if __name__ == '__main__':
    unittest.main()
