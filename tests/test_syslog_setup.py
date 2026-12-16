"""syslog_setup.sh: exactly one local log definition, validated, and never a broken syslog-ng."""
import os
import stat
import subprocess
import tempfile
import unittest

from helpers import ROOT_DIR, SCRIPTS

SCRIPT = os.path.join(SCRIPTS, 'syslog_setup.sh')
SAMPLE = os.path.join(SCRIPTS, 'syslog-local.conf')

CORE_DEFINITION = '''destination d_local_parentalcontrol {
    file(
        "/var/log/parentalcontrol/parentalcontrol_${YEAR}${MONTH}${DAY}.log"
        create-dirs(yes)
        flags(syslog-protocol)
    );
};
'''
# what the plugin shipped before: filter + destination + log in one file. On
# OPNsense 26.x the syslog-ng-local.conf template generates the destination
# and log path for every file in Syslog/local/ itself, so this duplicates the
# object id and syslog-ng refuses the whole config.
LEGACY_DEFINITION = '''filter f_local_parentalcontrol {
    program("parentalcontrold");
};
destination d_local_parentalcontrol {
    file("/var/log/parentalcontrol/parentalcontrol_${YEAR}${MONTH}${DAY}.log" create-dirs(yes));
};
log {
    source(s_all);
    filter(f_local_parentalcontrol);
    destination(d_local_parentalcontrol);
};
'''
FAKE_CONFIGCTL = '''#!/bin/sh
[ "$1 $2 $3" = "template reload OPNsense/Syslog" ] || exit 0
out="$PC_GEN_DIR/syslog-ng-local.conf"
cat "$PC_TPL_DIR"/*.conf > "$out" 2>/dev/null || : > "$out"
# the template generates a destination and log path for every file in local/
for f in "$PC_TPL_DIR"/*.conf; do
    [ -e "$f" ] || continue
    cat "$FAKE_CORE_FILE" >> "$out"
done
[ "$FAKE_CORE_GENERATES" = "1" ] && cat "$FAKE_CORE_FILE" >> "$out"
echo regenerate >> "$FAKE_LOG"
'''
FAKE_SYSLOGNG = '''#!/bin/sh
echo check >> "$FAKE_LOG"
[ "$FAKE_SYNTAX_FAIL" = "1" ] && exit 1
count=$(grep -h 'destination d_local_parentalcontrol' "$PC_GEN_DIR"/*.conf | wc -l)
[ "$count" -gt 1 ] && exit 1
exit 0
'''
FAKE_SERVICE = '#!/bin/sh\necho "service $*" >> "$FAKE_LOG"\n'


class SyslogSetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.tpl_dir = os.path.join(self.tmp, 'templates')
        self.gen_dir = os.path.join(self.tmp, 'gen')
        self.log = os.path.join(self.tmp, 'calls.log')
        for directory in (self.tpl_dir, self.gen_dir):
            os.makedirs(directory)
        self.core_file = os.path.join(self.tmp, 'core.conf')
        with open(self.core_file, 'w') as handle:
            handle.write(CORE_DEFINITION)
        for name, body in (('configctl', FAKE_CONFIGCTL), ('syslog-ng', FAKE_SYSLOGNG), ('service', FAKE_SERVICE)):
            path = os.path.join(self.tmp, name)
            with open(path, 'w') as handle:
                handle.write(body)
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.tpl = os.path.join(self.tpl_dir, 'parentalcontrol.conf')

    def run_script(self, command='setup', **flags):
        env = dict(os.environ, PC_TPL_DIR=self.tpl_dir, PC_SYSLOG_SRC=SAMPLE, PC_GEN_DIR=self.gen_dir,
                   PC_SYSLOG_CONF=os.path.join(self.tmp, 'syslog-ng.conf'),
                   CONFIGCTL=os.path.join(self.tmp, 'configctl'), SYSLOGNG=os.path.join(self.tmp, 'syslog-ng'),
                   SERVICE=os.path.join(self.tmp, 'service'), FAKE_LOG=self.log, FAKE_CORE_FILE=self.core_file)
        env.update({k: str(v) for k, v in flags.items()})
        return subprocess.run(['sh', SCRIPT, command], env=env, capture_output=True, text=True)

    def calls(self):
        try:
            with open(self.log) as handle:
                return handle.read().split()
        except OSError:
            return []

    def definitions(self):
        total = 0
        for name in os.listdir(self.gen_dir):
            with open(os.path.join(self.gen_dir, name)) as handle:
                total += handle.read().count('destination d_local_parentalcontrol')
        return total

    def test_installs_our_definition_when_nothing_else_provides_it(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(os.path.exists(self.tpl))
        self.assertEqual(self.definitions(), 1)
        self.assertIn('service syslog-ng restart', ' '.join(self.calls()))
        self.assertIn('installed', result.stdout)

    def test_does_nothing_when_opnsense_provides_the_definition_itself(self):
        result = self.run_script(FAKE_CORE_GENERATES=1)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse(os.path.exists(self.tpl))
        self.assertEqual(self.definitions(), 1)                       # only the core one: no duplicate
        self.assertNotIn('check', self.calls())                       # nothing was changed, so nothing to validate
        self.assertNotIn('syslog-ng', ' '.join(self.calls()))         # and no restart

    def test_repairs_the_duplicate_definition_from_the_field(self):
        # state of the reported failure: the old full file (filter + destination + log)
        # is installed while OPNsense generates the same objects for it, so the
        # rendered config defines the destination twice and syslog-ng refuses it
        with open(self.tpl, 'w') as handle:
            handle.write(LEGACY_DEFINITION)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout)
        # the full file is replaced by the filter-only definition
        with open(self.tpl) as handle:
            self.assertNotIn('destination d_local_parentalcontrol', handle.read())
        self.assertEqual(self.definitions(), 1)                       # only the generated one remains
        self.assertIn('installed', result.stdout)

    def test_rolls_back_when_syslog_ng_rejects_the_result(self):
        result = self.run_script(FAKE_SYNTAX_FAIL=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR', result.stdout)
        self.assertFalse(os.path.exists(self.tpl))
        self.assertEqual(self.definitions(), 0)
        self.assertFalse(any(c == 'service' for c in self.calls()))   # syslog-ng is not restarted onto a bad config

    def test_cannot_validate_without_syslog_ng_means_not_installed(self):
        result = self.run_script(SYSLOGNG=os.path.join(self.tmp, 'missing'))
        self.assertEqual(result.returncode, 1)
        self.assertFalse(os.path.exists(self.tpl))

    def test_running_twice_gives_the_same_result(self):
        first = self.run_script()
        second = self.run_script()
        self.assertEqual((first.returncode, second.returncode), (0, 0))
        self.assertTrue(os.path.exists(self.tpl))
        self.assertEqual(self.definitions(), 1)

    def test_remove_deletes_the_definition_and_restarts(self):
        self.run_script()
        result = self.run_script('remove')
        self.assertEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(self.tpl))
        self.assertEqual(self.definitions(), 0)

    def test_unknown_command_is_rejected(self):
        self.assertEqual(self.run_script('explode').returncode, 2)

    def test_the_shipped_definition_only_defines_the_filter(self):
        # OPNsense generates the destination and the log path for every file in
        # Syslog/local/ itself; shipping them here too duplicates the object id
        # and syslog-ng rejects the whole config
        with open(SAMPLE) as handle:
            text = handle.read()
        self.assertEqual(text.count('filter f_local_parentalcontrol'), 1)
        self.assertIn('program("parentalcontrold")', text)
        self.assertNotIn('destination d_local_parentalcontrol', text)
        self.assertNotIn('log {', text)

    def test_the_plugin_no_longer_ships_the_definition_as_an_always_active_template(self):
        templates = os.path.join(ROOT_DIR, 'src', 'opnsense', 'service', 'templates')
        self.assertFalse(os.path.exists(templates), 'a static Syslog/local template would duplicate OPNsense\'s own')


if __name__ == '__main__':
    unittest.main()
