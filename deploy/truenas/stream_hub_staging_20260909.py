"""Build and verify an isolated Stream Hub Custom App on the new TrueNAS.

This is a manually phased migration helper, not a cutover tool.  It never stops
or changes the source app or a player.  The target omits ``mdns`` and exposes
the Hub only through a read-mostly reverse proxy; its backup worker can only
reach the cloned SQLite files.

Run the source phase as root on 192.168.100.142 and target phases as root on
192.168.100.197.  Transfer the restricted source output directory into the
target ``INCOMING`` directory out of band.  Do not publish either directory:
``source-compose.json`` contains application secrets.
"""

from __future__ import annotations

import argparse
import copy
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


SOURCE_ROOT = Path("/mnt/SENG/stream-hub")
TARGET_ROOT = Path("/mnt/SlotEng/Project/stream-hub")
WORK_ROOT = Path("/var/tmp/20260909-stream-hub")
INCOMING = WORK_ROOT / "incoming"
SOURCE_APP = "stream-hub"
STAGING_APP = "stream-hub-staging"
STAGING_DATA = TARGET_ROOT / "staging" / "data"
STAGING_BACKUPS = TARGET_ROOT / "staging" / "backups"
STAGING_PROXY = TARGET_ROOT / "staging" / "proxy"
STAGING_ADDRESS = "192.168.100.197"
STAGING_PORT = 8788
CONTAINER_PORT = 8788
IMAGE_ID = "sha256:8aef27c32250bb8f680f28cee3d56f97f6cdd22f78e6727eda1b074ca8f31c67"
# Independently tag the already-inspected nginx 1.27.5 base used by the target
# Machine Track UI.  Pin the image ID as well, so this app does not depend on
# the other project's tag continuing to exist.
NGINX_IMAGE = "stream-hub-proxy:20260909"
SOURCE_TRANSFER_UID = 950


def posix(path: Path) -> str:
    """Render NAS paths consistently when the helper self-test runs on Windows."""
    return path.as_posix()


def run(*args: str, timeout: int = 300) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        # Arguments and stdout can contain credentials.  Keep errors bounded and
        # do not echo argv or stdout.
        raise RuntimeError(f"{args[0]} failed ({result.returncode}): {result.stderr[:1000]}")
    return result.stdout.strip()


def api(method: str, *args: object) -> object:
    return json.loads(run("midclt", "call", method, *map(json.dumps, args)))


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write_private(path: Path, value: object) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def sqlite_summary(path: Path) -> dict[str, object]:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchall()
        if integrity != [("ok",)]:
            raise RuntimeError(f"SQLite integrity failed: {integrity!r}")
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        result: dict[str, object] = {"integrity": "ok"}
        for table in ("devices", "desired_configs", "reported_configs", "commands", "stream_health"):
            if table in tables:
                quoted = table.replace('"', '""')
                result[table] = connection.execute(
                    f'SELECT COUNT(*) FROM "{quoted}"'
                ).fetchone()[0]
        return result


def ensure_private_tree(path: Path) -> None:
    """Fail closed if staging evidence is readable by group/other."""
    for item in (path, *path.rglob("*")):
        if item.is_symlink():
            raise RuntimeError(f"symlink is not allowed in migration evidence: {item}")
        if item.stat().st_mode & 0o077:
            raise RuntimeError(f"migration evidence permissions are too broad: {item}")


