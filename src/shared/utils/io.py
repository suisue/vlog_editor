"""JSON and file I/O helpers shared across subsystems."""

import json
from pathlib import Path

from pydantic import BaseModel


def save_json(data: "BaseModel | dict", path: Path) -> None:
    """Serialize a Pydantic model or dict to a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, BaseModel):
        content = data.model_dump_json(indent=2)
    else:
        content = json.dumps(data, indent=2, default=str)
    path.write_text(content, encoding="utf-8")


def load_json(path: Path) -> dict:
    """Load a JSON file and return the parsed dict."""
    return json.loads(path.read_text(encoding="utf-8"))
