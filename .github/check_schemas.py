"""Exercise published schemas with two independent consumers."""

import json
import subprocess
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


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
