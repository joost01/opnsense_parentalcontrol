#!/usr/local/bin/python3
"""Backup and restore of all plugin data.

create:            builds an archive in /tmp with the plugin configuration section and the
                   persistent state (usage history, extra time requests, event log) and prints
                   its path; the GUI offers it for download.
restore <archive>: verifies the archive, stops the daemon, keeps a copy of the current data,
                   restores configuration and state and starts the daemon again.

The queue directory is deliberately not part of a backup: queued commands are transient and
must not run twice.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import xml.etree.ElementTree as ET

from pc_i18n import _

CONFIG_XML = '/conf/config.xml'
DB_DIR = '/var/db/parentalcontrol'
STATE_FILES = ('usage.json', 'requests.json', 'events.jsonl')   # everything the daemon keeps
VERSION_FILE = '/usr/local/opnsense/version/parentalcontrol'
SERVICE_SH = '/usr/local/opnsense/scripts/OPNsense/ParentalControl/service.sh'
SAFETY_DIR = '/var/backups/parentalcontrol'                      # copies of the data from before a restore
TMP_DIR = '/tmp'
CONFIG_MEMBER = 'OPNsense-ParentalControl.xml'
FORMAT = 1


class BackupError(Exception):
    """A user visible problem with a backup or restore."""


def plugin_version():
    """The version of the installed plugin, for the manifest."""
    try:
        with open(VERSION_FILE) as handle:
            return str(json.load(handle).get('product_version', ''))
    except (OSError, ValueError):
        return ''


def add_member(archive, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = int(time.time())
    archive.addfile(info, io.BytesIO(data))


def create():
    """Write the backup archive and return its path."""
    try:
        root = ET.parse(CONFIG_XML).getroot()
    except (OSError, ET.ParseError):
        raise BackupError(_('The configuration could not be read.'))
    holder = root.find('OPNsense')
    section = holder.find('ParentalControl') if holder is not None else None

    manifest = {
        'type': 'parentalcontrol-backup',
        'format': FORMAT,
        'plugin_version': plugin_version(),
        'created': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
    }
    path = os.path.join(TMP_DIR, time.strftime('parentalcontrol-backup-%Y%m%d-%H%M%S.tar.gz'))
    with tarfile.open(path, 'w:gz') as archive:
        add_member(archive, 'manifest.json', json.dumps(manifest, indent=1).encode('utf-8'))
        if section is not None:
            add_member(archive, CONFIG_MEMBER, ET.tostring(section, encoding='unicode').encode('utf-8'))
        for name in STATE_FILES:
            src = os.path.join(DB_DIR, name)
            if os.path.isfile(src):
                with open(src, 'rb') as handle:
                    add_member(archive, 'state/' + name, handle.read())
    return path


def verify(archive_path):
    """Check the archive and extract it to a temporary directory. Returns (directory, manifest).

    Everything is checked before a restore changes anything, and exactly the extracted files are
    validated, so a damaged or unexpected archive fails here.
    """
    if not os.path.isfile(archive_path):
        raise BackupError(_('The backup file does not exist.'))
    try:
        archive = tarfile.open(archive_path, 'r:gz')
    except (tarfile.TarError, OSError):
        raise BackupError(_('The file is not a valid parental control backup archive.'))
    target = tempfile.mkdtemp(prefix='parentalcontrol-restore-')
    try:
        with archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                parts = member.name.replace('\\', '/').split('/')
                if member.name.startswith('/') or '..' in parts:
                    raise BackupError(_('The backup contains an unexpected file (%s).') % member.name)
                archive.extract(member, target)
        try:
            with open(os.path.join(target, 'manifest.json'), encoding='utf-8') as handle:
                manifest = json.load(handle)
        except (OSError, ValueError):
            raise BackupError(_('The file is not a valid parental control backup archive.'))
        if not isinstance(manifest, dict) or manifest.get('type') != 'parentalcontrol-backup' \
                or manifest.get('format') != FORMAT:
            raise BackupError(_('This file is not a parental control backup.'))
        config_path = os.path.join(target, CONFIG_MEMBER)
        if os.path.isfile(config_path):
            try:
                section = ET.parse(config_path).getroot()
            except ET.ParseError:
                raise BackupError(_('The configuration in the backup is damaged.'))
            if section.tag != 'ParentalControl':
                raise BackupError(_('The configuration in the backup has an unexpected structure.'))
        for name in ('usage.json', 'requests.json'):        # read with json.load: must be valid
            path = os.path.join(target, 'state', name)
            if os.path.isfile(path):
                try:
                    with open(path, encoding='utf-8') as handle:
                        json.load(handle)
                except (OSError, ValueError):
                    raise BackupError(_('%s in the backup is damaged.') % name)
    except BackupError:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return target, manifest


def service(action):
    """Start or stop the daemon through service.sh (it also handles the supervisor)."""
    try:
        subprocess.run(['/bin/sh', SERVICE_SH, action], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        pass


def save_current():
    """Keep a copy of the current configuration and state, so a restore can be undone."""
    os.makedirs(SAFETY_DIR, exist_ok=True)
    if os.path.isfile(CONFIG_XML):
        shutil.copy2(CONFIG_XML, os.path.join(SAFETY_DIR, 'config-prev.xml'))
    previous = os.path.join(SAFETY_DIR, 'state-prev')
    os.makedirs(previous, exist_ok=True)
    for name in STATE_FILES:
        src = os.path.join(DB_DIR, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(previous, name))


def restore_config(config_src):
    """Replace the plugin section of the live configuration with the one from the backup."""
    with open(config_src, 'rb') as handle:
        data = handle.read()
    try:
        section = ET.fromstring(data)
    except ET.ParseError:
        raise BackupError(_('The configuration in the backup is damaged.'))
    if section.tag != 'ParentalControl':
        raise BackupError(_('The configuration in the backup has an unexpected structure.'))
    try:
        root = ET.parse(CONFIG_XML).getroot()
    except (OSError, ET.ParseError):
        raise BackupError(_('The configuration could not be read.'))
    holder = root.find('OPNsense')
    if holder is None:
        holder = ET.SubElement(root, 'OPNsense')
    for child in list(holder):
        if child.tag == 'ParentalControl':
            holder.remove(child)
    holder.append(section)
    payload = ('<?xml version="1.0"?>\n' + ET.tostring(root, encoding='unicode')).encode('utf-8')
    ET.fromstring(payload)                                  # final check before anything is written
    tmp = CONFIG_XML + '.pc-restore-tmp'
    with open(tmp, 'wb') as handle:
        handle.write(payload)
    os.chmod(tmp, 0o640)
    os.replace(tmp, CONFIG_XML)                             # atomic: the old config is never half written


def restore_state(state_src):
    """Put the state files from the backup in place; returns their names."""
    os.makedirs(DB_DIR, exist_ok=True)
    shutil.rmtree(os.path.join(DB_DIR, 'queue'), ignore_errors=True)   # queued commands are transient
    restored = []
    if os.path.isdir(state_src):
        for name in STATE_FILES:
            src = os.path.join(state_src, name)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(DB_DIR, name))
                restored.append(name)
    return restored


def restore(archive_path):
    """Restore configuration and state from a backup archive."""
    target, _manifest = verify(archive_path)                # everything is checked before anything changes
    config_src = os.path.join(target, CONFIG_MEMBER)
    state_src = os.path.join(target, 'state')
    service('stop')
    try:
        save_current()
        if os.path.isfile(config_src):
            restore_config(config_src)
        restored = restore_state(state_src)
    except Exception as err:
        service('start')                                    # never leave the daemon stopped
        shutil.rmtree(target, ignore_errors=True)
        if isinstance(err, BackupError):
            raise
        raise BackupError(_('The restore failed (%s). A copy of the data from before the restore is in %s.')
                          % (err, SAFETY_DIR))
    service('start')
    result = {
        'status': 'restored',
        'config': os.path.isfile(config_src),
        'state': restored,
        'message': _('The backup was restored. The plugin was restarted.'),
    }
    shutil.rmtree(target, ignore_errors=True)
    return result


def main(argv):
    try:
        if len(argv) == 2 and argv[1] == 'create':
            print(create())
            return 0
        if len(argv) == 3 and argv[1] == 'restore':
            print(json.dumps(restore(argv[2])))
            return 0
        raise BackupError(_('Usage: pc_backup.py create | restore <archive>'))
    except BackupError as err:
        print(json.dumps({'status': 'failed', 'message': str(err)}))
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))