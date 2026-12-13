"""Guard the disposable launch boundary before releasing test account credentials."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("exploration_local", ROOT / "verification/market-monitor/dev-local.py")
local = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(local)


@pytest.mark.parametrize("dev,flag,enabled", [(True, "1", True), (False, "1", False),
                                              (True, "0", False), (True, "", False)])
def test_explicit_launch(dev, flag, enabled):
    assert local.auto_entry(dev, {"QOPENBB_DEV_AUTO_LOGIN": flag}) is enabled


@pytest.mark.parametrize("key", ["HTTP_FORWARDED", "HTTP_X_FORWARDED_FOR", "SSH_CONNECTION", "REQUEST_METHOD"])
def test_forwarded_launch(key):
    with pytest.raises(ValueError):
        local.auto_entry(True, {"QOPENBB_DEV_AUTO_LOGIN": "1", key: "external"})


def test_provider_config_is_private_and_allowlisted(tmp_path):
    file = tmp_path / "env"
    file.write_text("FMP_API_KEY=one\nFRED_API_KEY='two'\nCOMPOSE_PROJECT_NAME=shared\n")
    file.chmod(0o600)
    assert local.provider_settings(file) == {"FMP_API_KEY": "one", "FRED_API_KEY": "two"}
    file.chmod(0o644)
    with pytest.raises(ValueError):
        local.provider_settings(file)


def workspace(root):
    project = root.name
    network = project + "_default"
    port = {"3000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "49152"}]}
    refs = ["sha256:" + char * 64 for char in "abc"]
    env = local.local_env(root, 49152, refs)
    mounts = local.mount_specs(root)["workspace"]
    record = {
        "Config": {"Image": refs[0], "Labels": {local.PROJECT_LABEL: project,
                   local.PROJECT_LABEL + ".working_dir": str(root), "com.docker.compose.service": "workspace"},
                   "Env": ["PUBLIC_URL=" + env["PUBLIC_URL"]]},
        "State": {"Running": True}, "Image": refs[0],
        "HostConfig": {"NetworkMode": network, "PortBindings": port},
        "NetworkSettings": {"Networks": {network: {}}, "Ports": port},
        "Mounts": [{"Type": "bind", "Destination": dest, "Source": str(path), "RW": rw}
                   for dest, (path, rw) in mounts.items()],
    }
    return env, record, refs[0], mounts


@pytest.mark.parametrize("change", ["public", "extra-port", "wrong-origin", "mount-mode", "mount-source",
                                    "volume", "project", "service", "cwd", "network", "image"])
def test_container_guard_checks_each_launch_input(tmp_path, change):
    env, record, ref, mounts = workspace(tmp_path)
    local.inspect_service(tmp_path, env, "workspace", record, ref, mounts)
    mutations = {
        "public": (record["HostConfig"]["PortBindings"]["3000/tcp"][0], "HostIp", "0.0.0.0"),
        "extra-port": (record["NetworkSettings"]["Ports"], "456/tcp", [{"HostIp": "127.0.0.1", "HostPort": "1"}]),
        "wrong-origin": (record["Config"], "Env", ["PUBLIC_URL=http://127.0.0.1:23003"]),
        "mount-mode": (record["Mounts"][0], "RW", False),
        "mount-source": (record["Mounts"][0], "Source", "/tmp/shared"),
        "volume": (record["Mounts"][0], "Type", "volume"),
        "project": (record["Config"]["Labels"], local.PROJECT_LABEL, "shared"),
        "service": (record["Config"]["Labels"], "com.docker.compose.service", "data-api"),
        "cwd": (record["Config"]["Labels"], local.PROJECT_LABEL + ".working_dir", "/other"),
        "network": (record["HostConfig"], "NetworkMode", "host"),
        "image": (record, "Image", "unexpected"),
    }
    target, key, value = mutations[change]
    target[key] = value
    with pytest.raises(ValueError):
        local.inspect_service(tmp_path, env, "workspace", record, ref, mounts)


@pytest.mark.parametrize("origin", ["http://localhost:49152", "http://127.0.0.1:49152/?dev=1", "https://example.test"])
def test_origin_must_match_exactly(origin):
    with pytest.raises(ValueError):
        local.check_origin({"PUBLIC_URL": origin, "WORKSPACE_HOST_PORT": "49152"})


def test_local_login_refuses_redirect(monkeypatch):
    from types import SimpleNamespace

    response = SimpleNamespace(status=302, getheader=lambda key: "https://example.test")
    conn = SimpleNamespace(request=lambda *args: None, getresponse=lambda: response, close=lambda: None)
    monkeypatch.setattr(local.http.client, "HTTPConnection", lambda *args, **kwargs: conn)
    with pytest.raises(ValueError, match="redirect"):
        local.check_origin({"PUBLIC_URL": "http://127.0.0.1:49152", "WORKSPACE_HOST_PORT": "49152"})


def test_reused_project_never_starts_or_hands_over_credentials(tmp_path, monkeypatch):
    from types import SimpleNamespace

    refs = ["sha256:" + char * 64 for char in "abc"]
    envfile = tmp_path / "providers"
    envfile.write_text("FMP_API_KEY=a\nFRED_API_KEY=b\n")
    envfile.chmod(0o600)
    monkeypatch.setattr(local, "TMP", tmp_path)
    monkeypatch.setattr(local, "resources", lambda *args: ["preexisting-volume"] if args[-1] == "volume" else [])
    args = SimpleNamespace(dev=True, headless=True, env_file=envfile,
                           workspace_image=refs[0], data_image=refs[1], modeling_image=refs[2])
    with pytest.raises(ValueError, match="already exists"):
        local.start(args, lambda *_: pytest.fail("unexpected browser"))
    assert list(tmp_path.iterdir()) == [envfile]


def test_release_compose_and_startup_ignore_launcher_flag():
    files = [ROOT / "compose.yaml", *list((ROOT / "deploy").rglob("*.yaml")),
             *list((ROOT / "deploy").rglob("*.py")), *list((ROOT / "deploy").rglob("*.sh"))]
    for path in files:
        assert "QOPENBB_DEV_AUTO_LOGIN" not in path.read_text()


def test_desktop_ssh_agent_is_not_a_forwarded_request():
    assert local.auto_entry(True, {"QOPENBB_DEV_AUTO_LOGIN": "1", "SSH_AUTH_SOCK": "/tmp/agent",
                                   "SSH_ASKPASS": "askpass", "SSH_ASKPASS_REQUIRE": "prefer"})


def test_cleanup_rejects_substituted_data_parent(tmp_path):
    (tmp_path / "data").symlink_to(tmp_path.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="data directory"):
        local.manage_data(tmp_path, {}, cleanup=True)


def test_handoff_secrets_only_enter_stdin(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(local, "__file__", str(tmp_path / "dev-local.py"))
    (tmp_path / "dev-login.mjs").touch()
    monkeypatch.setattr(local.shutil, "which", lambda _: "/usr/bin/node")
    monkeypatch.setenv("FMP_API_KEY", "provider-value")
    monkeypatch.setenv("OPENBB_ADMIN_PASSWORD", "inherited-password")
    calls = []

    def capture(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(local.subprocess, "run", capture)
    record = {"origin": "http://127.0.0.1:49152", "email": "analyst@example.com",
              "password": "generated-password", "headless": True}
    local.browser_login(record)
    (argv, options), = calls
    assert local.json.loads(options.pop("input")) == record
    for private in ["provider-value", "inherited-password", "generated-password", "analyst@example.com"]:
        assert private not in repr((argv, options))
    assert options["stdout"] == options["stderr"] == local.subprocess.DEVNULL
