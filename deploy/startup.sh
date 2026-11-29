#!/bin/bash
# VM startup script: runs on every boot, so every step is idempotent.
set -euo pipefail
export HOME=/root UV_PYTHON_INSTALL_DIR=/opt/uv-python

if [ ! -f /swapfile ]; then
  fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
swapon /swapfile 2>/dev/null || true

apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -yq git caddy curl
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh

id threadnews >/dev/null 2>&1 || useradd --system --home /opt/threadnews --shell /usr/sbin/nologin threadnews
git config --global --add safe.directory /opt/threadnews
if [ -d /opt/threadnews/.git ]; then
  git -C /opt/threadnews pull --ff-only
else
  git clone https://github.com/hoangviet2/ThreadNews.git /opt/threadnews
fi
git config --system --get-all safe.directory | grep -qx /opt/threadnews || git config --system --add safe.directory /opt/threadnews

cd /opt/threadnews/backend-py
# The service user can't write caches, so compile bytecode now: without it every start takes minutes on an e2-micro.
uv sync --frozen --no-dev --compile-bytecode
.venv/bin/python -m compileall -q app
chmod -R a+rX /opt/threadnews /opt/uv-python

# Non-secret config only. Secrets are read from Secret Manager by the app.
PROJECT=$(curl -s -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/project/project-id)
IP=$(curl -s -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip)
cat > /etc/threadnews.env <<ENV
PROJECT_ID=$PROJECT
INSTANCE_CONNECTION_NAME=$PROJECT:us-west1:threadnews-fdc
DB_NAME=fdcdb
DB_IAM_USER=threadnews-api@$PROJECT.iam
ALLOWED_ORIGINS=https://$PROJECT.web.app,https://$PROJECT.firebaseapp.com,http://localhost:5173,chrome-extension://jkemlohoabppeblpfaimplefhifngjjo
APP_CHECK_ENFORCE=true
GEMINI_VERTEX=true
ENV

cp /opt/threadnews/deploy/*.service /opt/threadnews/deploy/*.timer /etc/systemd/system/
sed "s/API_HOST/threadnewsapi.${IP//./-}.sslip.io/" /opt/threadnews/deploy/Caddyfile > /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable threadnews-api threadnews-communities.timer threadnews-recheck.timer threadnews-cleanup.timer
systemctl restart threadnews-api caddy
systemctl start threadnews-communities.timer threadnews-recheck.timer threadnews-cleanup.timer
