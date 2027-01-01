"""Validate a fresh Compose container on an isolated standard GitHub runner."""
import json
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.browser_smoke import get_json, smoke, wait_health


def command(*args, output=False):
    result = subprocess.run(args, cwd=ROOT, check=True, timeout=100,
                            capture_output=output, text=True)
    return result.stdout.strip() if output else None


def inspect():
    cid = command("docker", "compose", "ps", "-q", "backlog", output=True)
    assert cid, "missing Compose container"
    return json.loads(command("docker", "inspect", cid, output=True))[0]


def wait_container_healthy():
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        meta = inspect()
        if meta["State"].get("Health", {}).get("Status") == "healthy":
            return meta
        time.sleep(1)
    raise RuntimeError("Docker healthcheck did not become healthy")


def validate_container(port):
    meta = wait_container_healthy()
    assert meta["Config"]["User"] == "10001:10001"
    host = meta["HostConfig"]
    assert host["ReadonlyRootfs"] is True
    assert set(host.get("CapDrop") or ()) == {"ALL"}
    assert "no-new-privileges:true" in (host.get("SecurityOpt") or ())
    bindings = host["PortBindings"]["8097/tcp"]
    assert bindings == [{"HostIp": "127.0.0.1", "HostPort": str(port)}], bindings
    volumes = [m for m in meta["Mounts"] if m["Destination"] == "/data"]
    assert len(volumes) == 1 and volumes[0]["Type"] == "volume" and volumes[0]["RW"]
    env = dict(item.split("=", 1) for item in meta["Config"]["Env"] if "=" in item)
    assert env.get("FGC_URL", "") == ""
    assert env["BACKLOG_BIND"] == "0.0.0.0"
    assert command("docker", "compose", "exec", "-T", "backlog", "id", "-u", output=True) == "10001"
    command("docker", "compose", "exec", "-T", "backlog", "sh", "-ec",
            "test -w /data && test ! -w /app && test ! -e /data/state.json")
    return volumes[0]["Name"]


def main():
    project = os.environ.get("COMPOSE_PROJECT_NAME", "")
    if os.environ.get("GITHUB_ACTIONS") != "true" or not re.fullmatch(r"backlog-buster-ci-[0-9]+-[0-9]+", project):
        raise RuntimeError("This destructive test-volume cleanup workflow is restricted to its unique GitHub Actions project.")
    port = int(os.environ["BACKLOG_HOST_PORT"])
    assert port == 18097
    url = f"http://127.0.0.1:{port}"
    wait_health(url)
    volume = validate_container(port)

    def recreate():
        before = inspect()["Id"]
        before_state = get_json(url, "/api/state")
        command("docker", "compose", "up", "-d", "--force-recreate", "--no-build")
        wait_health(url)
        meta = wait_container_healthy()
        assert meta["Id"] != before, "container did not recreate"
        current = [m for m in meta["Mounts"] if m["Destination"] == "/data"]
        assert len(current) == 1 and current[0]["Name"] == volume
        assert get_json(url, "/api/state") == before_state

    smoke(url, restart=recreate)
    print("Compose integration passed: loopback publish, nonroot/read-only, health, FGC disabled, named volume and actual container recreation.")


if __name__ == "__main__":
    main()
