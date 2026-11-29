#!/bin/sh
# Redeploy the API after pushing to main.
set -e
gcloud compute ssh threadnews-api --zone=us-west1-b --command \
  "cd /opt/threadnews && sudo git pull --ff-only && cd backend-py && sudo env HOME=/root UV_PYTHON_INSTALL_DIR=/opt/uv-python uv sync --frozen --no-dev --compile-bytecode && sudo .venv/bin/python -m compileall -q app && sudo cp ../deploy/*.service ../deploy/*.timer /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl restart threadnews-api"
