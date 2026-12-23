"""The repository layout that the package build depends on."""
import os
import re
import subprocess
import unittest

from helpers import ROOT_DIR

try:
    import yaml
except ImportError:                                             # optional: the CI installs it
    yaml = None

HOOKS = ('post-install.sh', 'pre-deinstall.sh', 'post-deinstall.sh')


def read(*parts):
    with open(os.path.join(ROOT_DIR, *parts)) as handle:
        return handle.read()


class PackageHookTests(unittest.TestCase):
    def test_hooks_live_in_scripts_with_plain_names(self):
        for name in HOOKS:
            path = os.path.join(ROOT_DIR, 'scripts', name)
            self.assertTrue(os.path.isfile(path), name)
            self.assertTrue(os.access(path, os.X_OK), name + ' must be executable')
            self.assertTrue(read('scripts', name).startswith('#!/bin/sh'), name)
            self.assertEqual(subprocess.run(['sh', '-n', path]).returncode, 0, name)
        for old in ('+POST_INSTALL', '+PRE_DEINSTALL', '+POST_DEINSTALL'):
            self.assertFalse(os.path.exists(os.path.join(ROOT_DIR, old)), old + ' was renamed')

    def test_hooks_do_what_the_documentation_says(self):
        self.assertIn('syslog_setup.sh setup', read('scripts', 'post-install.sh'))
        self.assertIn('parentalcontrol uninstall', read('scripts', 'pre-deinstall.sh'))
        self.assertIn('filter reload', read('scripts', 'post-deinstall.sh'))

    def test_nothing_refers_to_the_old_hook_names(self):
        for root, dirs, files in os.walk(ROOT_DIR):
            dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', '__pycache__')]
            for name in files:
                if name == 'test_repo_layout.py':
                    continue
                path = os.path.join(root, name)
                try:
                    with open(path) as handle:
                        text = handle.read()
                except (UnicodeDecodeError, OSError):
                    continue
                self.assertIsNone(re.search(r'\+(POST_INSTALL|PRE_DEINSTALL|POST_DEINSTALL)', text),
                                  os.path.relpath(path, ROOT_DIR))


class BuildWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = read('.github', 'workflows', 'build-pkg.yml')

    def test_workflow_matches_the_makefile_and_the_layout(self):
        makefile = read('Makefile')
        name = re.search(r'^PLUGIN_NAME=\s*(\S+)', makefile, re.M).group(1)
        self.assertIn('PLUGIN_NAME: %s' % name, self.text)
        self.assertIn('PLUGIN_CATEGORY: net', self.text)
        self.assertIn('.include "../../Mk/plugins.mk"', makefile)          # category/name: two levels deep
        for item in ('plugin-src/src', 'plugin-src/scripts', 'plugin-src/Makefile', 'plugin-src/pkg-descr'):
            self.assertIn(item, self.text)
            self.assertTrue(os.path.exists(os.path.join(ROOT_DIR, item.split('/', 1)[1])), item)

    @unittest.skipIf(yaml is None, 'PyYAML is not installed')
    def test_workflow_is_valid_yaml_with_build_release_and_repo_jobs(self):
        data = yaml.safe_load(self.text)
        self.assertEqual(set(data['jobs']), {'build', 'release', 'repo'})
        matrix = data['jobs']['build']['strategy']['matrix']['include']
        self.assertTrue(all({'opnsense_version', 'freebsd_release', 'plugins_branch'} <= set(m) for m in matrix))
        for m in matrix:
            # the plugins master branch ships Mk/devel.mk, which forces the
            # -devel package suffix; only stable branches build plain packages
            self.assertTrue(m['plugins_branch'].startswith('stable/'), m['plugins_branch'])
        self.assertEqual(data['jobs']['release']['needs'], 'build')
        self.assertEqual(data['jobs']['repo']['needs'], 'build')
        self.assertIn('tags', data[True]['push'] if True in data else data['on']['push'])    # 'on' parses as True in YAML 1.1

    def test_ci_checks_the_new_hook_scripts(self):
        ci = read('.github', 'workflows', 'ci.yml')
        for name in HOOKS:
            self.assertIn('scripts/' + name, ci)


class PackageRepositoryTests(unittest.TestCase):
    """The package doubles as its own pkg repository registration (GUI install/updates)."""

    def test_makefile_builds_a_plain_release_package(self):
        # the GUI hides remote *-devel packages on non-devel builds, so the
        # package that ships through the repository must not carry the suffix
        makefile = read('Makefile')
        self.assertNotIn('PLUGIN_DEVEL', makefile)

    def test_repo_registration_ships_with_the_package(self):
        conf = read('src', 'etc', 'pkg', 'repos', 'ParentalControl.conf')
        self.assertIn('joost01.github.io/opnsense_parentalcontrol/${ABI}', conf)
        self.assertIn('signature_type: "pubkey"', conf)
        self.assertIn('/usr/local/etc/pkg/keys/parentalcontrol.pub', conf)
        with open(os.path.join(ROOT_DIR, 'src', 'etc', 'pkg', 'keys', 'parentalcontrol.pub')) as handle:
            self.assertTrue(handle.read().startswith('-----BEGIN PUBLIC KEY-----'))

    def test_the_repository_is_published_to_github_pages(self):
        text = read('.github', 'workflows', 'build-pkg.yml')
        self.assertIn('gh-pages', text)
        self.assertIn('pkg repo', text)


if __name__ == '__main__':
    unittest.main()
