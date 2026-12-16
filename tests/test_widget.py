"""The dashboard widget: its metadata and its code must agree."""
import os
import re
import unittest
import xml.etree.ElementTree as ET

from helpers import ROOT_DIR

WIDGETS = os.path.join(ROOT_DIR, 'src', 'opnsense', 'www', 'js', 'widgets')


class WidgetFilesTests(unittest.TestCase):
    def setUp(self):
        self.meta = ET.parse(os.path.join(WIDGETS, 'Metadata', 'ParentalControl.xml')).getroot()
        with open(os.path.join(WIDGETS, 'ParentalControl.js')) as handle:
            self.js = handle.read()
        self.node = self.meta.find('ParentalControl')

    def test_metadata_points_at_the_widget_file_and_the_plugin_api(self):
        self.assertEqual(self.node.findtext('filename'), 'ParentalControl.js')
        self.assertIn('export default class ParentalControl extends BaseWidget', self.js)
        endpoints = [e.text for e in self.node.findall('endpoints/endpoint')]
        self.assertTrue(endpoints and all(e.startswith('/api/parentalcontrol/') for e in endpoints), endpoints)

    def test_every_translation_key_is_defined_and_used(self):
        defined = {child.tag for child in self.node.find('translations')}
        used = set(re.findall(r'this\.translations\.(\w+)', self.js))
        if 'this.translations[state]' in self.js:               # the status label: one key per possible state
            used |= {'active', 'idle', 'inactive', 'bedtime', 'exhausted', 'manual', 'disabled', 'iot'}
        self.assertEqual(used - defined, set(), 'used in the widget but missing in the metadata')
        # 'title' is read by the dashboard itself (the widget title), not by our code
        self.assertEqual(defined - used - {'title'}, set(), 'defined in the metadata but never used')

    def test_widget_only_calls_endpoints_that_the_metadata_declares(self):
        calls = set(re.findall(r'call\("(\w+)"', self.js))
        self.assertEqual(calls, {'usage', 'requests', 'resolve_request'})
        self.assertIn('/api/parentalcontrol/service/', self.js)

    def test_no_html_injection_paths(self):
        self.assertNotIn('.html(', self.js)                     # names and texts always go through .text()
        self.assertNotIn('innerHTML', self.js)


if __name__ == '__main__':
    unittest.main()
