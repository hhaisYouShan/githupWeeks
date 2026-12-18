#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/../../.."
cd ../server
uv run python scripts/export_openapi.py
cd ../web
npx --yes openapi-typescript@7.8.0 src/services/generated/openapi.json -o src/services/generated/schema.d.ts

cp src/services/generated/client.ts.template src/services/generated/client.ts
cp src/services/generated/events.ts.template src/services/generated/events.ts
