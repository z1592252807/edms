"""Generate synchronized local credentials without overwriting an existing .env."""
from pathlib import Path
import secrets

import argparse
parser=argparse.ArgumentParser()
parser.add_argument("--directory",type=Path,default=Path(__file__).resolve().parents[1])
args=parser.parse_args()
root=args.directory.resolve()
target = root / ".env"
secret = secrets.token_urlsafe(64)
postgres_password = secrets.token_hex(24)
redis_password = secrets.token_hex(24)
minio_password = secrets.token_hex(24)
text = (root / ".env.example").read_text(encoding="utf-8")
for old, new in {
    "change-me-use-a-random-secret-at-least-50-characters-long": secret,
    "change-me-postgres-password": postgres_password,
    "change-me-redis-password": redis_password,
    "change-me-minio-root-password": minio_password,
    "change-me-flowable-service-password": secrets.token_hex(24),
    "change-me-flowable-database-password": secrets.token_hex(24),
}.items():
    text = text.replace(old, new)
try:
    with target.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
except FileExistsError:
    raise SystemExit("Existing .env preserved; edit it explicitly if changes are needed.")
target.chmod(0o600)
print("Created .env with random local credentials. Keep this file private.")
