import json
from pathlib import Path

from drishti import ExtractionResult


def test_published_schema_is_current() -> None:
    path = Path(__file__).parents[2] / "docs" / "result-schema.json"
    assert json.loads(path.read_text(encoding="utf-8")) == ExtractionResult.model_json_schema()
