"""Start or explicitly stop an owned Full Workspace on a private loopback port."""

import argparse
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FILES = ("compose.yaml", "deploy/setup/compose.full.yaml", "verification/issuer-evidence/compose.review.yaml")
SERVICES = ("workspace", "data-api", "modeling")
IMAGE_KEYS = ("WORKSPACE_IMAGE", "DATA_API_IMAGE", "MODELING_IMAGE")
PROVIDERS = ("FMP_API_KEY", "FRED_API_KEY")
APPS = {"Annual Review", "Company Research", "Events and Documents", "FRED", "Market Monitor",
        "QOpenBB Historical Chart Gallery - January 2025", "QOpenBB starter"}
PROJECT_LABEL = "com.docker.compose.project"
TMP = Path("/tmp")


class LaunchError(ValueError):
    """Redacted operational failures suitable for the developer console."""


def require(ok, message):
    if not ok:
        raise LaunchError(message)


def auto_entry(dev, env):
    if dev:
        forwarded = ("HTTP_", "REMOTE_", "X_FORWARDED_", "FORWARDED")
        require(not any(k.startswith(forwarded) and k != "HTTP_PROXY" for k in env)
                and not {"REQUEST_METHOD", "SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY"}.intersection(env), "Forwarded launches cannot request automatic entry")
    return dev


def provider_settings(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)) as src:
        info = os.fstat(src.fileno())
        require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o077 and info.st_uid == os.getuid(),
                "Provider file must be a private regular file owned by the developer")
        values = {}
        for line in src:
            key, _, value = line.strip().partition("=")
            if key in PROVIDERS:
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                require(key not in values and value and not any(c.isspace() for c in value),
                        "Invalid provider entry")
                values[key] = value
        require(set(values) == set(PROVIDERS), "Both provider keys are required")
        return values


def run(argv, env):
    result = subprocess.run(argv, check=False, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=240)
    require(result.returncode == 0, "Local Docker command failed")
    return result.stdout.decode().strip()


def docker(env, *args):
    return run(["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", *args], env)


def compose(root, env, *args):
    files = [arg for path in FILES for arg in ("-f", str(root / path))]
    if (root / "development.json").is_file():
        files.extend(["-f", str(root / "development.json")])
    return docker(env, "compose", "--project-directory", str(root), "-p", root.name,
                  "--env-file", "/dev/null", *files, *args)


def resources(root, env, kind):
    args = ("ps", "-aq") if kind == "container" else (kind, "ls", "-q")
    return docker(env, *args, "--filter", f"label={PROJECT_LABEL}={root.name}").splitlines()


def validate_refs(refs):
    require(len(refs) == 3 and all(re.fullmatch(r"sha256:[0-9a-f]{64}", ref) for ref in refs),
            "Require three full approved local image IDs")


def local_env(root, port, refs):
    validate_refs(refs)
    return {
        "PATH": "/usr/bin:/bin", "HOME": str(root), "DOCKER_CONFIG": str(root / ".docker"),
        **dict(zip(IMAGE_KEYS, refs)), "WORKSPACE_BIND_IP": "127.0.0.1",
        "WORKSPACE_HOST_PORT": str(port), "PUBLIC_URL": f"http://127.0.0.1:{port}",
        "OPENBB_ADMIN_EMAIL": "analyst@example.com", "OPENBB_ADMIN_PASSWORD": secrets.token_urlsafe(32),
        "QFM_IDENTITY_CURRENT_KID": "exploration", "QFM_IDENTITY_CURRENT_SECRET": secrets.token_hex(32),
        "QOPENBB_MODELING_STORAGE": str(root / "data/modeling"), "QOPENBB_REVIEW_DIR": str(root / "review"),
        "QOPENBB_MONITOR_PROVIDERS": "fmp,fred", "QOPENBB_MONITOR_ENTITLEMENTS": "{}",
        "QOPENBB_MONITOR_REDISTRIBUTION": "{}",
    }


def development_mounts(root):
    return {
        "/usr/share/nginx/html": (root / "ui", True),
        "/entrypoint.sh": (root / "entrypoint.sh", False),
        "/etc/nginx/templates/default.conf.template": (root / "nginx.conf.template", False),
        "/usr/local/share/openbb/qopenbb-routes.conf.template": (root / "qopenbb-routes.conf.template", False),
        "/opt/code/main.py": (root / "main.py", False),
        "/opt/code/routers/development.py": (root / "development.py", False),
    }


