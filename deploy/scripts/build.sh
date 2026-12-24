#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
case ${1:-} in web|api) services=("$1");; all) services=(web api);; *) echo "usage: $0 web|api|all" >&2; exit 2;; esac
[[ $(git branch --show-current) == master ]]
sha=$(git rev-parse HEAD)
stage=$(mktemp -d "$PWD/.ghw-build.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
cp deploy/{compose.yaml,.env.example,nginx.conf,README.md} "$stage/"
WEB_VERSION=test API_VERSION=test docker compose --env-file deploy/.env.example -f deploy/compose.yaml config -q
failed=0
if [[ "$1" != web ]]; then
  # Resolve in a disposable Linux filesystem. Copy back only a checked lock.
  mkdir "$stage/lock"
  cp apps/server/{pyproject.toml,uv.lock} "$stage/lock/"
  if docker run --rm --platform linux/amd64 -v "$stage/lock:/work" -w /work \
    --entrypoint sh ghcr.io/astral-sh/uv:python3.13-bookworm-slim \
    -ec 'uv lock && uv lock --check && UV_PROJECT_ENVIRONMENT=/tmp/venv uv sync --locked --no-install-project'; then
    cp "$stage/lock/uv.lock" apps/server/uv.lock
  else
    failed=1
  fi
  rm -rf "$stage/lock"
fi
lock_failed=$failed
dirty=$(git status --porcelain --untracked-files=all -- . ":(exclude)${stage##*/}")
suffix=
if [[ -n "$dirty" ]]; then suffix=-dirty; fi
stamp=$(date -u +%Y%m%dT%H%M%SZ)
for service in "${services[@]}"; do
  dir=apps/web
  if [[ $service == api ]]; then
    dir=apps/server
    if [[ $lock_failed != 0 ]]; then
      echo "API build blocked by failed preflight" >&2
      continue
    fi
  fi
  version="$service-$stamp-${sha:0:12}$suffix-${stage: -8}"
  image="github-weekly-$service:$version"
  archive="github-weekly-$service-$version.tar.gz"
  if docker buildx build --platform linux/amd64 --load --label "org.opencontainers.image.revision=$sha" --label "org.opencontainers.image.version=$version" -t "$image" "$dir" &&
     [[ $(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$image") == linux/amd64 ]] &&
     docker image save "$image" | gzip -c > "$stage/$archive.part" &&
     gzip -t "$stage/$archive.part"; then
    mv "$stage/$archive.part" "$stage/$archive"
  else
    rm -f "$stage/$archive.part"
    failed=1
  fi
done
python3 - "$stage" "$sha" "$suffix" "$1" <<'PY'
import json,sys
from pathlib import Path
root,commit,suffix,requested=sys.argv[1:]
path=Path(root)
images={}
for f in path.glob("*.tar.gz"):
    service,version=f.name.removeprefix("github-weekly-").removesuffix(".tar.gz").split("-",1)
    images[service]=dict(version=version,file=f.name,bytes=f.stat().st_size,platform="linux/amd64")
complete=set(images)==({"api","web"} if requested=="all" else {requested})
(path/"manifest.json").write_text(json.dumps(dict(commit=commit,dirty=bool(suffix),requested=requested,complete=complete,images=images),indent=2)+"\n")
PY
(cd "$stage"; shasum -a 256 .env.example README.md compose.yaml manifest.json nginx.conf > SHA256SUMS
for f in *.tar.gz; do if [[ -f "$f" ]]; then shasum -a 256 "$f" >> SHA256SUMS; fi; done
shasum -a 256 -c SHA256SUMS)
if [[ -e release ]]; then
  if [[ $failed != 0 ]]; then exit 1; fi
  [[ ! -L release && -f release/manifest.json ]]
  mv release "release.previous-$stamp-${stage: -8}"
fi
mv "$stage" release
exit "$failed"
