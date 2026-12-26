"""Write docs/result-schema.json from the models. A test fails when the file is out of date."""

import json
from pathlib import Path

from drishti import ExtractionResult

TARGET = Path(__file__).parent.parent / "docs" / "result-schema.json"


def schema() -> str:
    return json.dumps(ExtractionResult.model_json_schema(), indent=2) + "\n"


if __name__ == "__main__":
    TARGET.write_text(schema(), encoding="utf-8")