def prepare_development(root):
    # The candidate supplies dependencies. Use this checkout for the UI and changed runtime files.
    fork = REPO / "vendor/workspace"
    frontend = fork / "terminalpro"
    vite = frontend / "node_modules/.bin/vite"
    require(vite.is_file(), "Install the Workspace frontend dependencies first")
    build_env = {"PATH": os.environ["PATH"], "HOME": str(root), "VITE_RELEASE_VERSION": "0.0.0-dev",
                 "VITE_TRADINGVIEW_ENABLED": "false", "NODE_OPTIONS": "--max-old-space-size=12288"}
    subprocess.run([str(vite), "build", "--mode", "runtime", "--outDir", str(root / "ui")],
                   cwd=frontend, env=build_env, timeout=300, check=True, stdout=subprocess.DEVNULL)
    for name in ("entrypoint.sh", "nginx.conf.template", "qopenbb-routes.conf.template"):
        shutil.copyfile(fork / "lite" / name, root / name)
    (root / "entrypoint.sh").chmod(0o755)
    backend = fork / "backend-api/backend"
    shutil.copyfile(backend / "main.py", root / "main.py")
    shutil.copyfile(backend / "routers/development.py", root / "development.py")
    volumes = [f"{src}:{dest}:" + ("rw" if writable else "ro")
               for dest, (src, writable) in development_mounts(root).items()]
    override = {"services": {"workspace": {"volumes": volumes}}}
    (root / "development.json").write_text(json.dumps(override))


def mount_specs(root):
    data = {"/review": (root / "review", False)}
    overlay = REPO / FILES[-1]
    for line in overlay.read_text().splitlines():
        if line.startswith("      - ./"):
            src, dst, mode = line.strip()[2:].split(":")
            require(mode == "ro" and ".." not in Path(src).parts, "Unexpected review bind")
            data[dst] = (root / src, False)
    return {"data-api": data, "workspace": {"/data": (root / "data/workspace", True),
            "/opt/qopenbb-setup": (root / "deploy/setup", False),
            **(development_mounts(root) if (root / "development.json").exists() else {})},
            "modeling": {"/data/modeling": (root / "data/modeling", True)}}


def prepare(root):
    for rel in (*FILES, "deploy/compose.modeling.yaml"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, root / rel)
    for src in (REPO / "deploy/setup").iterdir():
        if src.is_file():
            shutil.copyfile(src, root / "deploy/setup" / src.name)
    (root / "review").mkdir()
    (root / "data/workspace").mkdir(parents=True)
    for src, _ in mount_specs(root)["data-api"].values():
        if src != root / "review":
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / src.relative_to(root), src)
            src.chmod(0o644)
    for path in (root / "deploy/setup").iterdir():
        path.chmod(0o644)
    (root / "deploy/setup").chmod(0o755)
    (root / "review").chmod(0o755)


def manage_data(root, env, cleanup=False):
    require((root / "data").resolve() == root / "data", "Unexpected data directory")
    code = ("import shutil; shutil.rmtree('/owned/modeling',ignore_errors=True); "
            "shutil.rmtree('/owned/workspace',ignore_errors=True)" if cleanup else
            "import os; os.mkdir('/owned/modeling',0o700); os.chown('/owned/modeling',10001,10001)")
    docker(env, "run", "--rm", "--pull", "never", "--network", "none", "--user", "0:0",
           "--mount", f"type=bind,src={root}/data,dst=/owned", "--entrypoint", "python",
           env["DATA_API_IMAGE"], "-c", code)


def inspect_service(root, env, service, record, ref, expected_mounts):
    labels = record["Config"]["Labels"]
    require(labels[PROJECT_LABEL] == root.name and labels["com.docker.compose.service"] == service
            and labels[PROJECT_LABEL + ".working_dir"] == str(root), "Container ownership mismatch")
    require(record["State"]["Running"] and record["Image"] == record["Config"]["Image"] == ref,
            "Running image mismatch")
    network = root.name + "_default"
    require(record["HostConfig"]["NetworkMode"] == network and set(record["NetworkSettings"]["Networks"]) == {network},
            "Unexpected container network")
    mounts = {m["Destination"]: (Path(m["Source"]), m["RW"]) for m in record["Mounts"] if m["Type"] == "bind"}
    require(len(mounts) == len(record["Mounts"]) and mounts == expected_mounts and
            all(path.resolve() == path for path, _ in mounts.values()), "Unexpected container mounts")
    expected = {"3000/tcp": [{"HostIp": "127.0.0.1", "HostPort": env["WORKSPACE_HOST_PORT"]}]} if service == "workspace" else {}
    for ports in (record["HostConfig"]["PortBindings"], record["NetworkSettings"]["Ports"]):
        require({k: v for k, v in (ports or {}).items() if v} == expected, "Unexpected published ports")
    if service == "workspace":
        origins = [v for v in record["Config"]["Env"] if v.startswith("PUBLIC_URL=")]
        require(origins == ["PUBLIC_URL=" + env["PUBLIC_URL"]], "Unexpected Workspace origin")


def audit(root, env):
    ids = {service: compose(root, env, "ps", "-q", service) for service in SERVICES}
    require(len(set(ids.values())) == 3 and all(re.fullmatch("[0-9a-f]{64}", cid) for cid in ids.values()),
            "Expected one running container per service")
    owned = resources(root, env, "container")
    require(len(owned) == 3 and all(any(cid.startswith(short) for cid in ids.values()) for short in owned),
            "Unexpected project containers")
    network, = json.loads(docker(env, "network", "inspect", root.name + "_default"))
    require(network["Labels"].get(PROJECT_LABEL) == root.name and set(network["Containers"]) == set(ids.values()),
            "Unexpected network ownership or attached containers")
    specs = mount_specs(root)
    for service, key in zip(SERVICES, IMAGE_KEYS):
        record, = json.loads(docker(env, "inspect", ids[service]))
        inspect_service(root, env, service, record, env[key], specs[service])
    return ids


