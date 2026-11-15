#!/usr/bin/env python3
"""Rewrites a PO file in template order: keeps existing translations, adds the given new ones, drops obsolete
strings. Usage: tools/update_po.py <locale> <json file with {msgid: translation}>   (the json is optional)"""
import json
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), '..'))
LANG = os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'OPNsense', 'ParentalControl', 'lang')
sys.path.insert(0, os.path.join(ROOT, 'src', 'opnsense', 'scripts', 'OPNsense', 'ParentalControl'))
from pc_i18n import parse_po  # noqa: E402


def quote(text):
    return '"%s"' % text.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')


def main():
    locale = sys.argv[1]
    new = json.load(open(sys.argv[2], encoding='utf-8')) if len(sys.argv) > 2 else {}
    with open(os.path.join(LANG, 'parentalcontrol.pot'), encoding='utf-8') as handle:
        pot = handle.read()
    ids = [i.replace('\\"', '"').replace('\\\\', '\\') for i in re.findall(r'^msgid "(.*)"$', pot, re.M)[1:]]
    path = os.path.join(LANG, locale + '.po')
    with open(path, encoding='utf-8') as handle:
        existing = parse_po(handle.read())
    existing.update(new)
    placeholders = lambda t: sorted(re.findall(r'%[sdr]|%02d', t))
    out, missing, bad = [], [], []
    for msgid in ids:
        text = existing.get(msgid)
        if not text:
            missing.append(msgid)
            continue
        if placeholders(msgid) != placeholders(text):
            bad.append(msgid)
        out.append('msgid %s\nmsgstr %s\n' % (quote(msgid), quote(text)))
    print('%d strings; missing: %s; bad placeholders: %s' % (len(ids), missing, bad))
    if missing or bad:
        return 1
    header = ('msgid ""\nmsgstr ""\n"Project-Id-Version: os-parentalcontrol\\n"\n"MIME-Version: 1.0\\n"\n'
              '"Content-Type: text/plain; charset=UTF-8\\n"\n"Content-Transfer-Encoding: 8bit\\n"\n"Language: %s\\n"\n' % locale)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(header + '\n' + '\n'.join(out))
    print('written')
    return 0


if __name__ == '__main__':
    sys.exit(main())
