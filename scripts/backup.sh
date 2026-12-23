#!/usr/bin/env bash
set -Eeuo pipefail

umask 077
cd /home/azureuser

STORAGE_ACCOUNT="mlflowblobac39389f"
CONTAINER="mlops-backups"

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)-$$"
WORKDIR="$(mktemp -d)"

trap 'rm -rf "$WORKDIR"' EXIT

mkdir -p "$WORKDIR/data"

compose() {
    docker compose \
        -f docker-compose.yml \
        -f cd-images.yml \
        "$@"
}

echo "Creating MLflow database backup..."

compose exec -T mlflow python - <<'PY' > "$WORKDIR/data/mlflow.db"
import sqlite3
import tempfile
import shutil
import sys
from pathlib import Path

with tempfile.TemporaryDirectory() as directory:
    backup_path = Path(directory) / "mlflow.db"

    source = sqlite3.connect(
        "file:/app/mlflow.db?mode=ro",
        uri=True
    )
    target = sqlite3.connect(backup_path)

    try:
        source.backup(target)

        result = target.execute("PRAGMA quick_check").fetchone()[0]

        if result != "ok":
            raise RuntimeError("Database integrity check failed")
    finally:
        target.close()
        source.close()

    with backup_path.open("rb") as file:
        shutil.copyfileobj(file, sys.stdout.buffer)
PY

test -s "$WORKDIR/data/mlflow.db"

echo "Copying configuration files..."

cp -a \
    docker-compose.yml \
    cd-images.yml \
    prometheus.yml \
    prometheus \
    grafana \
    alerting \
    "$WORKDIR/data/"

cp /etc/systemd/system/mlops-stack.service \
    "$WORKDIR/data/"

cp /usr/local/bin/mlops-refresh-secrets \
    "$WORKDIR/data/refresh-secrets.sh"

echo "Creating backup archive..."

tar -czf "$WORKDIR/mlops-backup.tar.gz" \
    -C "$WORKDIR/data" .

echo "Authenticating using Managed Identity..."

az login --identity --output none

echo "Uploading backup to Azure Blob Storage..."

az storage blob upload \
    --account-name "$STORAGE_ACCOUNT" \
    --container-name "$CONTAINER" \
    --name "$TIMESTAMP/mlops-backup.tar.gz" \
    --file "$WORKDIR/mlops-backup.tar.gz" \
    --auth-mode login \
    --overwrite false \
    --output none

echo "BACKUP SUCCESS: $TIMESTAMP/mlops-backup.tar.gz"