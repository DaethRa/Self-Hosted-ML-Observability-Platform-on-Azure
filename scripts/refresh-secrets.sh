#!/usr/bin/env bash
set -Eeuo pipefail

cd /home/azureuser

az login --identity --output none

az keyvault secret show \
  --vault-name mlops-kv-ac39389f \
  --name mlflow-storage-connection-string \
  --query value \
  -o tsv |
python3 -c '
import os
import sys
import tempfile
from pathlib import Path

path = Path(".env")
secret = sys.stdin.read().strip()

if not secret.startswith("DefaultEndpointsProtocol="):
    raise RuntimeError("Invalid storage connection string")

lines = path.read_text().splitlines()

lines = [
    line for line in lines
    if not line.startswith("AZURE_STORAGE_CONNECTION_STRING=")
]

lines.append("AZURE_STORAGE_CONNECTION_STRING=" + secret)

stat = path.stat()

fd, tmp = tempfile.mkstemp(dir=path.parent)

with os.fdopen(fd, "w") as f:
    f.write("\n".join(lines) + "\n")
    os.fchmod(f.fileno(), 0o600)
    os.fchown(f.fileno(), stat.st_uid, stat.st_gid)

os.replace(tmp, path)

print("Key Vault secret refreshed successfully")
'