"""Static checks of the Volt views: responsive rules are present, translations are used safely."""
import os
import re
import unittest

from helpers import ROOT_DIR

VIEWS = os.path.join(ROOT_DIR, 'src', 'opnsense', 'mvc', 'app', 'views', 'OPNsense', 'ParentalControl')


def read(name):
    with open(os.path.join(VIEWS, name)) as handle:
        return handle.read()


class ViewTests(unittest.TestCase):
    def test_no_empty_translation_calls(self):
        # lang._('') returns the metadata header of the translation file instead of an empty string
        for name in os.listdir(VIEWS):
            self.assertNotRegex(read(name), r"lang\._\(''\)", name)

    def test_overview_css_is_balanced_and_responsive(self):
        css = re.search(r'<style>(.*?)</style>', read('overview.volt'), re.S).group(1)
        self.assertEqual(css.count('{'), css.count('}'))
        for rule in ('@media (max-width: 767px)', '.pc-cards', 'min-height: 44px', 'has-pending', 'content: attr(data-label)',
                     '.pc-cards thead { display: none; }'):
            self.assertIn(rule, css)

    def test_overview_structure_for_small_screens(self):
        html = read('overview.volt')
        self.assertEqual(len(re.findall(r'class="[^"]*\bemergencyAct\b', html)), 2)       # desktop and mobile button
        self.assertIn('hidden-xs', html)
        self.assertIn('visible-xs-block', html)
        for table in ('usage_table', 'req_table', 'blocks_table'):
            self.assertRegex(html, r'<table id="%s" class="[^"]*pc-cards' % table)
        for section in ('sec_groups', 'sec_requests', 'group_detail', 'sec_emergency', 'overview_root'):
            self.assertIn('id="%s"' % section, html)

    def test_deep_links_and_refresh_on_return(self):
        js = read('overview.volt')
        for needle in ('#requests', '#group=', 'visibilitychange', 'replaceState', 'document.title'):
            self.assertIn(needle, js)

    def test_device_information_is_present(self):
        html = read('overview.volt')
        for needle in ('id="devices_table"', 'pc-devices', 'device_days', 'sessionText', 'by_device', 'fmtBytes'):
            self.assertIn(needle, html)
        self.assertRegex(html, r'<table id="devices_table" class="[^"]*pc-cards')

    def test_actions_menu_does_not_use_bootstrap_dropdown_and_stays_above_any_layer(self):
        # Bootstrap's dropdown plugin adds a full-screen backdrop on touch devices; together with a statically
        # positioned menu it swallowed the taps on the menu items (the actions did nothing on a phone).
        html = read('overview.volt')
        self.assertNotIn('data-toggle="dropdown"', html)
        self.assertIn('pc-menu-toggle', html)
        css = re.search(r'<style>(.*?)</style>', html, re.S).group(1)
        rule = re.search(r'#overview_root \.dropdown-menu \{([^}]*)\}', css).group(1)
        self.assertNotIn('position: static', rule)
        self.assertIn('position: relative', rule)
        self.assertRegex(rule, r'z-index:\s*1000')

    def test_all_views_have_balanced_script_blocks(self):
        for name in os.listdir(VIEWS):
            text = read(name)
            self.assertEqual(text.count('<script>'), text.count('</script>'), name)


if __name__ == '__main__':
    unittest.main()
