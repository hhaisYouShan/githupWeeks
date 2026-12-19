"""从真实 FastAPI 路由导出契约，不启动数据库。"""

import json
from pathlib import Path

from github_weekly.main import create_app


def main() -> None:
    target = (
        Path(__file__).resolve().parents[2]
        / "web"
        / "src"
        / "services"
        / "generated"
        / "openapi.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    schema = create_app().openapi()
    operations = [
        op["operationId"]
        for path, methods in schema["paths"].items()
        if path.startswith("/api/v1/")
        for op in methods.values()
    ]
    if len(operations) != 61 or len(set(operations)) != len(operations):
        raise RuntimeError("Unexpected V1 operation inventory")
    target.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
