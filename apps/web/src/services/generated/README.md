# API V1 generated client

Run from apps/web: `sh src/services/generated/generate.sh`.
The script exports actual FastAPI OpenAPI and generates schema.d.ts with pinned openapi-typescript.
Do not hand-edit generated files. client.ts.template and events.ts.template are maintained adapters, copied to .ts after generation to avoid breaking existing frontend builds before schema generation.
Generated artifacts are not yet committed; run generation before importing the adapters.
Use same-origin /api paths via Vite proxy. Business placeholders return 501.