def check_origin(env):
    port = int(env["WORKSPACE_HOST_PORT"])
    require(0 < port < 65536 and env["PUBLIC_URL"] == f"http://127.0.0.1:{port}",
            "Expected exact disposable origin")
    for _ in range(60):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            require(not response.getheader("Location") and not 300 <= response.status < 400,
                    "Local login redirect refused")
            if response.status == 200:
                return
        except (ConnectionError, TimeoutError):
            pass
        finally:
            connection.close()
        time.sleep(1)
    raise LaunchError("Local login did not become ready")


def provision(root, env, ids):
    inputs = {"DATA_IMAGE": env["DATA_API_IMAGE"], "MODEL_IMAGE": env["MODELING_IMAGE"],
              "WORKSPACE_CONTAINER": ids["workspace"], "MODEL_CONTAINER": ids["modeling"]}
    args = [arg for k, v in inputs.items() for arg in ("-e", "QOPENBB_SETUP_" + k + "=" + v)]
    compose(root, env, "exec", "-T", *args, "workspace", "python", "/opt/qopenbb-setup/provision.py")
    receipt = json.loads(compose(root, env, "exec", "-T", "workspace", "cat", "/data/state/qopenbb-apps-seeded-v1.json"))
    require(APPS <= set(receipt["apps"]) and isinstance(receipt["owner"], str) and receipt["owner"],
            "Isolated account or required Apps missing")
    env["QOPENBB_MONITOR_ENTITLEMENTS"] = json.dumps({receipt["owner"]: ["fmp", "fred"]})


def up(root, env):
    compose(root, env, "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "180")


def start(args):
    enabled = auto_entry(args.dev, os.environ)
    providers = provider_settings(args.env_file)
    refs = (args.workspace_image, args.data_image, args.modeling_image)
    validate_refs(refs)
    root = Path(tempfile.mkdtemp(prefix="qopenbb-explore-", dir=TMP))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**local_env(root, port, refs), **providers}
    try:
        require(all(not resources(root, env, k) for k in ("container", "volume", "network")), "Project already exists")
        for ref in refs:
            require(docker(env, "image", "inspect", "--format", "{{.Id}}", ref) == ref, "Image not available locally")
        prepare(root)
        if enabled:
            env["QOPENBB_DEV_MODE"] = "1"
            prepare_development(root)
        manage_data(root, env)
        (root / "owner.json").write_text(json.dumps({"project": root.name, "port": port, "images": refs}))
    except BaseException:
        if not (root / "data/modeling").exists():
            shutil.rmtree(root)
        raise
    print(f"Stop with dev-local.py stop {root}", flush=True)
    up(root, env)
    ids = audit(root, env)
    check_origin(env)
    provision(root, env, ids)
    up(root, env)
    final = audit(root, env)
    require(final["workspace"] == ids["workspace"] and final["data-api"] == ids["data-api"],
            "Unexpected replacement during provisioning")
    check_origin(env)
    path = "/" if enabled else "/login"
    print(f"Workspace {env['PUBLIC_URL']}{path}", flush=True)
    return root


def stop(root):
    require(root.resolve() == root and root.parent == TMP and re.fullmatch(r"qopenbb-explore-[a-z0-9_]{8}", root.name)
            and root.stat().st_uid == os.getuid() and stat.S_IMODE(root.stat().st_mode) == 0o700,
            "Unrecognized disposable project directory")
    receipt = json.loads((root / "owner.json").read_text())
    require(receipt["project"] == root.name, "Project receipt mismatch")
    env = {**local_env(root, receipt["port"], receipt["images"]), **dict.fromkeys(PROVIDERS, "unused")}
    for cid in resources(root, env, "container"):
        labels = json.loads(docker(env, "inspect", "--format", "{{json .Config.Labels}}", cid))
        require(labels.get(PROJECT_LABEL + ".working_dir") == str(root), "Refuse to stop a reused project")
    compose(root, env, "down")
    # Full setup declares an unused named volume even when modeling uses a bind.
    volume = root.name + "_model-runs"
    if volume in resources(root, env, "volume"):
        labels = json.loads(docker(env, "volume", "inspect", "--format", "{{json .Labels}}", volume))
        require(labels.get("com.docker.compose.volume") == "model-runs", "Unexpected named volume")
        docker(env, "volume", "rm", volume)
    manage_data(root, env, cleanup=True)
    shutil.rmtree(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    launch = commands.add_parser("start")
    launch.add_argument("--dev", action="store_true")
    launch.add_argument("--env-file", type=Path, required=True)
    for name in ("workspace", "data", "modeling"):
        launch.add_argument(f"--{name}-image", required=True)
    commands.add_parser("stop").add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "start":
            start(args)
        else:
            stop(args.root)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(str(error) if isinstance(error, LaunchError) else "Local launch operation failed", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
