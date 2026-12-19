#!/usr/bin/env sh
set -eu
# 保持从任意目录调用时的输出路径一致；使用各应用已锁定的依赖。
cd "$(dirname "$0")/../../.."
cd ../server
uv run --locked python scripts/export_openapi.py
cd ../web
./node_modules/.bin/openapi-typescript src/services/generated/openapi.json -o src/services/generated/schema.d.ts

cp src/services/generated/client.ts.template src/services/generated/client.ts
cp src/services/generated/events.ts.template src/services/generated/events.ts