def source_snapshot() -> None:
    if not SOURCE_ROOT.is_dir() or TARGET_ROOT.exists():
        raise RuntimeError("source/target path identity check failed")
    instance = api("app.get_instance", SOURCE_APP)
    if not isinstance(instance, dict) or instance.get("state") != "RUNNING":
        raise RuntimeError("source Stream Hub must remain RUNNING for online snapshot")

    output = WORK_ROOT / "online-snapshot"
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    database = output / "hub-online.sqlite3"
    source_uri = f"file:{SOURCE_ROOT / 'data/hub.sqlite3'}?mode=ro"
    with sqlite3.connect(source_uri, uri=True) as origin:
        with sqlite3.connect(database) as backup:
            origin.backup(backup)
    database.chmod(0o600)

    # app.config is the real deployed compose input.  Preserve it privately so
    # the target is derived from evidence instead of a guessed compose file.
    compose = api("app.config", SOURCE_APP)
    if not isinstance(compose, dict) or set(compose.get("services", {})) != {
        "hub", "backup", "mdns"
    }:
        raise RuntimeError("unexpected source service inventory")
    write_private(output / "source-compose.json", compose)
    manifest = {
        "schema": "stream-hub-online-snapshot/v1",
        "source_app_state": "RUNNING",
        "database": database.name,
        "database_size": database.stat().st_size,
        "database_sha256": sha256(database),
        "database_summary": sqlite_summary(database),
        "image_id": IMAGE_ID,
        "source_unchanged": True,
    }
    write_private(output / "online-snapshot-manifest.json", manifest)
    for item in (output, *output.rglob("*")):
        os.chown(item, SOURCE_TRANSFER_UID, SOURCE_TRANSFER_UID)
    ensure_private_tree(output)
    print(json.dumps({k: v for k, v in manifest.items() if k != "database_summary"}))
    print("SOURCE_ONLINE_SNAPSHOT_READY; source app was not changed", flush=True)


def split_volume_target(volume: str) -> tuple[str, str, str]:
    """Return source, container target and optional suffix for short syntax."""
    parts = volume.split(":")
    if len(parts) not in (2, 3):
        raise RuntimeError(f"unsupported compose volume syntax: {volume!r}")
    return parts[0], parts[1], "" if len(parts) == 2 else ":" + parts[2]


def nginx_config() -> str:
    """Proxy UI/login/read APIs while rejecting every device/write endpoint."""
    return """server {
    listen 8788;
    server_tokens off;
    add_header X-Stream-Hub-Mode "staging-read-only" always;

    location = /api/v1/session {
        limit_except POST DELETE { deny all; }
        proxy_pass http://hub:8788;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }

    location ~ ^/api/v1/(admin/profile|devices(?:/.*)?)$ {
        limit_except GET HEAD { deny all; }
        proxy_pass http://hub:8788;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }

    location = /healthz {
        limit_except GET HEAD { deny all; }
        proxy_pass http://hub:8788;
    }

    location = / {
        limit_except GET HEAD { deny all; }
        proxy_pass http://hub:8788;
    }

    location /ui/ {
        limit_except GET HEAD { deny all; }
        proxy_pass http://hub:8788;
    }

    location / { return 403; }
}
"""


def rewrite_bind(volume: str) -> str:
    host, container, suffix = split_volume_target(volume)
    expected = {
        "/data": posix(SOURCE_ROOT / "data"),
        "/backups": posix(SOURCE_ROOT / "backups"),
    }
    replacements = {
        "/data": posix(STAGING_DATA),
        "/backups": posix(STAGING_BACKUPS),
    }
    if container not in expected or host != expected[container]:
        raise RuntimeError(f"unreviewed bind mount: {host}:{container}")
    return f"{replacements[container]}:{container}{suffix}"


