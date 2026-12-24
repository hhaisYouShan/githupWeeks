#!/usr/bin/env bash
# Run only against the local Docker Desktop engine. No production mounts.
set -euo pipefail
cd "$(dirname "$0")/../.."
export DOCKER_CONTEXT=desktop-linux
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
case ${1:-} in ""|--reuse) ;; *) echo "usage: $0 [--reuse]" >&2; exit 2;; esac
docker info >/dev/null
root=$(mktemp -d /tmp/ghw-verify.XXXXXXXX)
project="ghwcheck-$(date +%s)-$$"
export DATA_DIR="$root/data" CREDENTIALS_DIR="$root/vault" MASTER_KEY_FILE="$root/key"
mkdir "$DATA_DIR" "$CREDENTIALS_DIR"
openssl rand 32 > "$MASTER_KEY_FILE"
# Synthetic test key only. Parent directory remains private.
chmod 644 "$MASTER_KEY_FILE"
chmod 777 "$DATA_DIR" "$CREDENTIALS_DIR"
compose() { docker compose --env-file /dev/null -p "$project" -f release/compose.yaml "$@"; }
cleanup() {
  if [[ $? != 0 ]]; then
    docker logs --tail 30 "$project-proxy" 2>&1 || true
  fi
  docker rm -f "$project-proxy" >/dev/null 2>&1 || true
  if [[ -n ${WEB_VERSION:-} && -n ${API_VERSION:-} ]]; then
    compose down --timeout 15 >/dev/null || true
  fi
  rm -rf "$root"
}
trap cleanup EXIT
if [[ ${1:-} != --reuse ]]; then
# Resolve and test in a disposable Linux copy without the Mac virtualenv.
mkdir "$root/server"
(cd apps/server && tar --exclude='__pycache__' --exclude='*.sqlite*' -cf - pyproject.toml uv.lock alembic.ini src migrations tests) | tar -xf - -C "$root/server"
docker run --rm --platform linux/amd64 -v "$root/server:/work" -w /work \
  -e PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring \
  --entrypoint sh ghcr.io/astral-sh/uv:python3.13-bookworm-slim \
  -ec '
    # Pyright downloads a Node binary linked to libatomic.so.1 on Debian slim.
    if ! dpkg-query -s libatomic1 2>/dev/null | grep -q "install ok installed"; then
      apt-get update
      apt-get install -y --no-install-recommends libatomic1
    fi
    export UV_PROJECT_ENVIRONMENT=/tmp/venv
    uv lock
    uv lock --check
    uv sync --locked
    uv run --locked pyright
    uv run --locked pytest -q
  '
cp "$root/server/uv.lock" apps/server/uv.lock
./deploy/scripts/build.sh all
cmp "$root/server/uv.lock" apps/server/uv.lock
fi
(cd release && shasum -a 256 -c SHA256SUMS)
python3 - <<'PY'
import json, pathlib, subprocess
p=pathlib.Path('release')
m=json.loads((p/'manifest.json').read_text())
assert m['complete'] is True and set(m['images'])=={'web','api'}
for service,entry in m['images'].items():
    f=p/entry['file']
    assert f.stat().st_size==entry['bytes']>0
    subprocess.run(['docker','load','-i',str(f)],check=True)
    tag='github-weekly-'+service+':'+entry['version']
    img=json.loads(subprocess.check_output(['docker','image','inspect',tag]))[0]
    assert (img['Os'],img['Architecture'])==('linux','amd64')
    print(tag,'linux/amd64',img['Size'],'bytes, compressed',f.stat().st_size)
PY
version() { python3 -c 'import json,sys;print(json.load(open("release/manifest.json"))["images"][sys.argv[1]]["version"])' "$1"; }
WEB_VERSION=$(version web)
API_VERSION=$(version api)
export WEB_VERSION API_VERSION
compose run --rm --no-deps --pull never api init
compose up -d --pull never --wait --wait-timeout 120
# Exercise the release proxy locations on an isolated network, without host TLS/auth.
sed -e 's/listen 8088 ssl;/listen 8088;/' -e '/server_name /d' -e '/if (\$host/d' \
  -e '/^    ssl_/d' -e '/^    allow /d' -e '/^    deny /d' -e '/^    auth_basic/d' \
  -e 's/127.0.0.1:18080/web:80/g' -e 's/127.0.0.1:18000/api:3001/g' release/nginx.conf > "$root/default.conf"
docker run -d --pull never --platform linux/amd64 --name "$project-proxy" \
  --network "${project}_default" -p 127.0.0.1::8088 \
  -v "$root/default.conf:/etc/nginx/conf.d/default.conf:ro" "github-weekly-web:$WEB_VERSION"
base=http://$(docker port "$project-proxy" 8088/tcp)
echo "Waiting for temporary Nginx at $base"
for attempt in {1..30}; do
  if curl -fs --max-time 3 "$base/" -o "$root/index" && grep -qi '<html' "$root/index"; then
    break
  fi
  if [[ $attempt == 30 ]]; then
    docker exec "$project-proxy" nginx -t || true
    curl -v --max-time 5 "$base/" -o /dev/null || true
    exit 1
  fi
  sleep 1
done
echo "Proxy ready. Checking SPA, API and SSE"
curl -fsS "$base/settings" | cmp "$root/index" -
status() {
  curl -fsS "$1/api/v1/system/status" | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]; assert d["ready"] is True and d["maintenance_mode"] is False and d["data_epoch"];print(d["data_epoch"])'
}
epoch=$(status "$base")
curl -fsS "$base/api/system/health" | grep alive
python3 - "$base" <<'PY'
import sys, urllib.request
with urllib.request.urlopen(sys.argv[1]+'/api/v1/events',timeout=10) as r:
    assert r.headers.get_content_type()=='text/event-stream'
    assert any(b'snapshot' in r.readline() for _ in range(8))
PY
api_id=$(compose ps -q api)
started=$(docker inspect -f '{{.State.StartedAt}}' "$api_id")
compose up -d --pull never --no-deps --force-recreate --wait web
[[ $api_id == "$(compose ps -q api)" && $started == "$(docker inspect -f '{{.State.StartedAt}}' "$api_id")" ]]
vault() {
  compose exec -T api python -c 'from github_weekly.infrastructure.security.encrypted_store import EncryptedStore
from pathlib import Path
from uuid import UUID
import sys
v=EncryptedStore(Path("/credentials"),Path("/run/secrets/ghw_master_key"))
r=UUID(int=1)
if sys.argv[1]=="put": v.update(r,"synthetic")
assert v.get(r)=="synthetic"' "$1"
}
vault put
compose up -d --no-deps --pull never --force-recreate --wait api
[[ $epoch == "$(status http://127.0.0.1:18000)" ]]
vault check
compose stop api
mv "$MASTER_KEY_FILE" "$root/held"
if compose run --rm --no-deps --pull never api /bin/true; then exit 1; fi
echo 'PASS: archives, amd64, SPA, API, SSE, web recreation, persistent epoch and credentials, missing key guard'
