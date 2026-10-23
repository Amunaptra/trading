"""User-authorized one-shot V4 UI password reset; never persist plaintext."""
import copy
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import shutil
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash

root = Path('/srv/ai-server/trading')
auth_path = root / 'execution_layer_v4/secrets/admin_auth.json'
before = auth_path.read_bytes()
stat = auth_path.stat()
auth = json.loads(before)
assert auth.get('username') == 'admin' and auth.get('password_hash')
stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
backup = root / 'backups' / ('v4_admin_password_reset_' + stamp)
backup.mkdir(mode=0o700)
saved = backup / 'admin_auth.json'
saved.write_bytes(before)
saved.chmod(0o600)
password = secrets.token_urlsafe(18)
updated = copy.deepcopy(auth)
updated['password_hash'] = generate_password_hash(password, method='scrypt')
updated['password_updated_at'] = datetime.now(timezone.utc).isoformat()
temporary = auth_path.with_name('admin_auth.reset-' + stamp + '.tmp')
fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w') as handle:
    json.dump(updated, handle, indent=2)
    handle.write('\n')
    handle.flush()
    os.fsync(handle.fileno())
os.chown(temporary, stat.st_uid, stat.st_gid)
assert auth_path.read_bytes() == before, 'Concurrent auth change; reset aborted'
os.replace(temporary, auth_path)
try:
    jar = http.cookiejar.CookieJar()
    client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    data = urllib.parse.urlencode({'username': 'admin', 'password': password}).encode()
    with client.open('http://127.0.0.1:8094/admin/login', data=data, timeout=30) as response:
        assert response.status == 200 and urllib.parse.urlparse(response.url).path == '/admin'
        response.read()
    assert any(cookie.name == 'v4_admin_session' for cookie in jar)
    logout = urllib.request.Request('http://127.0.0.1:8094/admin/logout', data=b'', method='POST')
    with client.open(logout, timeout=30) as response:
        assert urllib.parse.urlparse(response.url).path == '/admin/login'
except Exception:
    # Restore only if no concurrent password update occurred.
    if json.loads(auth_path.read_bytes()) == updated:
        shutil.copyfile(saved, auth_path)
        os.chown(auth_path, stat.st_uid, stat.st_gid)
        os.chmod(auth_path, stat.st_mode & 0o777)
    raise
receipt = {'utc': stamp, 'username': 'admin', 'login_http': 200,
           'authenticated_path': '/admin', 'test_session_logged_out': True,
           'password_stored_as': 'scrypt hash only', 'trading_changes': False,
           'backup': str(backup), 'session_secret_preserved': True}
(backup / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
(backup / 'receipt.json').chmod(0o600)
note = ('\n## ' + stamp + ' — User-authorized V4 admin password reset\n\n'
        'Forgotten UI password replaced with a generated password, stored only as scrypt. '
        'Backup: ' + str(backup) + '. Actual HTTP login reached /admin (200), then test session logged out. '
        'Username admin; session secret preserved; no engine/config/exchange changes or restart. '
        'Rollback: restore protected backup admin_auth.json to execution_layer_v4/secrets/admin_auth.json '
        'with original owner and mode 600. No plaintext password in project files.\n')
for relative in ['CHANGELOG_AFTER_FULL_BACKUP.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md']:
    path = root / relative
    shutil.copy2(path, backup / path.name)
    with path.open('a') as handle:
        handle.write(note)
print(json.dumps({**receipt, 'new_password': password}))