def build_staging_config(source: dict[str, object]) -> tuple[dict[str, object], dict[str, object]]:
    services = source.get("services")
    if not isinstance(services, dict) or set(services) != {"hub", "backup", "mdns"}:
        raise RuntimeError("source compose is not the observed three-service deployment")
    hub = copy.deepcopy(services["hub"])
    backup = copy.deepcopy(services["backup"])
    if not isinstance(hub, dict):
        raise RuntimeError("hub service is invalid")
    if not isinstance(backup, dict):
        raise RuntimeError("backup service is invalid")
    # The source Hub uses host networking.  That is intentionally translated
    # to the isolated staging_internal network below; only privileged/host
    # namespace requests that cannot be safely translated are rejected.
    if hub.get("privileged") is True:
        raise RuntimeError("refusing a privileged staging hub")
    if hub.get("pid") == "host" or hub.get("ipc") == "host":
        raise RuntimeError("refusing host pid/ipc namespaces")

    environment = hub.get("environment")
    if not isinstance(environment, dict) or "STREAM_HUB_MDNS" not in environment:
        raise RuntimeError("observed STREAM_HUB_MDNS control is absent; do not invent a toggle")
    environment["STREAM_HUB_MDNS"] = "0"

    volumes = hub.get("volumes")
    if not isinstance(volumes, list) or not all(isinstance(v, str) for v in volumes):
        raise RuntimeError("expected source short-syntax hub volumes")
    rewritten = [rewrite_bind(volume) for volume in volumes]
    if sum(split_volume_target(volume)[1] == "/data" for volume in volumes) != 1:
        raise RuntimeError("expected exactly one /data bind")
    hub["volumes"] = rewritten
    hub.pop("network_mode", None)
    hub.pop("ports", None)
    hub.pop("depends_on", None)
    hub["networks"] = ["staging_internal"]

    backup_volumes = backup.get("volumes")
    if not isinstance(backup_volumes, list) or not all(isinstance(v, str) for v in backup_volumes):
        raise RuntimeError("expected source short-syntax backup volumes")
    backup["volumes"] = [rewrite_bind(volume) for volume in backup_volumes]
    if {split_volume_target(volume)[1] for volume in backup_volumes} != {"/data", "/backups"}:
        raise RuntimeError("backup service must have only /data and /backups binds")
    backup.pop("ports", None)
    backup.pop("depends_on", None)
    backup.pop("networks", None)
    backup["network_mode"] = "none"

    proxy = {
        "image": NGINX_IMAGE,
        "restart": "unless-stopped",
        "depends_on": ["hub"],
        "ports": [f"{STAGING_ADDRESS}:{STAGING_PORT}:{CONTAINER_PORT}"],
        "volumes": [f"{posix(STAGING_PROXY / 'nginx.conf')}:/etc/nginx/conf.d/default.conf:ro"],
        "networks": ["staging_internal", "staging_ingress"],
    }

    config = copy.deepcopy(source)
    config.pop("name", None)  # TrueNAS owns the Compose project name.
    config["services"] = {"hub": hub, "backup": backup, "proxy": proxy}
    config["networks"] = {
        "staging_internal": {"internal": True},
        # The proxy is the only LAN-facing service.  Hub/backup remain on the
        # internal network; the proxy has no dynamic upstreams or credentials.
        "staging_ingress": {},
    }
    serialized = json.dumps(config)
    if posix(SOURCE_ROOT) in serialized or '"mdns"' in serialized:
        raise RuntimeError("source path or mDNS service leaked into staging config")
    plan = {
        "app_name": STAGING_APP,
        "services": ["hub", "backup", "proxy"],
        "omitted_services": ["mdns"],
        "bind": f"{STAGING_ADDRESS}:{STAGING_PORT}",
        "container_port": CONTAINER_PORT,
        "data_path": posix(STAGING_DATA),
        "backup_path": posix(STAGING_BACKUPS),
        "mdns_disabled_with_observed_setting": True,
        "docker_network_internal": True,
        "device_and_admin_write_endpoints_blocked_by_proxy": True,
        "source_app_unchanged": True,
    }
    return config, plan


