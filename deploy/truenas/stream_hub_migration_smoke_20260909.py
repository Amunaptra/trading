"""Consistent SQLite backup and loopback-only target smoke test; no cutover."""
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path('/var/tmp/20260909-stream-hub')
NAME = 'stream-hub-migration-check-20260909'


def cmd(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise RuntimeError(f'{args[0]} failed, exit {result.returncode}')
    return result.stdout.strip()


def summary(path):
    with sqlite3.connect(f'file:{path}?mode=ro', uri=True) as db:
        assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        return {'integrity': 'ok', 'devices': db.execute('SELECT count(*) FROM devices').fetchone()[0]}


def source():
    destination = ROOT / 'hub-live-backup.sqlite3'
    assert not destination.exists()
    with sqlite3.connect('file:/mnt/SENG/stream-hub/data/hub.sqlite3?mode=ro', uri=True) as origin:
        with sqlite3.connect(destination) as backup:
            origin.backup(backup)
    destination.chmod(0o600)
    os.chown(destination, 950, 950)
    print(json.dumps({'backup': str(destination), 'sha256': hashlib.sha256(destination.read_bytes()).hexdigest(), **summary(destination)}), flush=True)


def target():
    expected = summary(ROOT / 'incoming/hub-live-backup.sqlite3')
    data = ROOT / 'validation-data-2'
    data.mkdir(mode=0o750)
    os.chown(data, 568, 568)
    dbfile = data / 'hub.sqlite3'
    shutil.copy2(ROOT / 'incoming/hub-live-backup.sqlite3', dbfile)
    os.chown(dbfile, 568, 568)
    config = json.loads((ROOT / 'incoming/source-compose.json').read_text())
    env = dict(config['services']['hub']['environment'])
    env['STREAM_HUB_MDNS'] = '0'
    env['STREAM_HUB_PORT'] = '8788'
    envfile = ROOT / 'validation.env'
    assert all('\n' not in str(value) for value in env.values())
    envfile.write_text('\n'.join(f'{key}={value}' for key, value in env.items()) + '\n')
    envfile.chmod(0o600)
    assert not cmd('docker', 'ps', '-aq', '--filter', f'name=^/{NAME}$')
    started = False
    try:
        cmd('docker', 'run', '-d', '--name', NAME, '--restart=no', '--user', '568:568',
            '-p', '127.0.0.1:18788:8788', '-v', f'{data}:/data',
            '--env-file', str(envfile), 'stream-hub:0.1.0')
        started = True
        base = 'http://127.0.0.1:18788'
        for attempt in range(30):
            try:
                with urllib.request.urlopen(base + '/healthz', timeout=2) as response:
                    assert json.load(response) == {'ok': True}
                break
            except OSError:
                if attempt == 29:
                    raise
                time.sleep(1)
        cookies = http.cookiejar.CookieJar()
        client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
        request = urllib.request.Request(base + '/api/v1/session', data=json.dumps({
            'username': env['STREAM_HUB_ADMIN_USERNAME'],
            'password': env['STREAM_HUB_ADMIN_PASSWORD'],
        }).encode(), headers={'Content-Type': 'application/json'})
        login = False
        api_device_count = None
        try:
            with client.open(request, timeout=10) as response:
                login = response.status == 200
        except urllib.error.HTTPError as exc:
            if exc.code != 401:
                raise
        if login:
            with client.open(base + '/api/v1/devices', timeout=10) as response:
                api_device_count = len(json.load(response))
                assert api_device_count == expected['devices']
        with client.open(base + '/ui/', timeout=10) as response:
            assert response.status == 200 and b'<html' in response.read().lower()
        result = {'health': True, 'login': login, 'ui': True, 'api_device_count': api_device_count,
                  'auth_pending': not login,
                  'db': summary(dbfile), 'loopback_only': True, 'production_cutover': False}
        (ROOT / 'target-smoke-result.json').write_text(json.dumps(result, indent=2))
        print(json.dumps(result), flush=True)
    finally:
        if started:
            cmd('docker', 'stop', '--time', '20', NAME)
            cmd('docker', 'rm', NAME)
        envfile.unlink(missing_ok=True)


if __name__ == '__main__':
    assert os.geteuid() == 0
    os.umask(0o077)
    {'source': source, 'target': target}[sys.argv[1]]()
