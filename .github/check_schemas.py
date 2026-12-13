"""Exercise published schemas with two independent consumers."""

import json
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trustlib.schema import validate_schema


def load(file):
    return json.loads(Path(file).read_text(encoding="utf-8"))


def patterns(value):
    if isinstance(value, dict):
        if isinstance(value.get("pattern"), str):
            yield value["pattern"]
        for child in value.values():
            yield from patterns(child)
    elif isinstance(value, list):
        for child in value:
            yield from patterns(child)


for association in load(".vscode/settings.json")["json.schemas"]:
    schema = load(association["url"])
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    subprocess.run(["node", "-e", "for (const p of process.argv.slice(1)) new RegExp(p, 'u')",
                    *patterns(schema)], check=True)
    for glob in association["fileMatch"]:
        if not glob.startswith("/.trust/"):
            for file in Path(".").glob(glob.lstrip("/")):
                validator.validate(load(file))
    print("Checked", association["url"])


for rule, cases in (
    ({"enum": [True, 0]}, [1, False, True, 0.0]),
    ({"const": {"x": [1]}}, [{"x": [True]}, {"x": [1.0]}]),
    ({"type": "integer"}, [3.0, 3.1, False, -1]),
    ({"uniqueItems": True}, [[1, True], [0, 0.0], [{"n": 2}, {"n": 2.0}]]),
    ({"minLength": 2}, ["  ", " a", "a", "ab"]),
):
    external = Draft202012Validator(rule)
    for value in cases:
        if external.is_valid(value) != (not validate_schema(value, rule, rule)):
            raise ValueError(f"schema interpretations disagree for {rule}")
