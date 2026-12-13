"""Guard loopback development mode and authenticated release startup."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("exploration_local", ROOT / "verification/market-monitor/dev-local.py")
local = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(local)


@pytest.mark.parametrize("dev,flag,enabled", [(True, "1", True), (False, "1", False),
                                              (True, "0", True), (True, "", True)])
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
    monkeypatch.setattr(local.os, "environ", {"QOPENBB_DEV_AUTO_LOGIN": "1"})
    monkeypatch.setattr(local, "resources", lambda *args: ["preexisting-volume"] if args[-1] == "volume" else [])
    args = SimpleNamespace(dev=True, headless=True, env_file=envfile,
                           workspace_image=refs[0], data_image=refs[1], modeling_image=refs[2])
    with pytest.raises(ValueError, match="already exists"):
        local.start(args)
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


def launch_args(tmp_path, dev):
    from types import SimpleNamespace

    providers = tmp_path / "providers"
    providers.write_text("FMP_API_KEY=fixture-fmp\nFRED_API_KEY=fixture-fred\n")
    providers.chmod(0o600)
    refs = ["sha256:" + char * 64 for char in "abc"]
    return SimpleNamespace(dev=dev, headless=True, env_file=providers,
                           workspace_image=refs[0], data_image=refs[1], modeling_image=refs[2])


@pytest.mark.parametrize("dev,flag", [(True, None), (True, "0"), (False, "1")])
def test_development_entry_and_ordinary_login(tmp_path, monkeypatch, capsys, dev, flag):
    if flag is None:
        monkeypatch.delenv("QOPENBB_DEV_AUTO_LOGIN", raising=False)
    else:
        monkeypatch.setenv("QOPENBB_DEV_AUTO_LOGIN", flag)
    monkeypatch.setattr(local, "TMP", tmp_path)
    monkeypatch.setattr(local, "resources", lambda *_: [])
    monkeypatch.setattr(local, "docker", lambda *args: args[-1])
    monkeypatch.setattr(local.secrets, "token_urlsafe", lambda _: "fixture-password")
    monkeypatch.setattr(local.secrets, "token_hex", lambda _: "fixture-signing-secret")
    monkeypatch.setattr(local, "prepare", lambda *_: None)
    monkeypatch.setattr(local, "manage_data", lambda *_: None)
    monkeypatch.setattr(local, "provision", lambda *_: None)
    monkeypatch.setattr(local, "audit", lambda *_: {"workspace": "workspace", "data-api": "data-api"})
    starts = []
    origin_checks = []
    monkeypatch.setattr(local, "up", lambda _, env: starts.append(env.copy()))
    monkeypatch.setattr(local, "check_origin", lambda env: origin_checks.append(env["PUBLIC_URL"]))

    mounted = []
    monkeypatch.setattr(local, "prepare_development", mounted.append)
    root = local.start(launch_args(tmp_path, dev))
    assert mounted == ([root] if dev else [])
    assert all(env.get("QOPENBB_DEV_MODE") == ("1" if dev else None) for env in starts)

    initial, provisioned = starts
    origin = provisioned["PUBLIC_URL"]
    assert origin_checks == [origin, origin]
    assert initial["PUBLIC_URL"] == origin
    assert "QOPENBB_DEV_AUTO_LOGIN" not in initial.keys() | provisioned.keys()
    assert (root / "owner.json").is_file()
    assert capsys.readouterr().out.splitlines() == [
        f"Stop with dev-local.py stop {root}", f"Workspace {origin}/" + ("" if dev else "login"),
    ]


def test_forwarded_auto_entry_rejected_before_provider_or_docker_access(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("QOPENBB_DEV_AUTO_LOGIN", "1")
    monkeypatch.setenv("HTTP_FORWARDED", "for=192.0.2.3")
    monkeypatch.setattr(local, "TMP", tmp_path)
    monkeypatch.setattr(local, "provider_settings", lambda _: pytest.fail("unexpected credential read"))
    monkeypatch.setattr(local, "docker", lambda *_: pytest.fail("unexpected Docker access"))
    args = SimpleNamespace(dev=True, env_file=tmp_path / "providers")

    with pytest.raises(ValueError, match="Forwarded launches"):
        local.start(args)

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("reused_container", [False, True])
def test_stop_scopes_docker_commands_and_filesystem_removal(tmp_path, monkeypatch, reused_container):
    root = tmp_path / "qopenbb-explore-1234_ab_"
    root.mkdir(mode=0o700)
    (root / "data").mkdir()
    sibling = tmp_path / "ordinary"
    sibling.mkdir()
    marker = sibling / "preserve"
    marker.write_text("ordinary installation")
    refs = ["sha256:" + char * 64 for char in "abc"]
    (root / "owner.json").write_text(local.json.dumps({"project": root.name, "port": 49152, "images": refs}))
    volume = root.name + "_model-runs"
    project_filter = ("--filter", f"label={local.PROJECT_LABEL}={root.name}")
    monkeypatch.setattr(local, "TMP", tmp_path)
    calls = []

    def docker(env, *args):
        calls.append(args)
        if args == ("ps", "-aq", *project_filter):
            return "container-id"
        if args == ("inspect", "--format", "{{json .Config.Labels}}", "container-id"):
            working_dir = sibling if reused_container else root
            return local.json.dumps({local.PROJECT_LABEL + ".working_dir": str(working_dir)})
        if args == ("volume", "ls", "-q", *project_filter):
            return f"{volume}\n{root.name}_unrecognized"
        if args == ("volume", "inspect", "--format", "{{json .Labels}}", volume):
            return local.json.dumps({"com.docker.compose.volume": "model-runs"})
        return ""

    monkeypatch.setattr(local, "docker", docker)
    inspection = [("ps", "-aq", *project_filter),
                  ("inspect", "--format", "{{json .Config.Labels}}", "container-id")]
    if reused_container:
        with pytest.raises(ValueError, match="Refuse to stop a reused project"):
            local.stop(root)
        assert calls == inspection
        assert (root / "owner.json").is_file()
    else:
        local.stop(root)
        assert calls[:2] == inspection
        assert calls[2][:8] == ("compose", "--project-directory", str(root), "-p", root.name,
                                "--env-file", "/dev/null", "-f")
        assert calls[2][-1] == "down"
        assert calls[3:6] == [("volume", "ls", "-q", *project_filter),
                              ("volume", "inspect", "--format", "{{json .Labels}}", volume),
                              ("volume", "rm", volume)]
        assert len(calls) == 7
        assert calls[6][:10] == ("run", "--rm", "--pull", "never", "--network", "none", "--user", "0:0",
                                 "--mount", f"type=bind,src={root}/data,dst=/owned")
        assert not root.exists()
    assert marker.read_text() == "ordinary installation"


def test_dev_entry_is_application_native_and_port_independent():
    assert local.auto_entry(True, {})
    assert not local.auto_entry(False, {"QOPENBB_DEV_MODE": "1"})
    assert not hasattr(local, "browser_login")


@pytest.mark.parametrize("mode,bind,host,expected", [
    ("1", "127.0.0.1", "127.0.0.1:23003", True),
    ("1", "127.0.0.1", "localhost:48735", True),
    ("1", "0.0.0.0", "127.0.0.1:48735", False),
    ("1", "127.0.0.1", "localhost.example.org", False),
    ("0", "127.0.0.1", "localhost", False),
    ("true", "127.0.0.1", "localhost", False),
    (None, "127.0.0.1", "localhost", False),
])
def test_workspace_entrypoint_mode(tmp_path, mode, bind, host, expected):
    import subprocess

    entrypoint = (ROOT / "vendor/workspace/lite/entrypoint.sh").read_text()
    gate = entrypoint[entrypoint.index("unset QOPENBB_LOCAL_WORKSPACE"):entrypoint.index("envsubst ")]
    gate = gate.replace("/usr/share/nginx/html/config.js", "config.js")
    env = {"PUBLIC_URL": "http://" + host, "WORKSPACE_BIND_IP": bind, "QOPENBB_LOCAL_WORKSPACE": "1"}
    if mode is not None:
        env["QOPENBB_DEV_MODE"] = mode
    result = subprocess.run(["bash", "-eu", "-c", gate + 'echo "${QOPENBB_LOCAL_WORKSPACE:-0}"'],
                            env=env, cwd=tmp_path, check=True, capture_output=True, text=True)
    assert result.stdout.strip() == str(int(expected))
    assert (tmp_path / "config.js").exists() is expected
