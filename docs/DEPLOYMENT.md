# Deployment

## Table of Contents

- [Supported Installation Methods](#supported-installation-methods)
- [Requirements](#requirements)
- [Local Installation](#local-installation)
- [System Packages](#system-packages)
- [Container Deployment](#container-deployment)
- [Reverse Proxy with TLS](#reverse-proxy-with-tls)
- [Systemd Service](#systemd-service)
- [Hardening Checklist](#hardening-checklist)
- [Upgrades](#upgrades)
- [Uninstall](#uninstall)

---

## Supported Installation Methods

| Method | Best for | Notes |
|--------|----------|-------|
| `pip install aegisstack` | Workstations, air-gapped labs | The reference installation, installs the `aegis` command |
| Source checkout with a virtual environment | Development, contributing | `pip install -e ".[dev,web]"` |
| Debian package | Kali Linux, Debian, Ubuntu | `apt install ./aegisstack_*.deb`, installs the `aegis` command |
| RPM package | Fedora, RHEL, openSUSE | `dnf install ./aegisstack-*.rpm`, installs the `aegis` command |
| Container image | Servers, CI runners, sidecars | Non-root user, read-only filesystem compatible |
| Systemd unit | Long-running dashboard on a server | Supervised process with restart policy |
| Reverse proxy in front of the dashboard | Shared or remote access | TLS termination, authentication, audit logging |

Every method installs the same entry point, `aegis`. The legacy
`python main.py` invocation still works from a checkout, because `main.py` is
a thin shim that calls `aegisstack.cli:main`.

## Requirements

| Component | Version | Required |
|-----------|---------|----------|
| Python | 3.10 or newer | yes |
| Ollama | any current release | only for natural-language routing |
| A local model | for example `llama3` | only for natural-language routing |
| Docker | 24 or newer | only for the container deployment |
| `fastapi`, `uvicorn`, `python-multipart` | latest | only for the web dashboard |

Disk space depends on the model weights. The agent itself is under 5 MB.

## Local Installation

```bash
git clone https://github.com/divyanshakya966/AegisStack.git
cd AegisStack

python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -e ".[web]"

# Optional extras
pip install -e ".[sast]"        # Bandit and Semgrep
pip install -e ".[audit]"       # pip-audit
pip install -e ".[vector]"      # faiss-cpu and chromadb
pip install -e ".[all]"         # everything except the development tooling

ollama pull llama3
aegis
```

`pyproject.toml` is the single source of dependency truth. The old
`requirements.txt`, `requirements-web.txt` and `requirements-dev.txt` files
have been removed; use `pip install -e ".[dev,web]"` for the development
environment.

## System Packages

AegisStack ships native packages for the two major Linux package formats.
Both install the same `aegis` command, the bash and zsh completion scripts, a
hardened systemd unit and an environment file, so the tool behaves like the
other security tools that come with the distribution.

| Distribution | Format | Command | Packages |
|-------------|--------|---------|----------|
| Kali Linux, Debian, Ubuntu | `.deb` | `sudo apt install ./aegisstack_*.deb` | `aegisstack`, `aegisstack-web`, `python3-aegisstack` |
| Fedora, RHEL, openSUSE | `.rpm` | `sudo dnf install ./aegisstack-*.rpm` | `aegisstack`, `aegisstack-web`, `python3-aegisstack` |

### Building the packages

```bash
make deb       # dist/aegisstack_<version>_all.deb
make rpm       # dist/aegisstack-<version>-1.noarch.rpm
make packages  # both
```

The build scripts can also be called directly:

```bash
./packaging/debian/build.sh
./packaging/rpm/build.sh
```

Building the Debian package needs `debhelper`, `dh-python` and
`pybuild-plugin-pyproject`:

```bash
sudo apt install build-essential debhelper dh-python pybuild-plugin-pyproject \
  python3-all python3-setuptools python3-pytest python3-pip fakeroot
```

Building the RPM needs `rpm-build` and a Python 3.10 or newer interpreter:

```bash
sudo dnf install rpm-build python3-pip python3-setuptools python3-wheel
```

Both builds run the test suite before they assemble the archive, so a
packaging regression fails the build rather than the install.

### Installing on Kali Linux, Debian and Ubuntu

```bash
sudo apt install ./dist/aegisstack_*.deb
sudo apt install ./dist/aegisstack-web_*.deb   # optional, the dashboard
aegis --help
```

The `aegisstack` package depends on `python3-aegisstack`, which holds the
Python modules, and provides the `aegis` command itself.

### Installing on Fedora, RHEL and openSUSE

```bash
sudo dnf install ./dist/aegisstack-*.noarch.rpm
sudo dnf install ./dist/aegisstack-web-*.noarch.rpm   # optional, the dashboard
aegis --help
```

The `aegisstack` package depends on `python3-aegisstack`, which holds the
Python modules, and provides the `aegis` command itself.

### Running the dashboard as a service

Both packages install the `aegisstack` systemd unit and an environment file.
Debian reads the environment from `/etc/default/aegisstack`, Fedora and RHEL
from `/etc/sysconfig/aegisstack`.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now aegisstack
sudo journalctl -u aegisstack -f
```

The unit creates the `aegis` service account, keeps the state in
`/var/lib/aegis`, writes the log to `/var/log/aegis/aegis.log` and refuses to
start the dashboard on a non-loopback address without a token.

Verify the installation:

```bash
aegis --version
aegis --analyze-log /var/log/auth.log
```

## Container Deployment

### Build and run

```bash
docker build -t aegisstack:1.2.0 .

docker run --rm \
  --name aegisstack \
  -p 127.0.0.1:8000:8000 \
  -e AEGIS_API_TOKEN="$(openssl rand -hex 32)" \
  -e OLLAMA_HOST=http://host.docker.internal:11434 \
  --add-host host.docker.internal:host-gateway \
  -v aegis-data:/app/data \
  -v aegis-reports:/app/reports \
  aegisstack:1.2.0
```

The image runs as the unprivileged user `aegis` (uid 10001), ships no model
weights and exposes port 8000.

### Compose

```bash
cat > .env <<'EOF'
AEGIS_API_TOKEN=replace-with-a-long-random-value
EOF

docker compose up -d
docker compose logs -f aegis
```

The compose file applies a hardened profile: read-only root filesystem,
temporary filesystem for `/tmp`, all Linux capabilities dropped,
`no-new-privileges`, resource limits, a health check and persistent volumes
for state and reports.

### Configuration

Mount your own configuration file to override the image defaults:

```bash
docker run --rm \
  -v "$PWD/config.local.json:/app/config.local.json:ro" \
  -e AEGIS_CONFIG_FILE=/app/config.local.json \
  aegisstack:1.2.0
```

The file is read-only inside the container and holds your model routing. Keep
any token in it out of the image.

### Published image tags

| Tag | Points to |
|-----|-----------|
| `1.2.0` | The released image, immutable |
| `1.2` | The latest patch of the `1.2` series |
| `latest` | The latest release |
| `master` | The latest build of the default branch |

Pull a released image by its full version and pin it in production:

```bash
docker pull ghcr.io/divyanshakya966/aegisstack:1.2.0
```

The build of every commit records its source revision in the
`org.opencontainers.image.revision` label, so a build stays traceable without
publishing an extra tag per commit. The container workflow removes the
versions that no published tag points to once they fall out of the retention
window, which keeps the registry free of superseded builds. Release versions
and the moving tags are never removed.

### Health checks

The image defines a health check that polls `GET /health`. For a Kubernetes
deployment use:

```yaml
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  initialDelaySeconds: 10
  periodSeconds: 30
readinessProbe:
  httpGet:
    path: /ready
    port: 8000
  initialDelaySeconds: 5
  periodSeconds: 10
```

## Reverse Proxy with TLS

The dashboard speaks plain HTTP. Terminate TLS in a reverse proxy and keep the
application bound to localhost.

```nginx
server {
    listen 443 ssl http2;
    server_name aegis.internal.example;

    ssl_certificate     /etc/letsencrypt/live/aegis.internal.example/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/aegis.internal.example/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        client_max_body_size 6m;
    }
}
```

Points to check:

- Keep `AEGIS_HOST=127.0.0.1`. Only the proxy should reach the application.
- Set `AEGIS_API_TOKEN`. Do not rely on network location as an access control.
- `client_max_body_size` must be at least `AEGIS_MAX_UPLOAD_BYTES`.
- The rate limiter keys on the client address as seen by the application. With
  a proxy in front, that is the proxy address unless the proxy is configured to
  pass the real address in a header the application trusts. The current build
  does not trust forwarded headers, so put the rate limit in the proxy as well.

## Systemd Service

```ini
# /etc/systemd/system/aegis.service
[Unit]
Description=AegisStack dashboard
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=aegis
Group=aegis
WorkingDirectory=/opt/aegis
Environment=AEGIS_HOST=127.0.0.1
Environment=AEGIS_PORT=8000
Environment=AEGIS_API_TOKEN=replace-me
Environment=AEGIS_DATA_DIR=/var/lib/aegis
Environment=AEGIS_REPORTS_DIR=/var/lib/aegis/reports
Environment=AEGIS_LOG_FORMAT=json
Environment=AEGIS_LOG_FILE=/var/log/aegis/aegis.log
ExecStart=/opt/aegis/venv/bin/python /opt/aegis/main.py --serve
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/aegis /var/log/aegis

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now aegis
sudo journalctl -u aegis -f
```

## Hardening Checklist

Before exposing the dashboard beyond localhost:

- [ ] `AEGIS_API_TOKEN` is set to a long random value and stored outside the repository.
- [ ] The service binds to `127.0.0.1`, not `0.0.0.0`.
- [ ] TLS is terminated by a reverse proxy.
- [ ] `AEGIS_LOG_FORMAT=json` and log shipping to your SIEM is configured.
- [ ] The container runs as a non-root user with a read-only root filesystem.
- [ ] `AEGIS_MAX_UPLOAD_BYTES` matches the proxy body limit.
- [ ] Rate limiting is enforced in the proxy as well as in the application.
- [ ] `data/` and `reports/` are on encrypted volumes with restricted permissions.
- [ ] The Ollama endpoint is not exposed to untrusted networks.
- [ ] Live CVE lookups are disabled where outbound traffic is not permitted.

## Upgrades

```bash
git pull --ff-only
source venv/bin/activate
pip install --upgrade aegisstack
python -m pytest tests/ -q
sudo systemctl restart aegis
```

The SQLite schema is created with `CREATE TABLE IF NOT EXISTS`, so an upgrade
does not require a migration step for existing installations. Back up
`data/memory.db` before a major upgrade anyway.

Container upgrades:

```bash
docker compose pull
docker compose up -d
```

## Uninstall

```bash
sudo systemctl stop aegis
sudo systemctl disable aegis
rm /etc/systemd/system/aegis.service
sudo systemctl daemon-reload

rm -rf /opt/aegis
sudo rm -rf /var/lib/aegis /var/log/aegis
```

Remove the container volumes separately if the stored conversations should not
be retained.
