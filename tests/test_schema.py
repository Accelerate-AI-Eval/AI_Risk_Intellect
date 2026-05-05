import json, jsonschema
from pathlib import Path

schema = json.loads((Path('app')/'risk_schema.json').read_text())

def test_schema_example_valid():
    obj = json.loads((Path('tests')/'example_output.json').read_text())
    jsonschema.validate(obj, schema)
