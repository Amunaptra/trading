"""Scoped, manually phased Stream Hub migration. Run as root on named NAS only.

Never prints credentials or changes another app. Source remains rollback owner
until a separate stop/final-copy/start cutover. No automatic cutover here.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import urllib.request

STAMP = "20260909-stream-hub"
STAGE = Path("/var/tmp") / STAMP
OLD = Path("/mnt/SENG/stream-hub")
NEW = Path("/mnt/SlotEng/Project/stream-hub")
IMAGE = "sha256:8aef27c32250bb8f680f28cee3d56f97f6cdd22f78e6727eda1b074ca8f31c67"


def run(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=1800)
    if result.returncode:
        # argv may contain secrets; deliberately omit it from exceptions.
        raise RuntimeError(f"{args[0]} failed: {result.stderr[:1500]}")
    return result.stdout.strip()


def api(method, *args):
    return json.loads(run("midclt", "call", method, *map(json.dumps, args)))


def save(name, data):
    path = STAGE / name
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2)
    path.chmod(0o600)


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def config_backup(label):
    target = STAGE / f"{label}-truenas-config.tar"
    if target.exists():
        raise RuntimeError("Existing backup retained; inspect before retry")
    job, url = api("core.download", "config.save", [{"secretseed": True, "pool_keys": True}], target.name)
    with urllib.request.urlopen("http://127.0.0.1" + url, timeout=60) as response, target.open("xb") as output:
        shutil.copyfileobj(response, output)
    target.chmod(0o600)
    assert target.stat().st_size > 1000
    print(json.dumps({"config_backup": str(target), "sha256": sha(target), "job": job}), flush=True)


def db_summary(path):
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchall()
        assert integrity == [("ok",)], integrity
        tables = [r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        counts = {t: connection.execute('SELECT COUNT(*) FROM "' + t.replace('"', '""') + '"').fetchone()[0] for t in tables}
    return {"integrity": "ok", "rows": counts}


def manifest(root):
    return {str(p.relative_to(root)): {"size": p.stat().st_size, "sha256": sha(p)} for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink() and p.relative_to(root).parts[0] not in {"images", ".migration"}}


def source_prepare():
    assert OLD.is_dir() and not NEW.exists()
    assert api("app.get_instance", "stream-hub")["state"] == "RUNNING"
    config_backup("source")
    config = api("app.config", "stream-hub")
    assert set(config["services"]) == {"hub", "backup", "mdns"}
    save("source-compose.json", config)
    save("source-containers-before.json", json.loads(run("docker", "inspect", *run("docker", "ps", "-q").split())))
    save("source-db-before.json", db_summary(OLD / "data/hub.sqlite3"))
    assert run("docker", "image", "inspect", "stream-hub:0.1.0", "--format", "{{.Id}}") == IMAGE
    archive = STAGE / "stream-hub-image.tar"
    assert not archive.exists()
    run("nice", "-n", "10", "docker", "save", "-o", str(archive), "stream-hub:0.1.0")
    save("image-manifest.json", {"image_id": IMAGE, "sha256": sha(archive), "size": archive.stat().st_size})
    # Scoped staging read access for direct old-NAS -> new-NAS SCP.
    for p in STAGE.iterdir():
        p.chmod(0o600)
        os.chown(p, 950, 950)
    os.chown(STAGE, 950, 950)
    print("SOURCE_PREPARED; source app remains running", flush=True)


def target_prepare():
    assert Path("/mnt/SlotEng/Project").is_dir() and not OLD.exists()
    assert not api("app.query") and api("docker.config")["pool"] is None
    config_backup("target")
    save("target-docker-before.json", api("docker.config"))
    save("target-project-acl-before.json", api("filesystem.getacl", "/mnt/SlotEng/Project"))
    api("pool.snapshot.create", {"dataset": "SlotEng/Project", "name": "pre-stream-hub-20260909"})
    assert not NEW.exists()
    api("pool.dataset.create", {"name": "SlotEng/Project/stream-hub", "type": "FILESYSTEM", "share_type": "GENERIC", "acltype": "POSIX", "aclmode": "DISCARD", "compression": "LZ4", "atime": "OFF"})
    # Parent Project ACL is unchanged. Docker binds data/backups as root; the
    # service then uses its original 568:568 inside those direct bind mounts.
    NEW.chmod(0o755)
    job = api("docker.update", {"pool": "SlotEng"})
    save("target-apps-job.json", {"job": job})
    inbox = STAGE / "incoming"
    inbox.mkdir(mode=0o700)
    os.chown(inbox, 3001, 3001)
    os.chown(STAGE, 3001, 3001)
    print(json.dumps({"target_prepared": str(NEW), "apps_setup_job": job}), flush=True)


def source_final():
    assert OLD.is_dir() and api("app.get_instance", "stream-hub")["state"] == "STOPPED"
    assert not run("docker", "ps", "-q", "--filter", "label=com.docker.compose.project=ix-stream-hub")
    summary = db_summary(OLD / "data/hub.sqlite3")
    save("source-db-final.json", summary)
    api("pool.snapshot.create", {"dataset": "SENG/stream-hub", "name": "migration-final-20260909"})
    save("data-manifest.json", manifest(OLD))
    archive = STAGE / "stream-hub-data-final.tar"
    assert not archive.exists()
    run("tar", "--numeric-owner", "-cpf", str(archive), "-C", str(OLD), ".")
    for name in ["source-db-final.json", "data-manifest.json", archive.name]:
        p = STAGE / name
        p.chmod(0o600)
        os.chown(p, 950, 950)
    print(json.dumps({"source_stopped_copy": summary, "archive_sha256": sha(archive)}), flush=True)


def target_load_image():
    inbox = STAGE / "incoming"
    info = json.loads((inbox / "image-manifest.json").read_text())
    assert info["image_id"] == IMAGE and sha(inbox / "stream-hub-image.tar") == info["sha256"]
    print(run("docker", "load", "-i", str(inbox / "stream-hub-image.tar")), flush=True)
    assert run("docker", "image", "inspect", "stream-hub:0.1.0", "--format", "{{.Id}}") == IMAGE
    print("TARGET_IMAGE_HASH_VERIFIED", flush=True)


def target_install():
    assert NEW.is_dir() and all(p.name in {"images", ".migration"} for p in NEW.iterdir()) and not api("app.query")
    inbox = STAGE / "incoming"
    run("tar", "--numeric-owner", "--same-owner", "-xpf", str(inbox / "stream-hub-data-final.tar"), "-C", str(NEW))
    assert manifest(NEW) == json.loads((inbox / "data-manifest.json").read_text())
    assert db_summary(NEW / "data/hub.sqlite3") == json.loads((inbox / "source-db-final.json").read_text())
    config = json.loads((inbox / "source-compose.json").read_text())
    changed = []
    for service, spec in config["services"].items():
        for index, volume in enumerate(spec.get("volumes", [])):
            if volume.startswith(str(OLD) + "/"):
                spec["volumes"][index] = str(NEW) + volume[len(str(OLD)):]
                changed.append([service, volume, spec["volumes"][index]])
    assert len(changed) == 3
    assert str(OLD) not in json.dumps(config)
    save("target-compose.json", config)
    # Keep the deployment copy aligned with the middleware's current config.
    shutil.copy2(NEW / "deployment/compose.yml", NEW / "deployment/compose.pre-migration-20260909.yml")
    import yaml
    (NEW / "deployment/compose.yml").write_text(yaml.safe_dump(config, sort_keys=False))
    (NEW / "deployment/compose.yml").chmod(0o600)
    api("pool.snapshot.create", {"dataset": "SlotEng/Project/stream-hub", "name": "import-verified-20260909"})
    job = api("app.create", {"app_name": "stream-hub", "custom_app": True, "custom_compose_config": config})
    save("target-create-job.json", {"job": job, "changed_mounts": changed})
    print(json.dumps({"data_hashes_verified": True, "db_integrity": "ok", "app_create_job": job, "changed_mounts": changed}), flush=True)


if __name__ == "__main__":
    assert os.geteuid() == 0, "Run as root"
    os.umask(0o077)
    STAGE.mkdir(mode=0o700, exist_ok=True)
    phase = sys.argv[1]
    {"source-prepare": source_prepare, "target-prepare": target_prepare,
     "source-final": source_final, "target-load-image": target_load_image,
     "target-install": target_install}[phase]()
