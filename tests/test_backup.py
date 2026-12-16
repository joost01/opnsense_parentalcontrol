"""pc_backup.py: what a backup contains, what a restore validates and what a restore changes."""
import contextlib
import io
import json
import os
import shutil
import tarfile
import tempfile
import unittest
import xml.etree.ElementTree as ET

from helpers import G1, G2, group, load, xml_config

pb = load('pc_backup_test', 'pc_backup.py')

USAGE = {'2026-01-01': {G1: 600}}
REQUESTS = [{'id': 'r1', 'group': G1, 'state': 'open'}]
EVENTS = '{"ts": 1, "group": "%s", "kind": "blocked"}\n' % G1


class BackupTestCase(unittest.TestCase):
    """A temporary system: config.xml, state directory, archive directory and a recorded service."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.config_path = os.path.join(self.tmp, 'config.xml')
        self.db_dir = os.path.join(self.tmp, 'db')
        self.archive_dir = os.path.join(self.tmp, 'archives')
        self.safety_dir = os.path.join(self.tmp, 'backups')
        os.makedirs(self.archive_dir)
        self.service_calls = []
        pb.CONFIG_XML = self.config_path
        pb.DB_DIR = self.db_dir
        pb.TMP_DIR = self.archive_dir
        pb.SAFETY_DIR = self.safety_dir
        pb.VERSION_FILE = os.path.join(self.tmp, 'missing-version')
        real_service = pb.service
        pb.service = self.service_calls.append
        self.addCleanup(setattr, pb, 'service', real_service)
        self.write_config(xml_config(groups=group(G1, 'kids')))
        self.write_state()

    def write_config(self, text):
        with open(self.config_path, 'w') as handle:
            handle.write(text)

    def read_config(self):
        with open(self.config_path) as handle:
            return handle.read()

    def write_state(self, usage=USAGE, requests=REQUESTS, events=EVENTS):
        os.makedirs(self.db_dir, exist_ok=True)
        for name, data in (('usage.json', json.dumps(usage)), ('requests.json', json.dumps(requests)),
                           ('events.jsonl', events)):
            with open(os.path.join(self.db_dir, name), 'w') as handle:
                handle.write(data)

    def build_archive(self, path, members):
        with tarfile.open(path, 'w:gz') as archive:
            for name, data in members:
                pb.add_member(archive, name, data)
        return path

    def manifest(self, **extra):
        data = {'type': 'parentalcontrol-backup', 'format': pb.FORMAT}
        data.update(extra)
        return json.dumps(data).encode('utf-8')


class CreateTests(BackupTestCase):
    def test_backup_contains_configuration_and_state(self):
        path = pb.create()
        self.assertTrue(path.startswith(self.archive_dir))
        with tarfile.open(path) as archive:
            names = archive.getnames()
            self.assertEqual(sorted(names), sorted(['manifest.json', pb.CONFIG_MEMBER, 'state/usage.json',
                                                    'state/requests.json', 'state/events.jsonl']))
            manifest = json.loads(archive.extractfile('manifest.json').read())
            self.assertEqual(manifest['type'], 'parentalcontrol-backup')
            self.assertEqual(manifest['format'], pb.FORMAT)
            section = ET.fromstring(archive.extractfile(pb.CONFIG_MEMBER).read())
            self.assertEqual(section.tag, 'ParentalControl')
            self.assertIn(G1, ET.tostring(section, encoding='unicode'))
            self.assertEqual(json.loads(archive.extractfile('state/usage.json').read()), USAGE)
            self.assertEqual(json.loads(archive.extractfile('state/requests.json').read()), REQUESTS)
            self.assertEqual(archive.extractfile('state/events.jsonl').read().decode(), EVENTS)

    def test_backup_of_an_unconfigured_plugin_without_state(self):
        self.write_config('<opnsense><system><hostname>fw</hostname></system></opnsense>')
        shutil.rmtree(self.db_dir)                        # no state at all
        with tarfile.open(pb.create()) as archive:
            self.assertEqual(archive.getnames(), ['manifest.json'])

    def test_the_queue_is_not_part_of_a_backup(self):
        os.makedirs(os.path.join(self.db_dir, 'queue'))
        with open(os.path.join(self.db_dir, 'queue', 'cmd-1'), 'w') as handle:
            handle.write('{}')
        with tarfile.open(pb.create()) as archive:
            self.assertNotIn('state/queue', archive.getnames())


class RestoreTests(BackupTestCase):
    def test_restore_replaces_configuration_and_state(self):
        archive = pb.create()
        # the situation on the firewall changes after the backup was made
        self.write_config(xml_config(general='<tick_interval>5</tick_interval>',
                                     groups=group(G2, 'teenagers')))
        self.write_state(usage={'later': True})
        result = pb.restore(archive)
        self.assertEqual(result['status'], 'restored')
        self.assertTrue(result['config'])
        self.assertEqual(sorted(result['state']), ['events.jsonl', 'requests.json', 'usage.json'])
        section = ET.parse(self.config_path).getroot().find('OPNsense/ParentalControl')
        self.assertEqual(section.findtext('general/enabled'), '1')
        self.assertIn(G1, ET.tostring(section, encoding='unicode'))
        self.assertNotIn('teenagers', self.read_config())
        self.assertNotIn('tick_interval', self.read_config())
        self.assertEqual(json.load(open(os.path.join(self.db_dir, 'usage.json'))), USAGE)
        self.assertEqual(self.service_calls, ['stop', 'start'])

    def test_restore_leaves_the_rest_of_the_configuration_alone(self):
        self.write_config('<opnsense><system><hostname>fw</hostname></system><OPNsense>'
                          '<ParentalControl><general><enabled>0</enabled></general></ParentalControl>'
                          '<OtherPlugin><keep>yes</keep></OtherPlugin></OPNsense></opnsense>')
        archive = pb.create()
        self.write_config('<opnsense><system><hostname>fw</hostname></system><OPNsense>'
                          '<ParentalControl><general><enabled>1</enabled></general></ParentalControl>'
                          '<OtherPlugin><keep>no</keep></OtherPlugin></OPNsense></opnsense>')
        pb.restore(archive)
        text = self.read_config()
        self.assertIn('<keep>no</keep>', text)            # only the plugin section is restored
        self.assertIn('<hostname>fw</hostname>', text)
        self.assertIn('<enabled>0</enabled>', text)      # the plugin section came from the backup

    def test_restore_of_a_state_only_backup_keeps_the_configuration(self):
        archive = self.build_archive(os.path.join(self.archive_dir, 'state-only.tar.gz'), [
            ('manifest.json', self.manifest()),
            ('state/usage.json', json.dumps(USAGE).encode()),
        ])
        before = self.read_config()
        result = pb.restore(archive)
        self.assertFalse(result['config'])
        self.assertEqual(self.read_config(), before)
        self.assertEqual(json.load(open(os.path.join(self.db_dir, 'usage.json'))), USAGE)

    def test_restore_keeps_copies_of_the_data_from_before(self):
        os.makedirs(os.path.join(self.db_dir, 'queue'))
        archive = pb.create()
        self.write_config(xml_config(general='<tick_interval>5</tick_interval>'))   # changed after the backup
        at_restore = self.read_config()
        pb.restore(archive)
        self.assertIn(G1, self.read_config())
        self.assertEqual(open(os.path.join(self.safety_dir, 'config-prev.xml')).read(), at_restore)
        self.assertEqual(json.load(open(os.path.join(self.safety_dir, 'state-prev', 'usage.json'))), USAGE)
        # queued commands are transient and must not survive a restore
        self.assertFalse(os.path.exists(os.path.join(self.db_dir, 'queue')))

    def test_a_failed_restore_restarts_the_daemon_and_reports(self):
        archive = pb.create()

        def disk_full(src):
            raise OSError('no space left on device')

        real = pb.restore_state
        pb.restore_state = disk_full
        self.addCleanup(setattr, pb, 'restore_state', real)
        with self.assertRaises(pb.BackupError) as caught:
            pb.restore(archive)
        self.assertIn('no space left on device', str(caught.exception))
        self.assertIn(self.safety_dir, str(caught.exception))
        self.assertEqual(self.service_calls, ['stop', 'start'])


class ValidationTests(BackupTestCase):
    def assert_rejected(self, archive):
        with self.assertRaises(pb.BackupError):
            pb.restore(archive)
        self.assertEqual(self.service_calls, [])          # an invalid backup changes nothing

    def test_not_an_archive(self):
        path = os.path.join(self.archive_dir, 'garbage.tar.gz')
        with open(path, 'wb') as handle:
            handle.write(b'not a tar.gz at all')
        self.assert_rejected(path)

    def test_missing_file(self):
        self.assert_rejected(os.path.join(self.archive_dir, 'absent.tar.gz'))

    def test_no_manifest(self):
        self.assert_rejected(self.build_archive(os.path.join(self.archive_dir, 'a.tar.gz'),
                                                [('readme.txt', b'x')]))

    def test_foreign_backup(self):
        self.assert_rejected(self.build_archive(os.path.join(self.archive_dir, 'a.tar.gz'),
                                                [('manifest.json', self.manifest(type='opnsense-backup'))]))
        self.assert_rejected(self.build_archive(os.path.join(self.archive_dir, 'b.tar.gz'),
                                                [('manifest.json', self.manifest(format=99))]))

    def test_damaged_configuration(self):
        self.assert_rejected(self.build_archive(os.path.join(self.archive_dir, 'a.tar.gz'), [
            ('manifest.json', self.manifest()),
            (pb.CONFIG_MEMBER, b'<ParentalControl><general>'),
        ]))
        self.assert_rejected(self.build_archive(os.path.join(self.archive_dir, 'b.tar.gz'), [
            ('manifest.json', self.manifest()),
            (pb.CONFIG_MEMBER, b'<WrongRoot><enabled>1</enabled></WrongRoot>'),
        ]))

    def test_damaged_state(self):
        for name in ('usage.json', 'requests.json'):
            self.assert_rejected(self.build_archive(os.path.join(self.archive_dir, name + '.tar.gz'), [
                ('manifest.json', self.manifest()),
                ('state/' + name, b'not json'),
            ]))

    def test_unexpected_file_in_the_archive(self):
        self.assert_rejected(self.build_archive(os.path.join(self.archive_dir, 'a.tar.gz'), [
            ('manifest.json', self.manifest()),
            ('../evil.txt', b'x'),
        ]))

    def test_the_event_log_is_not_validated_line_by_line(self):
        # the daemon skips unreadable lines, so a backup with one cannot be restored either
        archive = self.build_archive(os.path.join(self.archive_dir, 'a.tar.gz'), [
            ('manifest.json', self.manifest()),
            ('state/events.jsonl', b'not json\n{"ts": 1}\n'),
        ])
        self.assertEqual(pb.restore(archive)['status'], 'restored')


class MainContractTests(BackupTestCase):
    """The GUI relies on the JSON contract of the script's output."""

    def run_main(self, args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pb.main(['pc_backup.py'] + args)
        return code, out.getvalue().strip()

    def test_create_prints_the_archive_path(self):
        code, text = self.run_main(['create'])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(text))

    def test_restore_prints_json(self):
        archive = pb.create()
        code, text = self.run_main(['restore', archive])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text)['status'], 'restored')

    def test_failures_print_json_and_exit_nonzero(self):
        code, text = self.run_main(['restore', os.path.join(self.archive_dir, 'absent.tar.gz')])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(text)['status'], 'failed')
        code, text = self.run_main(['nonsense'])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(text)['status'], 'failed')


if __name__ == '__main__':
    unittest.main()