def target_import() -> None:
    if not TARGET_ROOT.is_dir() or SOURCE_ROOT.exists():
        raise RuntimeError("source/target path identity check failed")
    ensure_private_tree(INCOMING)
    manifest = json.loads((INCOMING / "online-snapshot-manifest.json").read_text())
    source_db = INCOMING / manifest["database"]
    if manifest.get("image_id") != IMAGE_ID or sha256(source_db) != manifest.get("database_sha256"):
        raise RuntimeError("snapshot/image manifest mismatch")
    if sqlite_summary(source_db) != manifest.get("database_summary"):
        raise RuntimeError("snapshot database summary mismatch")
    if run("docker", "image", "inspect", "stream-hub:0.1.0", "--format", "{{.Id}}") != IMAGE_ID:
        raise RuntimeError("target image ID mismatch")

    source_compose = json.loads((INCOMING / "source-compose.json").read_text())
    _, plan = build_staging_config(source_compose)
    staging_root = TARGET_ROOT / "staging"
    staging_root.mkdir(mode=0o750, exist_ok=False)
    os.chown(staging_root, 568, 568)
    STAGING_DATA.mkdir(mode=0o750)
    STAGING_BACKUPS.mkdir(mode=0o750)
    STAGING_PROXY.mkdir(mode=0o755)
    # The dataset previously carried named-user ACL exposure.  Do not rely on
    # mode bits alone for the cloned DB (it contains device token hashes and
    # administrator credential material).
    for private_directory in (staging_root, STAGING_DATA, STAGING_BACKUPS):
        run("setfacl", "-b", "-k", posix(private_directory))
    os.chown(STAGING_DATA, 568, 568)
    os.chown(STAGING_BACKUPS, 568, 568)
    proxy_config = STAGING_PROXY / "nginx.conf"
    proxy_config.write_text(nginx_config(), encoding="utf-8")
    proxy_config.chmod(0o444)
    status_file = staging_root / "STAGING_READ_ONLY.txt"
    status_file.write_text(
        "STAGING ONLY - old 192.168.100.142 remains authoritative.\n"
        "Device heartbeats and all non-session API writes are blocked by the proxy.\n"
        "Do not redirect players until a separately approved cutover.\n",
        encoding="utf-8",
    )
    status_file.chmod(0o444)
    temporary = STAGING_DATA / ".hub.sqlite3.importing"
    shutil.copyfile(source_db, temporary)
    if sha256(temporary) != manifest["database_sha256"]:
        raise RuntimeError("target copy hash mismatch")
    os.chown(temporary, 568, 568)
    temporary.chmod(0o600)
    temporary.replace(STAGING_DATA / "hub.sqlite3")
    write_private(WORK_ROOT / "target-staging-plan.redacted.json", plan)
    print(json.dumps({**plan, "database_summary": sqlite_summary(STAGING_DATA / "hub.sqlite3")}))
    print("TARGET_SNAPSHOT_IMPORTED; no app was created", flush=True)


def app_names() -> set[str]:
    result = api("app.query")
    if not isinstance(result, list):
        raise RuntimeError("unexpected app.query result")
    return {
        str(item.get("id") or item.get("name"))
        for item in result
        if isinstance(item, dict)
    }


def target_create() -> None:
    names = app_names()
    if SOURCE_APP in names or STAGING_APP in names:
        raise RuntimeError("production or staging Stream Hub app already exists on target")
    database = STAGING_DATA / "hub.sqlite3"
    if sqlite_summary(database).get("integrity") != "ok":
        raise RuntimeError("staging database is not ready")
    source_compose = json.loads((INCOMING / "source-compose.json").read_text())
    config, plan = build_staging_config(source_compose)
    nginx_manifest = json.loads((INCOMING / "nginx-image-manifest.json").read_text())
    actual_nginx_id = run("docker", "image", "inspect", NGINX_IMAGE, "--format", "{{.Id}}")
    if nginx_manifest.get("tag") != NGINX_IMAGE or nginx_manifest.get("image_id") != actual_nginx_id:
        raise RuntimeError("nginx image ID differs from transferred evidence")
    job = api(
        "app.create",
        {
            "app_name": STAGING_APP,
            "custom_app": True,
            "custom_compose_config": config,
        },
    )
    write_private(WORK_ROOT / "target-staging-create-job.json", {"job": job, **plan})
    print(json.dumps({"app_create_job": job, **plan}), flush=True)


