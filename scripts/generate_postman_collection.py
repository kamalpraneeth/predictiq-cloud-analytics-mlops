"""Export OpenAPI specification and Postman v2.1 collection from FastAPI app."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402


def main() -> None:
    schema = app.openapi()
    docs_dir = ROOT / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "openapi.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")

    items = []
    for path, methods in schema.get("paths", {}).items():
        for method, spec in methods.items():
            if method.lower() not in ("get", "post", "patch", "put", "delete"):
                continue
            items.append(
                {
                    "name": spec.get("summary") or f"{method.upper()} {path}",
                    "request": {
                        "method": method.upper(),
                        "header": [
                            {"key": "Authorization", "value": "Bearer {{jwt_token}}", "type": "text"},
                            {"key": "Content-Type", "value": "application/json", "type": "text"},
                        ],
                        "url": {
                            "raw": "{{base_url}}" + path,
                            "host": ["{{base_url}}"],
                            "path": [p for p in path.split("/") if p],
                        },
                    },
                }
            )

    postman = {
        "info": {
            "name": "PredictIQ Enterprise API Collection",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [
            {"key": "base_url", "value": "http://localhost:8000"},
            {"key": "jwt_token", "value": ""},
        ],
        "item": items,
    }
    out_path = docs_dir / "PredictIQ_Postman_Collection.json"
    out_path.write_text(json.dumps(postman, indent=2), encoding="utf-8")
    print(f"Generated OpenAPI and Postman collection ({len(items)} endpoints) at {out_path}")


if __name__ == "__main__":
    main()