def url_json(url: str, opener: urllib.request.OpenerDirector | None = None) -> object:
    client = opener or urllib.request.build_opener()
    with client.open(url, timeout=10) as response:
        return json.load(response)


def target_verify() -> None:
    instance = api("app.get_instance", STAGING_APP)
    if not isinstance(instance, dict) or instance.get("state") != "RUNNING":
        raise RuntimeError("target staging app is not RUNNING")
    container_ids = run(
        "docker", "ps", "-q", "--filter",
        f"label=com.docker.compose.project=ix-{STAGING_APP}",
    ).split()
    if len(container_ids) != 3:
        raise RuntimeError(f"expected hub, backup and proxy containers, found {len(container_ids)}")
    inspections = json.loads(run("docker", "inspect", *container_ids))
    by_service = {
        item["Config"]["Labels"]["com.docker.compose.service"]: item
        for item in inspections
    }
    if set(by_service) != {"hub", "backup", "proxy"}:
        raise RuntimeError(f"unexpected staging services: {sorted(by_service)}")
    inspect = by_service["hub"]
    host_config = inspect["HostConfig"]
    if host_config.get("NetworkMode") == "host" or host_config.get("Privileged"):
        raise RuntimeError("staging container isolation check failed")
    mounts = inspect.get("Mounts", [])
    if [(m.get("Source"), m.get("Destination")) for m in mounts] != [
        (posix(STAGING_DATA), "/data")
    ]:
        raise RuntimeError("staging container has unexpected mounts")
    env = dict(item.split("=", 1) for item in inspect["Config"].get("Env", []) if "=" in item)
    if env.get("STREAM_HUB_MDNS") != "0":
        raise RuntimeError("Hub mDNS is not disabled")
    if inspect["Image"] != IMAGE_ID:
        raise RuntimeError("running image ID mismatch")
    if by_service["backup"]["HostConfig"].get("NetworkMode") != "none":
        raise RuntimeError("backup worker network is not disabled")
    if by_service["backup"]["Image"] != IMAGE_ID:
        raise RuntimeError("backup image ID mismatch")
    proxy_ports = by_service["proxy"]["HostConfig"].get("PortBindings", {})
    expected_binding = [{"HostIp": STAGING_ADDRESS, "HostPort": str(STAGING_PORT)}]
    if proxy_ports.get(f"{CONTAINER_PORT}/tcp") != expected_binding:
        raise RuntimeError("proxy LAN bind mismatch")
    if by_service["proxy"]["Image"] != run("docker", "image", "inspect", NGINX_IMAGE, "--format", "{{.Id}}"):
        raise RuntimeError("proxy image ID mismatch")

    base = f"http://{STAGING_ADDRESS}:{STAGING_PORT}"
    for attempt in range(30):
        try:
            if url_json(base + "/healthz") == {"ok": True}:
                break
        except OSError:
            if attempt == 29:
                raise
            time.sleep(1)
    with urllib.request.urlopen(base + "/ui/", timeout=10) as response:
        if (
            response.status != 200
            or response.headers.get("X-Stream-Hub-Mode") != "staging-read-only"
            or b"<html" not in response.read().lower()
        ):
            raise RuntimeError("target UI verification failed")
    blocked_request = urllib.request.Request(
        base + "/api/v1/devices/heartbeat",
        data=b"{}",
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(blocked_request, timeout=10)
        raise RuntimeError("device heartbeat unexpectedly reached the Hub")
    except urllib.error.HTTPError as error:
        if error.code != 403:
            raise
    blocked_admin_request = urllib.request.Request(
        base + "/api/v1/admin/credentials",
        method="PUT",
        data=b"{}",
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(blocked_admin_request, timeout=10)
        raise RuntimeError("administrator mutation unexpectedly reached the Hub")
    except urllib.error.HTTPError as error:
        if error.code != 403:
            raise

    username = os.environ.get("STREAM_HUB_VERIFY_USERNAME")
    password = os.environ.get("STREAM_HUB_VERIFY_PASSWORD")
    authenticated = False
    api_devices = None
    if bool(username) != bool(password):
        raise RuntimeError("set both STREAM_HUB_VERIFY_USERNAME and STREAM_HUB_VERIFY_PASSWORD")
    if username and password:
        cookies = http.cookiejar.CookieJar()
        client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
        request = urllib.request.Request(
            base + "/api/v1/session",
            data=json.dumps({"username": username, "password": password}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with client.open(request, timeout=10) as response:
                authenticated = response.status == 200
        except urllib.error.HTTPError as error:
            if error.code != 401:
                raise
        if authenticated:
            devices = url_json(base + "/api/v1/devices", client)
            if not isinstance(devices, list):
                raise RuntimeError("unexpected devices API response")
            api_devices = len(devices)

    database = sqlite_summary(STAGING_DATA / "hub.sqlite3")
    expected = json.loads((INCOMING / "online-snapshot-manifest.json").read_text())[
        "database_summary"
    ]
    if database.get("devices") != expected.get("devices"):
        raise RuntimeError("target device count drifted from imported snapshot")
    if api_devices is not None and api_devices != expected.get("devices"):
        raise RuntimeError("authenticated API device count mismatch")
    result = {
        "app": STAGING_APP,
        "state": "RUNNING",
        "health": True,
        "ui": True,
        "authenticated_api": authenticated,
        "auth_pending": not authenticated,
        "api_devices": api_devices,
        "database": database,
        "image_id": IMAGE_ID,
        "services": ["hub", "backup", "proxy"],
        "mdns_disabled": True,
        "device_heartbeat_blocked": True,
        "admin_mutations_blocked": True,
        "backup_network_disabled": True,
        "source_app_unchanged": True,
        "production_cutover": False,
    }
    write_private(WORK_ROOT / "target-staging-verify.json", result)
    print(json.dumps(result), flush=True)


def self_test() -> None:
    sample = {
        "name": "source-project-name",
        "services": {
            "hub": {
                "image": "stream-hub:0.1.0",
                "environment": {"STREAM_HUB_MDNS": "1", "SECRET": "not-printed"},
                "volumes": ["/mnt/SENG/stream-hub/data:/data"],
                "ports": ["8788:8788"],
                "depends_on": ["backup"],
            },
            "backup": {
                "image": "stream-hub:0.1.0",
                "volumes": [
                    "/mnt/SENG/stream-hub/data:/data:ro",
                    "/mnt/SENG/stream-hub/backups:/backups",
                ],
            },
            "mdns": {"image": "stream-hub:0.1.0", "network_mode": "host"},
        },
    }
    config, plan = build_staging_config(sample)
    assert list(config["services"]) == ["hub", "backup", "proxy"]
    assert config["services"]["hub"]["environment"]["STREAM_HUB_MDNS"] == "0"
    assert config["services"]["hub"]["volumes"] == [f"{posix(STAGING_DATA)}:/data"]
    assert "ports" not in config["services"]["hub"]
    assert config["services"]["proxy"]["ports"] == [
        f"{STAGING_ADDRESS}:{STAGING_PORT}:{CONTAINER_PORT}"
    ]
    assert config["services"]["backup"]["network_mode"] == "none"
    assert "name" not in config and plan["omitted_services"] == ["mdns"]
    assert config["networks"] == {
        "staging_internal": {"internal": True},
        "staging_ingress": {},
    }
    print("SELF_TEST_OK", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "phase",
        choices=("source-snapshot", "target-import", "target-create", "target-verify", "self-test"),
    )
    args = parser.parse_args()
    os.umask(0o077)
    if args.phase != "self-test" and os.geteuid() != 0:
        raise SystemExit("Run NAS phases as root")
    {
        "source-snapshot": source_snapshot,
        "target-import": target_import,
        "target-create": target_create,
        "target-verify": target_verify,
        "self-test": self_test,
    }[args.phase]()


if __name__ == "__main__":
    main()
